/* Assembly D, v0.7.0. The v0.6.10 power model and production drivers remain
 * the authority over the RGB rail, charger, brownout and sleep entry. */
#include "board.h"
#include "drivers.h"
#include "radio.h"

#include <stdlib.h>
#include <string.h>
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_pm.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lr/ring.h"
#include "lr/sense.h"

static const char *TAG = "agent";
static lr_app app;
static lr_app_output out;
static lr_agent_controller controller;
static RTC_DATA_ATTR lr_thermal_memory sleep_heat;

typedef struct {
    bool pgood, charging, conflict;
    int cc1, cc2;
} source;

static source read_source(void)
{
    source s = {
        .cc1 = lr_cc_from_adc_mv(adc_read_mv(ADC_CH_CC1)),
        .cc2 = lr_cc_from_adc_mv(adc_read_mv(ADC_CH_CC2)),
        .pgood = board_power_good(), .charging = board_charging()
    };
    s.conflict = !s.pgood && lr_usb_present(s.pgood, s.charging, s.cc1, s.cc2);
    return s;
}

static lr_power_input read_power(source s, uint32_t elapsed)
{
    lr_power_input in = {.external_power = s.pgood, .usb_conflict = s.conflict, .dt_ms = elapsed};
    in.vbat_mv = lr_vbat_from_adc_mv(adc_read_mv(ADC_CH_VBAT));
    in.vbat_valid = lr_vbat_plausible(in.vbat_mv);
    in.rt1_valid = lr_ntc_from_adc_mv(adc_read_mv(ADC_CH_RT1), &in.rt1_c);
    in.rt2_valid = lr_rt2_from_adc_mv(adc_read_mv(ADC_CH_RT2), &in.rt2_c);
    return in;
}

static lr_power_input initial_power(lr_wake wake, lr_power_state *state)
{
    if (wake == LR_WAKE_COLD) vTaskDelay(pdMS_TO_TICKS(600));
    lr_power_input before = read_power(read_source(), 0);
    lr_app_observe_pgood(&app, before.external_power);
    vTaskDelay(pdMS_TO_TICKS(100));
    lr_power_input in = read_power(read_source(), 0);
    lr_app_observe_pgood(&app, in.external_power);
    if (!in.external_power && (before.external_power || before.usb_conflict)) in.usb_conflict = true;
    if (!before.vbat_valid || abs(in.vbat_mv - before.vbat_mv) > 100) in.vbat_valid = false;
    lr_power_startup_temperatures(state, &before, &in);
    return in;
}

static _Noreturn void sleep_now(const lr_power_state *state, lr_sleep kind)
{
    leds_cut();
    board_charger_set((lr_charger_pins){0});
    sleep_heat = lr_power_suspend(state);
    radio_quiesce();
    power_sleep(kind);
}

