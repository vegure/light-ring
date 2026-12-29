/* Host-only inertial, magnetic and microphone fixtures. No device or network I/O.
 * Each 20 ms record is 76 RGB triplets followed by three float angles in degrees.
 * Feed the music segment as 32 kHz mono signed 32-bit PCM on standard input. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "lr/app.h"
#include "lr/ring.h"
#include "lr/sense.h"

_Static_assert(sizeof(lr_rgb) == 3 && sizeof(float) == 4 && LR_LED_COUNT == 76 &&
                   LR_LED_CHANNEL_MA == 12 && LR_BUDGET_DEFAULT_MA == 250,
               "Review output format");

typedef enum { RAINBOW, AMBIENT, MUSIC, LEVEL, FLICK, COMPASS } stage;

static float ease(float x) {
    x = fminf(1, fmaxf(0, x));
    return x * x * (3 - 2 * x);
}

static void emit(lr_app_output *out, float tilt, float yaw, float north) {
    float pose[3] = {tilt, yaw, north};
    if (fwrite(out->frame, 1, sizeof(out->frame), stdout) != sizeof(out->frame) ||
        fwrite(pose, 1, sizeof(pose), stdout) != sizeof(pose)) {
        perror("Writing frames");
        exit(1);
    }
}

static void play(stage scene, int length_ms) {
    /* Prime warm breathing with the stock firmware's shake detector. */
    int pre = scene == AMBIENT ? 3000 : 0;
    lr_settings saved;
    lr_settings_default(&saved);
    saved.level = 1;
    if (scene == MUSIC)
        saved.play = LR_PLAY_SOUND;
    if (scene == FLICK)
        saved.play = LR_PLAY_SPIN;
    if (scene == LEVEL)
        saved.play = LR_PLAY_LEVEL;
    if (scene == COMPASS) {
        saved.play = LR_PLAY_COMPASS;
        saved.mag.valid = true;
        saved.mag.ref_field = 50;
    }
    lr_app app;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    lr_app_input in = {.dt_ms = 10,
                       .elapsed_ms = 10,
                       .accel = {0, 0, 1},
                       .voice_enabled = false,
                       .speaker_enabled = false};
    lr_app_output out = {0};
    lr_power_state ps = {0};
    lr_usb_state usb = {0};
    lr_power_input sample = {.vbat_valid = true,
                             .vbat_mv = 3900,
                             .rt1_valid = true,
                             .rt2_valid = true,
                             .rt1_c = 25,
                             .rt2_c = 25};
    lr_power_limit raw = lr_power_update(&ps, &sample);
    lr_audio_meter meter = {0};
    float tilt = 0, yaw = 0, rms = 0;
    int blocks = 0;
    for (int t = 10 - pre; t <= length_ms; t += 10) {
        if (t % 100 == 0) {
            sample.dt_ms = 100;
            raw = lr_power_update(&ps, &sample);
        }
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, false, false, ps.battery_seen, 0, 0, 10);
        float sec = t / 1000.0f;
        if (scene == AMBIENT)
            in.accel.z = (t == -2900 || t == -2700 || t == -2500) ? 2.4f : 1;
        if (scene == MUSIC) {
            /* Same six 16 ms warm-up blocks as firmware/main/mic.c. At each
             * app tick only the most recently completed block is available. */
            while ((blocks + 1) * 16 <= t - 10) {
                int32_t pcm[512];
                if (fread(pcm, sizeof(pcm[0]), 512, stdin) != 512) {
                    fprintf(stderr, "Incomplete 32 kHz stimulus\n");
                    exit(1);
                }
                if (++blocks > 6)
                    rms = lr_audio_rms(pcm, 512);
            }
            in.audio_level = out.mic_on ? lr_audio_level(&meter, rms, 10) : 0;
        }
        if (scene == FLICK) {
            float speed = 180 * ease(sec / .12f) * (1 - ease((sec - .55f) / .10f));
            in.gyro.z = -speed;
            yaw -= speed * .01f;
        }
        if (scene == LEVEL) {
            float last = tilt;
            tilt = 34 * (1 - ease((sec - .25f) / 3));
            in.gyro.y = t == 10 ? 0 : (tilt - last) * 100;
            float a = tilt * LR_PI / 180;
            in.accel = lr_v3(-sinf(a), 0, cosf(a));
        }
        if (scene == COMPASS) {
            /* Fixed, calibrated field. Both device and north remain still. */
            in.mag = lr_v3(0, 30, -40);
            in.mag_fresh = true;
        }
        lr_app_step(&app, &in, &out);
        assert(app.mode == LR_MODE_ACTIVE && lr_app_level(&app) == 1);
        if (t > 0 && t % 20 == 0) {
            if (scene == AMBIENT)
                assert(app.play_state.variant == 1);
            if (scene == COMPASS)
                assert(app.compass.initialised && !app.compass.disturbed);
            assert(lr_frame_current_ma(out.frame) <= 250);
            emit(&out, tilt, yaw, scene == COMPASS ? app.compass.north_deg : 90);
        }
    }
}

int main(void) {
    play(RAINBOW, 12000);
    play(AMBIENT, 4000);
    play(MUSIC, 8000);
    play(LEVEL, 4000);
    play(FLICK, 4000);
    play(COMPASS, 4000);
    return 0;
}
