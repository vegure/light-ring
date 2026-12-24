/* Wires the drivers to the portable application in components/core. */
#include "drivers.h"

#include <string.h>

#include "board.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lr/audio.h"
#include "lr/sense.h"
#include "speaker.h"

#define TICK_MS 10
#define MAG_PERIOD_MS 20   /* 50 Hz */
#define SLOW_PERIOD_MS 100 /* battery and temperature */
#define LOG_PERIOD_MS 5000
#define MAX_DT_MS 100

static const char *TAG = "main";

/* too large for the stack */
static lr_app app;
static lr_app_output out;
static lr_settings saved;

static lr_power_limit read_power(lr_power_state *state, bool external, uint32_t dt_ms)
{
    lr_power_input in = {.external_power = external, .dt_ms = dt_ms};

    int mv = adc_read_mv(ADC_CH_VBAT);
    if (mv >= 0) {
        in.vbat_mv = lr_vbat_from_adc_mv(mv);
        in.vbat_valid = lr_vbat_plausible(in.vbat_mv);
    }
    int ntc = adc_read_mv(ADC_CH_NTC);
    in.temp_valid = ntc >= 0 && lr_ntc_from_adc_mv(ntc, &in.temp_c);
    return lr_power_update(state, &in);
}

static void warn_if_failed(const char *what, esp_err_t err)
{
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "%s unavailable: %s", what, esp_err_to_name(err));
    }
}

void app_main(void)
{
    board_init();
    /* the IMU comes first: going straight back to sleep must be able to power it down */
    warn_if_failed("i2c", i2c_bus_init());
    warn_if_failed("imu", imu_init());
    lr_wake wake = power_wake_reason();

    storage_init();
    warn_if_failed("adc", adc_init());
    warn_if_failed("magnetometer", mag_init());
    esp_err_t leds = leds_init();
    warn_if_failed("leds", leds);
    esp_err_t mic = mic_init();
    warn_if_failed("microphone", mic);
    optional_init();

    lr_app_init(&app, storage_load(&saved) ? &saved : NULL, wake);

    lr_power_state power_state = {0};
    lr_power_limit power = read_power(&power_state, board_power_good(), 0);
    lr_usb_state usb = {0};
    lr_audio_meter meter = {0};
    lr_app_input in = {.accel = {0, 0, 1}};
#ifdef CONFIG_LR_SPEAKER
    esp_err_t speaker = speaker_init();
    warn_if_failed("speaker", speaker);
    in.speaker_enabled = speaker == ESP_OK;
#ifdef CONFIG_LR_VOICE
    in.voice_enabled = in.speaker_enabled && mic == ESP_OK && leds == ESP_OK && voice_configured();
    if (!in.voice_enabled) ESP_LOGW(TAG, "voice unavailable, check audio and gateway configuration");
#endif
#endif

    uint32_t slow_ms = 0, mag_ms = MAG_PERIOD_MS, log_ms = 0, render_ms = 0;
    bool mag_pending = false;
    int64_t last_us = esp_timer_get_time();
    TickType_t tick = xTaskGetTickCount();

    for (;;) {
        vTaskDelayUntil(&tick, pdMS_TO_TICKS(TICK_MS));
        int64_t now_us = esp_timer_get_time();
        uint32_t dt = (uint32_t)((now_us - last_us) / 1000);
        dt = dt > MAX_DT_MS ? MAX_DT_MS : dt;
        last_us += (int64_t)((now_us - last_us) / 1000) * 1000; /* keep the remainder */

        in.dt_ms = dt;
        in.key_down = board_key_down();
        in.external_power = board_power_good();

        /* input current limit: follow the source before anything else draws more */
        board_charger_set(lr_usb_update(&usb, in.external_power, adc_read_mv(ADC_CH_CC1),
                                        adc_read_mv(ADC_CH_CC2), dt));

        slow_ms += dt;
        if (slow_ms >= SLOW_PERIOD_MS) {
            power = read_power(&power_state, in.external_power, slow_ms);
            slow_ms = 0;
        }
        in.power = power;

        lr_vec3 accel, gyro;
        if (imu_read(&accel, &gyro)) {
            in.accel = lr_imu_to_device(accel);
            in.gyro = lr_imu_to_device(gyro);
        }

        in.mag_fresh = false;
        mag_ms += dt;
        if (mag_pending) {
            lr_vec3 field;
            if (mag_read(&field)) {
                in.mag = lr_mag_to_device(field);
                in.mag_fresh = true;
                mag_pending = false;
            } else if (mag_ms >= 5 * MAG_PERIOD_MS) {
                mag_pending = false; /* lost measurement: trigger again */
            }
        }

        in.audio_level = out.mic_on ? lr_audio_level(&meter, mic_rms(), dt) : 0;

#ifdef CONFIG_LR_SPEAKER
        in.audio_state = speaker_state();
#endif
        lr_app_step(&app, &in, &out);

        if (out.mag_on && !mag_pending && mag_ms >= MAG_PERIOD_MS) {
            mag_trigger();
            mag_pending = true;
            mag_ms = 0;
        }
#ifdef CONFIG_LR_SPEAKER
        speaker_command(out.audio);
        mic_set(out.mic_on || speaker_state() == LR_AUDIO_RECORDING);
#else
        mic_set(out.mic_on);
#endif
        if (out.save) {
            storage_save(&app.settings);
        }
        if (out.sleep != LR_SLEEP_NONE) {
            power_sleep(out.sleep);
        }

        render_ms += dt;
        if (render_ms >= 20) { /* 50 Hz */
            leds_show(out.frame);
            render_ms = 0;
        }

        log_ms += dt;
        if (log_ms >= LOG_PERIOD_MS) {
            log_ms = 0;
            ESP_LOGI(TAG, "cap %u mA, external %d, charging %d", (unsigned)power.cap_ma, in.external_power,
                     board_charging());
            optional_log();
        }
    }
}
