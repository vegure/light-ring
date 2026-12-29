/* Host fixture for the optional voice configuration. Only the asynchronous
 * speaker/network status is simulated. The button, animation and current
 * limiting all run in the unmodified lr_app_step() core. No audio or I/O
 * beyond the fixed-size records on stdout. */
#include "lr/app.h"
#include "lr/ring.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

_Static_assert(sizeof(lr_rgb) == 3 && LR_LED_COUNT == 76 && LR_LED_CHANNEL_MA == 12,
               "Check RGB transport and current accounting");
_Static_assert(LR_TALK_HOLD_MS == 500 && LR_BTN_DEBOUNCE_MS == 20,
               "Re-time physical button travel and voice cues");

int main(int argc, char **argv)
{
    assert(argc == 6);
    const int start = atoi(argv[1]), wait = atoi(argv[2]), play = atoi(argv[3]);
    const int done = atoi(argv[4]), end = atoi(argv[5]);
    const int hold = start - LR_TALK_HOLD_MS - LR_BTN_DEBOUNCE_MS + 10;
    const int tap = hold - 370, up = hold - 230;
    const int release = wait - LR_BTN_DEBOUNCE_MS - 10;
    assert(tap >= 40 && up < hold && wait - start >= 500 && wait - start < LR_TALK_MAX_MS);
    assert(wait < play && play < done && done < end && end <= 60000);
    assert((done - play) * 48 <= LR_REPLY_MAX_BYTES);

    lr_settings saved;
    lr_settings_default(&saved);
    saved.play = LR_PLAY_AMBIENT;
    saved.level = 1;
    lr_app app;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    lr_app_input in = {.dt_ms = 10, .elapsed_ms = 10, .accel = {0, 0, 1},
                       .voice_enabled = true, .speaker_enabled = true};
    lr_power_state power = {0};
    lr_usb_state usb = {0};
    lr_power_input sample = {.vbat_valid = true, .vbat_mv = 3900,
                             .rt1_valid = true, .rt2_valid = true, .rt1_c = 25, .rt2_c = 25};
    lr_power_limit raw = lr_power_update(&power, &sample);
    lr_app_output out = {0};
    int recorded = 0, sent = 0;

    /* Clock continuously, including a brief lead-in already in ambient mode. */
    for (int t = -1790; t < end; t += 10) {
        if (t % 100 == 0) {
            sample.dt_ms = 100;
            raw = lr_power_update(&power, &sample);
        }
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, false, false,
                                    power.battery_seen, 0, 0, 10);
        in.key_down = (t >= tap && t < up) || (t >= hold && t < release);
        if (t == play) {
            assert(in.audio_state == LR_AUDIO_WAITING);
            in.audio_state = LR_AUDIO_SPEAKING;
        }
        if (t == done) {
            assert(in.audio_state == LR_AUDIO_SPEAKING);
            in.audio_state = LR_AUDIO_IDLE;
        }
        lr_app_step(&app, &in, &out);
        assert(app.mode == LR_MODE_ACTIVE && app.settings.play == LR_PLAY_AMBIENT);
        assert(lr_app_level(&app) == 1 && out.sleep == LR_SLEEP_NONE);
        if (out.audio == LR_AUDIO_RECORD) {
            assert(t == start && in.audio_state == LR_AUDIO_IDLE);
            in.audio_state = LR_AUDIO_RECORDING;
            recorded++;
        } else if (out.audio == LR_AUDIO_SEND) {
            assert(t == wait - 10 && in.audio_state == LR_AUDIO_RECORDING);
            in.audio_state = LR_AUDIO_WAITING;
            sent++;
        } else {
            assert(out.audio == LR_AUDIO_NONE);
        }
        if (t < 0 || t % 20 != 0) continue;
        const int phase = t < start || t >= done ? 0 : t < wait ? 1 : t < play ? 2 : 3;
        const lr_audio_state states[] = {LR_AUDIO_IDLE, LR_AUDIO_RECORDING,
                                          LR_AUDIO_WAITING, LR_AUDIO_SPEAKING};
        assert(in.audio_state == states[phase]);
        assert(lr_frame_current_ma(out.frame) <= (phase ? 30 : 250));
        if (phase) assert(app.ring_ma[0] == 0 && app.ring_ma[1] == 0 && app.ring_ma[2] > 0);
        const uint8_t header[] = {(uint8_t)phase, in.key_down, app.button.pressed};
        if (fwrite(header, 1, sizeof(header), stdout) != sizeof(header) ||
            fwrite(out.frame, 1, sizeof(out.frame), stdout) != sizeof(out.frame)) return 1;
    }
    assert(recorded == 1 && sent == 1);
    return 0;
}