void app_main(void)
{
    board_init(); /* including permanent MAX98357A shutdown */
    bool imu_ok = i2c_bus_init() == ESP_OK && imu_init() == ESP_OK;
    lr_wake wake = power_wake_reason();
    storage_init();
    if (adc_init() != ESP_OK) ESP_LOGW(TAG, "ADC unavailable, keep outputs off");
    bool mag_ok = mag_init() == ESP_OK;
    bool leds_ok = leds_init() == ESP_OK;
    bool mic_ok = mic_init() == ESP_OK; /* clock off except the offline music game */
    lr_settings saved;
    storage_load(&saved);
    lr_app_init(&app, &saved, wake);
    lr_agent_controller_init(&controller, wake);
    lr_power_state state = {0};
    if (wake != LR_WAKE_COLD) lr_power_resume(&state, sleep_heat);
    lr_power_input sample = initial_power(wake, &state);
    lr_power_limit power = lr_power_update(&state, &sample);
    if (power.shutdown) sleep_now(&state, LR_SLEEP_OFF);
    if (app.settings.level == 1 && !storage_save(&app.settings)) lr_app_storage_failed(&app, &out);

    /* No external 32 kHz crystal assumed. Keep USB/JTAG and the guard ADC
     * available. DFS + BLE modem sleep, not automatic chip light sleep. */
    esp_pm_config_t pm = {.max_freq_mhz = 160, .min_freq_mhz = 80, .light_sleep_enable = false};
    if (esp_pm_configure(&pm) != ESP_OK) ESP_LOGW(TAG, "DFS unavailable");
    ESP_LOGI(TAG, "v0.7.0 Agent / BLE, microphone and speaker on Mac");
    lr_usb_state usb = {0};
    lr_app_input in = {.accel = {0, 0, 1}};
    lr_audio_meter meter = {0};
    uint32_t slow_ms = 0, mag_ms = 20, log_ms = 0, render_ms = 0;
    bool mag_pending = false;
    int64_t last = esp_timer_get_time();
    TickType_t tick = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&tick, pdMS_TO_TICKS(10));
        int64_t now_us = esp_timer_get_time();
        uint32_t elapsed = (uint32_t)((now_us - last) / 1000);
        last += (int64_t)elapsed * 1000;
        if (elapsed > 20) tick = xTaskGetTickCount(); /* no burst of catch-up samples */
        in.elapsed_ms = elapsed;
        in.dt_ms = elapsed > 100 ? 100 : elapsed;
        if ((app.settings.level == 1 && app.medium_ms <= elapsed) ||
            (app.boost_ms && app.boost_ms <= elapsed)) {
            leds_cut();
            memset(app.ring_ma, 0, sizeof(app.ring_ma));
        }
        in.key_down = board_key_down();
        source src = read_source();
        in.external_power = src.pgood;
        slow_ms += elapsed;
        if (slow_ms >= 100 || sample.external_power != src.pgood || sample.usb_conflict != src.conflict) {
            sample = read_power(src, slow_ms);
            power = lr_power_update(&state, &sample);
            slow_ms = 0;
        }
        bool was_high = usb.high;
        lr_charger_pins pins;
        uint32_t last_cap = in.power.cap_ma;
        in.power = lr_supply_update(&usb, &pins, power, src.pgood, src.charging,
                                    state.battery_seen, src.cc1, src.cc2, elapsed);
        bool shed = lr_power_shed_load(in.power, last_cap, was_high && !usb.high);
        if (shed) {
            leds_cut();
            memset(app.ring_ma, 0, sizeof(app.ring_ma));
        }
        if (!lr_power_allows_audio(in.power) || in.power.rilim_blocked) {
            radio_submit(&(lr_agent_command){0});
        }
        board_charger_set(pins);
        if (in.power.shutdown) sleep_now(&state, LR_SLEEP_OFF);

        lr_vec3 accel, gyro;
        bool fresh = imu_ok && imu_read(&accel, &gyro);
        if (fresh) {
            in.accel = lr_imu_to_device(accel);
            in.gyro = lr_imu_to_device(gyro);
        }
        in.mag_fresh = false;
        mag_ms += in.dt_ms;
        if (mag_pending) {
            lr_vec3 field;
            if (mag_read(&field)) {
                in.mag = lr_mag_to_device(field);
                in.mag_fresh = true;
                mag_pending = false;
            } else if (mag_ms >= 100) mag_pending = false;
        }
        in.audio_level = out.mic_on ? lr_audio_level(&meter, mic_rms(), in.dt_ms) : 0;
        lr_agent_command cmd;
        lr_agent_peer peer = radio_snapshot();
        lr_agent_step(&controller, &app, &in, &out, &peer, (uint32_t)(esp_timer_get_time() / 1000),
                      fresh && leds_ok, &cmd);
        radio_submit(&cmd);
        if (out.boost_started || out.medium_started) {
            if (!storage_save(&app.settings)) lr_app_storage_failed(&app, &out);
            out.save = false;
            lr_frame_limit(out.frame, out.boost_started ? LR_BUDGET_DEFAULT_MA : LR_BUDGET_LOW_MA);
            lr_ring_current_ma(out.frame, app.ring_ma);
        }
        render_ms += in.dt_ms;
        if (shed) {
            lr_frame_clear(out.frame);
            memset(app.ring_ma, 0, sizeof(app.ring_ma));
            render_ms = 20;
        } else if (render_ms >= 20 || out.boost_ended || out.medium_ended || controller.switched ||
                   out.sleep != LR_SLEEP_NONE) {
            if (!leds_show(out.frame, in.power)) {
                leds_ok = false;
                radio_submit(&(lr_agent_command){0});
            }
            render_ms = 0;
        }
        if (mag_ok && out.mag_on && !mag_pending && mag_ms >= 20) {
            mag_trigger();
            mag_pending = true;
            mag_ms = 0;
        }
        mic_set(mic_ok && controller.offline && out.mic_on);
        if (out.sleep != LR_SLEEP_NONE) {
            leds_cut();
            board_charger_set((lr_charger_pins){0});
        }
        if (out.save) storage_save(&app.settings);
        if (out.sleep != LR_SLEEP_NONE) sleep_now(&state, out.sleep);

        log_ms += elapsed;
        if (log_ms >= 10000) {
            log_ms = 0;
            ESP_LOGI(TAG, "mode=%s paired=%d cap=%u RGB=%u mA VBAT=%d RT1=%.2f RT2=%.2f "
                          "RILIM=%d heap_min=%u",
                     controller.offline ? "local" : "agent", peer.paired, (unsigned)in.power.cap_ma,
                     (unsigned)lr_frame_current_ma(out.frame), sample.vbat_mv, sample.rt1_c, sample.rt2_c,
                     usb.high, (unsigned)esp_get_minimum_free_heap_size());
        }
    }
}
