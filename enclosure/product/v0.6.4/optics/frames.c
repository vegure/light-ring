/* Host-only. Reuse the published firmware's state machine and integer limiter. */
#include <assert.h>
#include <stdio.h>
#include "lr/app.h"
#include "lr/ring.h"
#include "lr/sense.h"

static void save(const char *id, lr_rgb *pixels)
{
    assert(lr_frame_current_ma(pixels) <= LR_BUDGET_DEFAULT_MA);
    for (int i = 0; i < LR_LED_COUNT; ++i)
        printf("%s,D%d,%u,%u,%u\n", id, i + 101,
               pixels[i].r, pixels[i].g, pixels[i].b);
}

int main(void)
{
    _Static_assert(LR_LED_COUNT == 76 && LR_LED_CHANNEL_MA == 12 &&
                   LR_BUDGET_DEFAULT_MA == 250, "Review display scaling");
    lr_settings saved;
    lr_settings_default(&saved);
    saved.level = 1;
    saved.play = LR_PLAY_AMBIENT;
    lr_app app;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    lr_app_input in = {.dt_ms=10, .elapsed_ms=10, .accel={0,0,1}};
    lr_app_output out = {0};
    lr_power_state ps = {0};
    lr_usb_state usb = {0};
    lr_power_input sample = {.vbat_valid=true, .vbat_mv=3900, .rt1_valid=true,
                             .rt2_valid=true, .rt1_c=25, .rt2_c=25};
    lr_power_limit raw = lr_power_update(&ps, &sample);
    for (int t = 10; t <= 1000; t += 10) {
        if (t % 100 == 0) {
            sample.dt_ms = 100;
            raw = lr_power_update(&ps, &sample);
        }
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, false, false, ps.battery_seen, 0, 0, 10);
        lr_app_step(&app, &in, &out);
    }
    puts("frame,reference,r,g,b");
    assert(app.mode == LR_MODE_ACTIVE && lr_app_level(&app) == 1);
    save("rainbow", out.frame);
    // Green phase of the factory scanner, middle ring first package.
    uint32_t ms = 200 * (LR_LED_COUNT + lr_rings[1].first);
    lr_led_test_step(&ms, &app, &in, &out);
    assert(out.frame[36].g == 16);
    save("spot", out.frame);
    // Jump to middle-ring compensation display; not a calibration run.
    app.mode = LR_MODE_MAG_LEDS;
    app.comp_step = 2;
    lr_app_step(&app, &in, &out);
    assert(out.frame[36].r && !out.frame[0].r && !out.frame[60].r);
    save("middle", out.frame);
    // Controlled three-colour stimulus for the comparison, not a user mode.
    const lr_rgb colours[] = {{96,0,0},{0,96,0},{0,0,96}};
    for (int i = 0; i < LR_LED_COUNT; ++i) out.frame[i] = colours[lr_ring_of(i)];
    lr_frame_limit(out.frame, LR_BUDGET_DEFAULT_MA);
    save("bands", out.frame);
}

