/* Synthetic sensor inputs to the real host-compiled firmware, no hardware I/O.
 * Emit consecutive 76-pixel RGB frames. Each scene is a fresh active start.
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "lr/app.h"
#include "lr/sense.h"

int main(int argc, char **argv)
{
    _Static_assert(sizeof(lr_rgb) == 3 && LR_LED_COUNT == 76 &&
                   LR_LED_CHANNEL_MA == 12 && LR_BUDGET_DEFAULT_MA == 250, "Pixel format");
    assert(argc == 3);
    int scene = atoi(argv[1]), duration = 1000 * atoi(argv[2]);
    assert(scene >= 0 && scene <= 4 && duration > 0);
    lr_settings saved;
    lr_settings_default(&saved);
    saved.level = 1;
    saved.play = scene == 0 ? LR_PLAY_AMBIENT : scene == 1 ? LR_PLAY_SPIN : LR_PLAY_LEVEL;
    lr_app app;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    lr_app_input in = {.dt_ms=10, .elapsed_ms=10, .accel={0,0,1}};
    lr_app_output out = {0};
    lr_power_state ps = {0};
    lr_usb_state usb = {0};
    lr_power_input v = {.vbat_valid=true, .vbat_mv=3900, .rt1_valid=true, .rt2_valid=true,
                        .rt1_c=25, .rt2_c=25};
    lr_power_limit raw = lr_power_update(&ps, &v);
    for (int t=10; t<=duration; t+=10) {
        if (t % 100 == 0) {
            v.dt_ms = 100;
            raw = lr_power_update(&ps, &v);
        }
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, false, false, ps.battery_seen, 0, 0, 10);
        if (scene == 1) in.gyro.z = -90;
        if (scene >= 2) {
            const float projection[] = {.55f, .30f, .15f};
            float s = projection[scene - 2], angle = t * 2 * LR_PI / duration;
            in.accel = lr_v3(-s*cosf(angle), -s*sinf(angle), sqrtf(1-s*s));
        }
        lr_app_step(&app, &in, &out);
        if (t % 20 == 0) {
            assert(app.mode == LR_MODE_ACTIVE && lr_app_level(&app) == 1);
            assert(lr_frame_current_ma(out.frame) <= 250);
            if (fwrite(out.frame, sizeof(lr_rgb), LR_LED_COUNT, stdout) != LR_LED_COUNT) return 1;
        }
    }
    return 0;
}
