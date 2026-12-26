/* Light Ring v0.6.2: deterministic host replay of components/core.
 * Times are nominal 10 ms input ticks and 20 ms display slots. The operating
 * system, switching delays, LED logic overhead and heat are not simulated.
 * Currents are PWM equivalents from actual 8-bit RGB, not peak supply values.
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "lr/app.h"
#include "lr/ring.h"
#include "lr/sense.h"

enum { STEP = 10, FRAME = 20, BOOST_START = 300, BOOST_END = BOOST_START + LR_BOOST_MS };
typedef struct {
    double current[18000];
    int n, active, starts, lit_frames, leds, max_leds, channels, max_channels;
    int mic, mag, first_level, last_level, boost_frames;
    double total, ring[LR_RING_COUNT], peak_pixel, sound;
} stats;

static int compare(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void observe(stats *s, const lr_app *app, const lr_app_input *in,
                    const lr_app_output *out, const lr_rgb *frame)
{
    int lit = 0, count = 0, sum = 0;
    const double unit = LR_LED_CHANNEL_MA / 255.;
    for (int j = 0; j < LR_LED_COUNT; ++j) {
        lr_rgb px = frame[j];
        int total = px.r + px.g + px.b;
        sum += total;
        lit += total > 0;
        count += (px.r != 0) + (px.g != 0) + (px.b != 0);
        s->peak_pixel = fmax(s->peak_pixel, total * unit);
        s->ring[lr_ring_of(j)] += total * unit;
    }
    assert(s->n < 18000);
    if (!s->n) s->first_level = lr_app_level(app);
    s->last_level = lr_app_level(app);
    s->boost_frames += app->boost_ms != 0;
    s->starts += sum > 0 && !s->active;
    s->active = sum != 0;
    s->lit_frames += s->active;
    s->leds += lit;
    s->channels += count;
    if (lit > s->max_leds) s->max_leds = lit;
    if (count > s->max_channels) s->max_channels = count;
    s->mic += out->mic_on || in->audio_state == LR_AUDIO_RECORDING;
    s->mag += out->mag_on;
    s->sound += in->audio_level;
    s->current[s->n++] = sum * unit;
    s->total += sum * unit;
}

static void print_row(stats *s, const char *name, int requested, int cap, int external,
                      lr_sleep sleep, const char *profile)
{
    int n = s->n;
    assert(n > 0);
    double k = 1. / n;
    qsort(s->current, n, sizeof(double), compare);
    printf("%s,%d,%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%.6f,%d,%.6f,%d,"
           "%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%d,%d,%s\n",
           name, requested, cap, external, n, s->current[0], s->total*k, s->current[n/2],
           s->current[(int)(.95*n)], s->current[n-1], s->lit_frames*k, s->starts,
           s->leds*k, s->max_leds, s->channels*k, s->max_channels, s->peak_pixel,
           s->ring[0]*k, s->ring[1]*k, s->ring[2]*k, s->mic*k, s->mag*k, s->sound*k,
           sleep, s->first_level, s->last_level, s->boost_frames, profile);
}

#define IS(s) (strcmp(name, (s)) == 0)

static float audio_input(const char *name, int t, bool active, lr_audio_meter *meter)
{
    if (!active) return 0;
    if (IS("sound025")) return .25f;
    if (IS("sound050")) return .50f;
    if (IS("sound075")) return .75f;
    if (IS("sound100")) return 1.f;
    /* Synthetic 120 bpm, sampled by a 16 ms RMS block after 100 ms warmup. */
    int beat_ms = ((t / 16) * 16) % 500;
    float rms = t <= 100 ? 0 : IS("flat_rms") || beat_ms < 100 ? .006f : .0001f;
    return IS("flat_rms") || IS("beat120") ? lr_audio_level(meter, rms, STEP) : 0;
}

