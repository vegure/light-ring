/* Wires the drivers to the portable application in components/core. */
#include "drivers.h"

#include <stdlib.h>
#include <string.h>

#include "board.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lr/audio.h"
#include "lr/ring.h"
#include "lr/sense.h"
#include "speaker.h"

#define TICK_MS 10
#define MAG_PERIOD_MS 20   /* 50 Hz */
#define SLOW_PERIOD_MS 100 /* battery and temperature */
#define LOG_PERIOD_MS 5000
#define MAX_DT_MS 100
#define VBAT_SETTLE_MS 600 /* C19 nominal RC is 7.13 ms on assembly D and 71.35 ms on original boards */

static const char *TAG = "main";

/* too large for the stack */
static lr_app app;
static lr_app_output out;
static lr_settings saved;
static RTC_DATA_ATTR lr_thermal_memory sleep_heat;

typedef struct {
    bool pgood, charging, possible_usb;
    int cc1, cc2;
} source_sample;

static source_sample sample_source(void)
{
    /* PGOOD can float high even with the cable present. An unpowered port
     * discharges through its own Rd and ADC divider. Check both orientations. */
    source_sample s = {
        .cc1 = lr_cc_from_adc_mv(adc_read_mv(ADC_CH_CC1)),
        .cc2 = lr_cc_from_adc_mv(adc_read_mv(ADC_CH_CC2)),
        .pgood = board_power_good(),
        .charging = board_charging(),
    };
    s.possible_usb = lr_usb_present(s.pgood, s.charging, s.cc1, s.cc2);
    return s;
}

static lr_power_input sample_power(source_sample src, uint32_t dt_ms)
{
    lr_power_input in = {.external_power = src.pgood, .usb_conflict = !src.pgood && src.possible_usb,
                         .dt_ms = dt_ms};
    in.vbat_mv = lr_vbat_from_adc_mv(adc_read_mv(ADC_CH_VBAT));
    in.vbat_valid = lr_vbat_plausible(in.vbat_mv);
    in.rt1_valid = lr_ntc_from_adc_mv(adc_read_mv(ADC_CH_RT1), &in.rt1_c);
    in.rt2_valid = lr_rt2_from_adc_mv(adc_read_mv(ADC_CH_RT2), &in.rt2_c);
    return in;
}

