/* Host-only key and microphone fixture for three independent film cuts.
 * The firmware decides all actions, colour, budgets and play transitions.
 * Feed the two local audio excerpts as contiguous signed 32 kHz mono PCM. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "lr/app.h"
#include "lr/ring.h"
#include "lr/sense.h"

enum { STEP = 10, PCM_MS = 16, BLOCK = 512, WARMUP = 6 };
enum { PRIME_MS = (4 + 1 + 3) * 5, DRAIN_MS = (4 + 1) * 5 }; /* speaker.c, nominal, not measured */
enum shot { OPEN, FEEDBACK, VOICE };
_Static_assert(sizeof(lr_rgb) == 3 && LR_LED_COUNT == 76 && LR_REPLY_RATE == 24000, "Update cue I/O");

static int32_t track[3600 * 32];
static int mode_ms, level_ms;

static void load_track(int ms) {
    size_t count = ms * 32;
    if (count > sizeof(track) / sizeof(*track) || fread(track, sizeof(*track), count, stdin) != count)
        exit(2);
}

static bool pressed(enum shot s, int t) {
    if (s == OPEN)
        return t >= 8450 && t < 8540;
    if (s == FEEDBACK)
        return (t >= 26000 && t < 26080) || (t >= 27020 && t < 27100) || (t >= 27230 && t < 27310);
    return (t >= 51800 && t < 51900) || (t >= 51990 && t < 55070);
}

static void run(enum shot s, int start, int end, int preroll) {
    lr_settings saved;
    lr_settings_default(&saved);
    saved.play = s == FEEDBACK ? LR_PLAY_SOUND : LR_PLAY_AMBIENT;
    saved.level = s == FEEDBACK ? 0 : 1;
    lr_app app;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    lr_app_input in = {.dt_ms = STEP,
                       .elapsed_ms = STEP,
                       .accel = {0, 0, 1},
                       .speaker_enabled = true,
                       .voice_enabled = s == VOICE};
    lr_app_output out = {0};
    lr_power_state power = {0};
    lr_usb_state usb = {0};
    lr_power_input sample = {.vbat_valid = true,
                             .vbat_mv = 3900,
                             .rt1_valid = true,
                             .rt2_valid = true,
                             .rt1_c = 25,
                             .rt2_c = 25};
    lr_power_limit raw = lr_power_update(&power, &sample);
    lr_audio_meter meter = {0};
    int capture = 0, blocks = 0, effect_until = 0;
    int track_start = s == FEEDBACK ? start - preroll : start;
    float rms = 0;
    for (int t = start - preroll; t < end; t += STEP) {
        if (t % 100 == 0) {
            sample.dt_ms = 100;
            raw = lr_power_update(&power, &sample);
        }
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, false, false, power.battery_seen, 0, 0, STEP);
        if (in.audio_state == LR_AUDIO_EFFECT && t >= effect_until)
            in.audio_state = LR_AUDIO_IDLE;
        in.key_down = pressed(s, t);
        if (out.mic_on) {
            while (capture + (blocks + 1) * PCM_MS <= t) {
                int offset = (capture - track_start) * 32 + blocks * BLOCK;
                assert(s != VOICE && offset >= 0 && offset + BLOCK <= (end - track_start) * 32);
                if (++blocks > WARMUP)
                    rms = lr_audio_rms(track + offset, BLOCK);
            }
            in.audio_level = lr_audio_level(&meter, rms, STEP);
        } else {
            capture = t;
            blocks = 0;
            rms = in.audio_level = 0;
        }
        lr_app_step(&app, &in, &out);
        assert(app.mode == LR_MODE_ACTIVE && !app.boost_ms && lr_app_level(&app) <= 1);
        assert(out.sleep == LR_SLEEP_NONE && out.audio != LR_AUDIO_CANCEL);
        switch (out.audio) {
        case LR_AUDIO_MODE:
        case LR_AUDIO_LEVEL:
            in.audio_state = LR_AUDIO_EFFECT;
            effect_until = t + PRIME_MS + (out.audio == LR_AUDIO_MODE ? mode_ms : level_ms) + DRAIN_MS;
            break;
        case LR_AUDIO_RECORD:
            in.audio_state = LR_AUDIO_RECORDING;
            break;
        case LR_AUDIO_SEND:
            in.audio_state = LR_AUDIO_WAITING;
            break;
        default:
            break;
        }
        if (t < start)
            continue;
        uint8_t info[] = {in.key_down, app.settings.play, lr_app_level(&app),
                          out.audio,   in.audio_state,    out.mic_on};
        if (in.audio_state == LR_AUDIO_EFFECT) {
            assert(!out.mic_on && lr_frame_current_ma(out.frame) <= LR_BUDGET_LOW_MA);
        }
        assert(lr_frame_current_ma(out.frame) <= LR_BUDGET_DEFAULT_MA);
        if (fwrite(out.frame, 1, sizeof(out.frame), stdout) != sizeof(out.frame) ||
            fwrite(info, 1, sizeof(info), stdout) != sizeof(info))
            exit(3);
    }
}

int main(int argc, char **argv) {
    if (argc != 3)
        return 1;
    mode_ms = atoi(argv[1]);
    level_ms = atoi(argv[2]);
    if (mode_ms != 145 || level_ms != 160)
        return 1;
    /* Step zero in fields.py represents the first sample after 20 ms.
     * Match its play clock at 6.00 s and its pre-rolled voice at 52.00 s. */
    load_track(3600);
    run(OPEN, 6000, 9600, 6010);
    /* The sound mode was already metering the track during the rear view. */
    load_track(3000);
    run(FEEDBACK, 26000, 28000, 1000);
    run(VOICE, 51600, 56000, 1410);
    return 0;
}