static void scenario(const char *name, lr_play_id play, int request, int cap, int external)
{
    static stats s, after;
    memset(&s, 0, sizeof(s));
    memset(&after, 0, sizeof(after));
    bool high = request == 2, compass = play == LR_PLAY_COMPASS;
    bool follow = high && cap == 500 && !external && !compass && IS("rainbow");
    bool idle = IS("default_idle") || IS("mid_idle") || IS("high_idle") || IS("usb_idle") ||
                IS("overheat") || IS("down") || IS("usb100_none") || IS("wake_motion");
    lr_settings saved;
    lr_settings_default(&saved);
    saved.level = high ? 1 : request; /* only real low or medium NVS values */
    saved.play = high && compass ? LR_PLAY_SPIN : play;
    if (IS("compass_north") || IS("compass_disturbed")) {
        saved.mag.valid = true;
        saved.mag.ref_field = 50;
    }
    lr_app app;
    lr_app_init(&app, &saved, IS("wake_motion") ? LR_WAKE_MOTION : LR_WAKE_COLD);
    lr_app_input in = {.dt_ms=STEP, .elapsed_ms=STEP, .accel={0,0,1}};
    lr_app_output out = {0};
    lr_audio_meter meter = {0};
    if (IS("down")) in.accel.z = -1;
    if (IS("tilt30")) in.accel = lr_v3(.5f, 0, .8660254f);
    if (IS("spin360")) in.gyro.z = 360;
    /* The worker is not run on host. Forced states sample indicator colours only. */
    if (IS("recording")) {
        in.audio_state = LR_AUDIO_RECORDING;
        lr_button_ignore_current(&app.button);
    }
    if (IS("online_wait")) in.audio_state = LR_AUDIO_WAITING;
    if (IS("reply")) in.audio_state = LR_AUDIO_SPEAKING;
    if (IS("sfx")) in.audio_state = LR_AUDIO_EFFECT;
    in.speaker_enabled = in.audio_state != LR_AUDIO_IDLE;
    in.voice_enabled = in.speaker_enabled && in.audio_state != LR_AUDIO_EFFECT;

    lr_power_state ps = {0};
    lr_usb_state usb = {0};
    lr_power_input sample = {.vbat_valid=true, .vbat_mv=3900};
    sample.rt1_valid = lr_ntc_from_adc_mv(641, &sample.rt1_c);
    sample.rt2_valid = lr_rt2_from_adc_mv(361, &sample.rt2_c); /* ~35 C */
    if (!external && !high && cap == 100) sample.vbat_mv = 3600;
    if (!external && !high && cap == 250) sample.rt2_valid = lr_rt2_from_adc_mv(454, &sample.rt2_c);
    if (IS("overheat")) sample.rt2_valid = lr_rt2_from_adc_mv(538, &sample.rt2_c);
    sample.external_power = external && cap != 30 && !high;
    lr_power_limit raw = lr_power_update(&ps, &sample);
    int start = FRAME, duration = 180000;
    const char *profile = cap == 100 ? "low_voltage" : cap == 250 ? "warm" : "battery";
    if (external) {
        profile = cap == 30 ? "usb100_after_battery" : cap == 0 ? "usb100_cold" : "rilim";
        if (cap == 100) start = 220; /* after 200 ms stable CC */
    }
    if (high) {
        start = BOOST_START;
        duration = LR_BOOST_MS;
        profile = "double_tap_60s";
        if (cap != 500 || compass) {
            /* Trigger on a cool battery, then change source/temperature at
             * 400 ms or click from Spin into Compass. Sample after settling. */
            start = 1000;
            duration = 180000;
            profile = external ? (cap == 30 ? "boost_to_usb100" : "boost_to_rilim") :
                      cap == 100 ? "boost_to_low_voltage" :
                      cap == 250 ? "boost_to_warm" : "boost_to_compass";
        }
    }
    if (idle) {
        start = FRAME;
        duration = 360000;
        profile = high ? "double_tap_to_standby" : "idle";
    }
    if (in.speaker_enabled) {
        duration = IS("recording") ? 5400 : IS("sfx") ? 12000 : 18000;
        profile = "indicator_only";
    }
    int show_ms = 0, slow_ms = 0, activations = 0;
    int end = start + duration - FRAME;
    int until = follow ? BOOST_END + LR_COOLDOWN_MS - FRAME : end;
    lr_rgb displayed[LR_LED_COUNT] = {0};
    for (int t = STEP; t <= until; t += STEP) {
        bool pg = external && (!high || t >= 400);
        int cc = !pg ? 0 : cap == 100 ? 970 : 400;
        if (high && !external && t == 400) {
            if (cap == 100) sample.vbat_mv = 3600;
            if (cap == 250) sample.rt2_valid = lr_rt2_from_adc_mv(454, &sample.rt2_c);
        }
        slow_ms += STEP;
        if (slow_ms >= 100 || sample.external_power != pg) {
            sample.external_power = pg;
            sample.usb_conflict = !pg && lr_usb_present(pg, false, cc, 0);
            sample.dt_ms = slow_ms;
            raw = lr_power_update(&ps, &sample);
            slow_ms = 0;
        }
        in.external_power = pg;
        uint32_t prev_cap = in.power.cap_ma;
        bool was_high = usb.high;
        lr_charger_pins pins;
        in.power = lr_supply_update(&usb, &pins, raw, pg, false, ps.battery_seen, cc, 0, STEP);
        bool shed = lr_power_shed_load(in.power, prev_cap, was_high && !usb.high);
        assert(!pg || in.power.cap_ma <= 100);
        assert(!pins.en2 || (pg && in.power.rilim));
        in.key_down = IS("recording") || (high && (t <= 80 || (t > 190 && t <= 270) ||
                                          (compass && t > 400 && t <= 480)));
        if (IS("breath")) in.accel.z = t == 10 || t == 30 || t == 50 ? 2.2f : 1.f;
        in.mag_fresh = out.mag_on && t % FRAME == 0;
        in.mag = lr_v3(IS("compass_disturbed") ? 80 : 50, 0, 0);
        in.audio_level = audio_input(name, t, out.mic_on, &meter);
        lr_app_step(&app, &in, &out);
        assert(app.settings.level <= 1);
        if (out.boost_started) {
            ++activations;
            assert(high && t == BOOST_START && app.settings.cooling && out.save);
            /* main.c holds the first frame at medium for the NVS write. */
            lr_frame_limit(out.frame, LR_BUDGET_DEFAULT_MA);
            lr_ring_current_ma(out.frame, app.ring_ma);
        }
        show_ms += STEP;
        if (shed) {
            lr_frame_clear(displayed);
            show_ms = FRAME;
        } else if (show_ms >= FRAME || out.audio != LR_AUDIO_NONE || out.boost_ended) {
            memcpy(displayed, out.frame, sizeof(displayed));
            show_ms = 0;
        }
        if (out.sleep) lr_frame_clear(displayed);
        assert(lr_frame_current_ma(displayed) <= in.power.cap_ma);
        if (t == BOOST_END && high && cap == 500 && !compass) {
            assert(out.boost_ended && lr_app_level(&app) == 1 && app.cooldown_ms == 60000);
        }
        if (t % FRAME == 0 && t >= start) {
            if (!idle) assert(in.power.cap_ma == (unsigned)cap && app.settings.play == play);
            observe(t <= end ? &s : &after, &app, &in, &out, displayed);
        }
        if (out.sleep) break;
    }
    assert(activations == high);
    print_row(&s, name, request, cap, external, out.sleep, profile);
    if (follow) print_row(&after, "rainbow_after_boost", 1, 500, 0, out.sleep, "same_run_cooldown");
}