static lr_power_input initial_power(lr_wake wake, lr_power_state *state)
{
    /* The dividers remain powered through deep sleep. Always recheck before lighting. */
    if (wake == LR_WAKE_COLD) {
        vTaskDelay(pdMS_TO_TICKS(VBAT_SETTLE_MS));
    }
    lr_power_input before = sample_power(sample_source(), 0);
    lr_app_observe_pgood(&app, before.external_power);
    vTaskDelay(pdMS_TO_TICKS(SLOW_PERIOD_MS));
    /* A drop between samples must go through battery-only confirmation. */
    lr_power_input in = sample_power(sample_source(), 0);
    lr_app_observe_pgood(&app, in.external_power);
    if (!in.external_power && (before.external_power || before.usb_conflict)) {
        in.usb_conflict = true;
    }
    if (!before.vbat_valid || abs(in.vbat_mv - before.vbat_mv) > 100) {
        ESP_LOGW(TAG, "battery sample unstable (%d -> %d mV), keeping outputs off", before.vbat_mv, in.vbat_mv);
        in.vbat_valid = false;
    }
    lr_power_startup_temperatures(state, &before, &in);
    if (!in.rt1_valid || !in.rt2_valid) {
        ESP_LOGW(TAG, "temperature fault: RT1 %.2f C (%d), RT2 %.2f C (%d), outputs off",
                 in.rt1_c, in.rt1_valid, in.rt2_c, in.rt2_valid);
    }
    return in;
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
    esp_err_t imu = imu_init();
    warn_if_failed("imu", imu);
    lr_wake wake = power_wake_reason();

    storage_init();
    warn_if_failed("adc", adc_init());
    warn_if_failed("magnetometer", mag_init());
    esp_err_t leds = leds_init();
    warn_if_failed("leds", leds);
    esp_err_t mic = mic_init();
    warn_if_failed("microphone", mic);
    optional_init();

    storage_load(&saved);
    lr_app_init(&app, &saved, wake);

    lr_power_state power_state = {0};
    if (wake != LR_WAKE_COLD) lr_power_resume(&power_state, sleep_heat);
    lr_power_input sample = initial_power(wake, &power_state);
    lr_power_limit power = lr_power_update(&power_state, &sample);
    if (power.shutdown) {
        /* In particular a hot USB boot must not wait for optional audio init
         * or get a motion/USB wake cycle. Recheck on a deliberate key wake. */
        sleep_heat = lr_power_suspend(&power_state);
        ESP_LOGW(TAG, "startup shutdown: VBAT %d mV, RT1 %.2f C, RT2 %.2f C",
                 sample.vbat_mv, sample.rt1_c, sample.rt2_c);
        power_sleep(LR_SLEEP_OFF);
    }
#ifndef CONFIG_LR_LED_TEST
    if (app.settings.level == 1 && !storage_save(&app.settings)) {
        lr_app_storage_failed(&app, &out);
    }
#endif
    ESP_LOGI(TAG, "board RT1/RT2 limits C: boost <%.1f, exit %.1f, low %.1f, dim %.1f, off %.1f, sleep %.1f",
             LR_BOOST_START_C, LR_BOOST_EXIT_C, LR_TEMP_HOT_C, LR_TEMP_DIM_C, LR_TEMP_OFF_C, LR_TEMP_SHUTDOWN_C);
    lr_usb_state usb = {0};
    lr_audio_meter meter = {0};
    lr_app_input in = {.accel = {0, 0, 1}};
#ifdef CONFIG_LR_LED_TEST
    uint32_t test_ms = 0;
    ESP_LOGI(TAG, "LED TEST D101-D176 RGB, 200 ms per LED, disabled on USB100 or derating");
#endif
#ifdef CONFIG_LR_SPEAKER
    esp_err_t speaker = speaker_init();
    warn_if_failed("speaker", speaker);
    bool audio_ready = speaker == ESP_OK && leds == ESP_OK && imu == ESP_OK;
#ifdef CONFIG_LR_VOICE
    in.voice_enabled = audio_ready && mic == ESP_OK && voice_init();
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
        uint32_t elapsed = (uint32_t)((now_us - last_us) / 1000);
        uint32_t dt = elapsed > MAX_DT_MS ? MAX_DT_MS : elapsed;
        last_us += (int64_t)elapsed * 1000; /* keep the remainder */

        in.dt_ms = dt;
        in.elapsed_ms = elapsed;
        /* Drop the previous frame at the observed deadline before polling
         * ADC/I2C. Reopen only with a fresh frame at the new level. */
        if ((app.settings.level == 1 && app.medium_ms <= elapsed) ||
            (app.boost_ms && app.boost_ms <= elapsed)) {
            leds_cut();
            memset(app.ring_ma, 0, sizeof(app.ring_ma));
        }
        in.key_down = board_key_down();
        source_sample src = sample_source();
        /* Only PGOOD can qualify a cold USB100 boot for download standby. */
        in.external_power = src.pgood;

        slow_ms += elapsed;
        if (slow_ms >= SLOW_PERIOD_MS || sample.external_power != src.pgood ||
            sample.usb_conflict != (!src.pgood && src.possible_usb)) {
            sample = sample_power(src, slow_ms);
            power = lr_power_update(&power_state, &sample);
            slow_ms = 0;
        }

        /* Do not raise EN2 with stale or invalid power readings. */
        bool was_high = usb.high;
        lr_charger_pins charger;
        uint32_t prev_cap = in.power.cap_ma;
        in.power = lr_supply_update(&usb, &charger, power, src.pgood, src.charging,
                                    power_state.battery_seen, src.cc1, src.cc2, elapsed);
        bool shed = lr_power_shed_load(in.power, prev_cap, was_high && !usb.high);
        if (shed) leds_cut(); /* no black frame, logging, I2C or radio wait */
#ifdef CONFIG_LR_SPEAKER
        /* Shed the VSYS load before selecting USB100 or waiting on I2C. */
        if (!lr_power_allows_audio(in.power) && speaker_state() != LR_AUDIO_IDLE) {
            speaker_command(LR_AUDIO_CANCEL);
        }
#endif
        board_charger_set(charger);
#ifdef CONFIG_LR_VOICE
        if (!lr_power_allows_audio(in.power)) voice_disconnect();
#endif
        if (shed) {
            memset(app.ring_ma, 0, sizeof(app.ring_ma));
            ESP_LOGW(TAG, "cap %u mA, VBAT %d mV, RT1 %.2f C (%d), RT2 %.2f C (%d), CC %d/%d mV, RILIM %d, "
                     "dim timeout %d, shutdown %d",
                     (unsigned)in.power.cap_ma, sample.vbat_mv, sample.rt1_c, sample.rt1_valid,
                     sample.rt2_c, sample.rt2_valid, src.cc1, src.cc2, usb.high,
                     power_state.dim_timeout, in.power.shutdown);
        }

        if (in.power.shutdown) {
            sleep_heat = lr_power_suspend(&power_state);
            power_sleep(LR_SLEEP_OFF);
        }

        lr_vec3 accel, gyro;
        bool fresh_imu = imu_read(&accel, &gyro);
        if (fresh_imu) {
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
        in.speaker_enabled = audio_ready && fresh_imu; /* face-down mute needs current data */
        in.audio_state = speaker_state();
#endif
#ifdef CONFIG_LR_LED_TEST
        in.power.boost_ready = false;
        app.settings.play = LR_PLAY_AMBIENT; /* keep long-press power-off, never enter calibration */
#endif
        lr_app_step(&app, &in, &out);
#ifdef CONFIG_LR_SPEAKER
        if (out.audio == LR_AUDIO_CANCEL) {
            speaker_command(LR_AUDIO_CANCEL); /* do not wait for LED transmission */
        }
#endif
#ifdef CONFIG_LR_LED_TEST
        lr_led_test_step(&test_ms, &app, &in, &out);
#endif

#ifndef CONFIG_LR_LED_TEST
        if (out.boost_started || out.medium_started) {
            /* Keep the old ceiling on the admission tick. Re-sample sources
             * before displaying a frame at the requested higher budget. */
            if (!storage_save(&app.settings)) lr_app_storage_failed(&app, &out);
            out.save = false;
            lr_frame_limit(out.frame, out.boost_started ? LR_BUDGET_DEFAULT_MA : LR_BUDGET_LOW_MA);
            lr_ring_current_ma(out.frame, app.ring_ma);
        }
#endif
        /* Apply reduced light budgets before the audio worker can start a new load. */
        render_ms += dt;
        if (shed) {
            /* Stay off for this tick. Recheck the source before a fresh, limited frame. */
            lr_frame_clear(out.frame);
            lr_ring_current_ma(out.frame, app.ring_ma);
            render_ms = 20;
        } else if (render_ms >= 20 || out.audio != LR_AUDIO_NONE || out.boost_ended || out.medium_ended) {
            if (!leds_show(out.frame, in.power)) {
#ifdef CONFIG_LR_SPEAKER
                audio_ready = false;
                in.voice_enabled = false;
                speaker_command(LR_AUDIO_CANCEL);
#endif
                out.audio = LR_AUDIO_CANCEL;
            }
            render_ms = 0;
        }

        if (out.mag_on && !mag_pending && mag_ms >= MAG_PERIOD_MS) {
            mag_trigger();
            mag_pending = true;
            mag_ms = 0;
        }
#ifdef CONFIG_LR_SPEAKER
        if (out.audio != LR_AUDIO_CANCEL) speaker_command(out.audio);
        mic_set(out.mic_on || speaker_state() == LR_AUDIO_RECORDING);
#else
        mic_set(out.mic_on);
#endif
        if (out.medium_timeout || out.medium_thermal) {
            ESP_LOGI(TAG, "medium ended: timeout %d, thermal %d", out.medium_timeout, out.medium_thermal);
        }
        if (out.sleep != LR_SLEEP_NONE) {
            leds_cut();
            board_charger_set((lr_charger_pins){0});
            sleep_heat = lr_power_suspend(&power_state);
        }
        if (out.save) storage_save(&app.settings);
        if (out.sleep != LR_SLEEP_NONE) {
            power_sleep(out.sleep);
        }

        log_ms += dt;
        if (log_ms >= LOG_PERIOD_MS) {
            log_ms = 0;
            ESP_LOGI(TAG, "source cap %u mA, RGB %u mA, level %u, boost %u ms, cooldown %u ms, VBAT %d mV (%d), "
                     "RT1 %.2f C (%d), RT2 %.2f C (%d), USB %d, CC %d/%d mV, RILIM %d, charging %d, "
                     "RILIM thermal lock %d, USB session %d, unplug %u ms, cool %u ms, "
                     "medium left %u ms, low cool %u ms, "
                     "warm %d, hot %d, dim %d, dim time %u ms, dim timeout %d, off %d",
                     (unsigned)in.power.cap_ma, (unsigned)lr_frame_current_ma(out.frame),
                     (unsigned)lr_app_level(&app), (unsigned)app.boost_ms,
                     (unsigned)app.cooldown_ms, sample.vbat_mv, sample.vbat_valid, sample.rt1_c,
                     sample.rt1_valid, sample.rt2_c, sample.rt2_valid, src.pgood, src.cc1, src.cc2,
                     usb.high, src.charging, power.rilim_blocked, power_state.usb_heat_lock,
                     (unsigned)power_state.unplugged.ms, power.rilim_blocked ? (unsigned)power_state.rilim_cool.ms : 0u,
                     (unsigned)app.medium_ms, (unsigned)app.medium_cool_ms,
                     power_state.warm, power_state.hot, power_state.dim,
                     (unsigned)power_state.dim_ms, power_state.dim_timeout, power_state.overheat);
            if ((!src.pgood && src.possible_usb) || lr_cc_classify(src.cc1, src.cc2) == LR_CC_INVALID) {
                ESP_LOGW(TAG, "unconfirmed USB input or invalid CC pair, USB100 forced");
            }
            optional_log();
        }
    }
}