int main(void)
{
    puts("scenario,level,source_cap_mA,external,frames20ms,min_mA,mean_mA,median_mA,p95_mA,max_mA,"
         "VLED_duty,starts,lit_leds_mean,lit_leds_max,nonzero_channels_mean,nonzero_channels_max,"
         "individual_pixel_peak_mA,outer_mean_mA,middle_mean_mA,inner_mean_mA,mic_duty,mag_duty,"
         "sound_level_mean,sleep_request,actual_level_start,actual_level_end,boost_frames20ms,profile");
    static const struct { const char *name; lr_play_id play; } modes[] = {
        {"rainbow", LR_PLAY_AMBIENT}, {"breath", LR_PLAY_AMBIENT},
        {"silent", LR_PLAY_SOUND}, {"flat_rms", LR_PLAY_SOUND}, {"beat120", LR_PLAY_SOUND},
        {"sound025", LR_PLAY_SOUND}, {"sound050", LR_PLAY_SOUND},
        {"sound075", LR_PLAY_SOUND}, {"sound100", LR_PLAY_SOUND},
        {"level", LR_PLAY_LEVEL}, {"tilt30", LR_PLAY_LEVEL},
        {"spin_rest", LR_PLAY_SPIN}, {"spin360", LR_PLAY_SPIN},
        {"compass_uncal", LR_PLAY_COMPASS}, {"compass_north", LR_PLAY_COMPASS},
        {"compass_disturbed", LR_PLAY_COMPASS}
    };
    const int caps[] = {500, 250, 100};
    for (int l = 0; l < 3; ++l) {
        for (unsigned i = 0; i < sizeof(caps)/sizeof(caps[0]); ++i)
            for (unsigned j = 0; j < sizeof(modes)/sizeof(modes[0]); ++j)
                scenario(modes[j].name, modes[j].play, l, caps[i], 0);
        scenario("compass_usb", LR_PLAY_COMPASS, l, 100, 1);
        scenario("usb100_battery", LR_PLAY_AMBIENT, l, 30, 1);
        scenario("rilim", LR_PLAY_AMBIENT, l, 100, 1);
        scenario("derate", LR_PLAY_AMBIENT, l, 100, 0);
    }
    scenario("mid_idle", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("default_idle", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("high_idle", LR_PLAY_AMBIENT, 2, 500, 0);
    scenario("usb_idle", LR_PLAY_AMBIENT, 1, 100, 1);
    scenario("down", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("wake_motion", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("usb100_none", LR_PLAY_AMBIENT, 1, 0, 1);
    scenario("overheat", LR_PLAY_AMBIENT, 1, 0, 0);
    scenario("recording", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("online_wait", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("reply", LR_PLAY_AMBIENT, 1, 500, 0);
    scenario("sfx", LR_PLAY_AMBIENT, 1, 500, 0);
    return 0;
}
