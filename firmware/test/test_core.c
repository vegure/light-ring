#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "lr/app.h"
#include "lr/audio.h"
#include "lr/ring.h"
#include "lr/sense.h"

static int failures;

#define CHECK(cond)                                                \
    do {                                                           \
        if (!(cond)) {                                             \
            printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                            \
        }                                                          \
    } while (0)

#define NEAR(a, b, tol) CHECK(fabsf((float)(a) - (float)(b)) <= (tol))

static void test_ring(void)
{
    /* chain order and ring boundaries */
    CHECK(lr_ring_of(0) == 0 && lr_ring_of(35) == 0 && lr_ring_of(36) == 1);
    CHECK(lr_ring_of(59) == 1 && lr_ring_of(60) == 2 && lr_ring_of(75) == 2 && lr_ring_of(76) == -1);
    /* outer ring straddles the USB connector at 270 deg */
    bool at265 = false, at275 = false, at270 = false;
    for (int i = 0; i < 36; i++) {
        at265 |= fabsf(lr_led_angle(i) - 265) < 0.01f;
        at275 |= fabsf(lr_led_angle(i) - 275) < 0.01f;
        at270 |= fabsf(lr_led_angle(i) - 270) < 1;
    }
    CHECK(at265 && at275 && !at270);
    for (int ring = 0; ring < 3; ring++) {
        for (int i = lr_rings[ring].first; i < lr_rings[ring].first + lr_rings[ring].count; i++) {
            CHECK(lr_ring_nearest(ring, lr_led_angle(i)) == i);
            CHECK(lr_ring_nearest(ring, lr_led_angle(i) - 360) == i);
        }
    }
    float x, y;
    lr_led_xy(36 + 6, &x, &y); /* 90 deg on the middle ring: 12 o'clock */
    NEAR(x, 0, 0.01f);
    NEAR(y, 24, 0.01f);
    NEAR(lr_angle_diff(5, 355), 10, 0.001f);
}

static void fill(lr_rgb *f, uint8_t v)
{
    for (int i = 0; i < LR_LED_COUNT; i++) {
        f[i] = (lr_rgb){v, v, v};
    }
}

static void test_limiter(void)
{
    lr_rgb f[LR_LED_COUNT];
    fill(f, 255);
    CHECK(lr_frame_current_ma(f) == 76 * 36);
    lr_frame_limit(f, 250);
    CHECK(lr_frame_current_ma(f) <= 250 && lr_frame_current_ma(f) > 200);
    fill(f, 255);
    lr_frame_limit(f, 5000); /* the hard ceiling wins */
    CHECK(lr_frame_current_ma(f) <= LR_BUDGET_MAX_MA);
    fill(f, 1);
    lr_frame_limit(f, 500);
    CHECK(f[0].r == 1);
    lr_frame_limit(f, 0);
    CHECK(lr_frame_current_ma(f) == 0);
    srand(1);
    for (int n = 0; n < 200; n++) {
        for (int i = 0; i < LR_LED_COUNT; i++) {
            f[i] = (lr_rgb){rand() & 255, rand() & 255, rand() & 255};
        }
        uint32_t budget = rand() % 600;
        lr_frame_limit(f, budget);
        CHECK(lr_frame_current_ma(f) <= (budget > 500 ? 500 : budget));
    }
}

static lr_power_limit run_power(lr_power_state *s, int mv, float temp, bool usb, int ms)
{
    lr_power_limit r = {0};
    for (int t = 0; t < ms; t += 100) {
        lr_power_input in = {true, mv, true, temp, usb, 100};
        r = lr_power_update(s, &in);
        if (r.shutdown) {
            break;
        }
    }
    return r;
}

static void test_derating(void)
{
    lr_power_state s = {0};
    CHECK(run_power(&s, 3900, 25, false, 100).cap_ma == 500);
    CHECK(run_power(&s, 3499, 25, false, 100).cap_ma == 100);
    CHECK(run_power(&s, 3550, 25, false, 60000).cap_ma == 100); /* hysteresis */
    CHECK(run_power(&s, 3700, 25, false, 6000).cap_ma == 500);
    CHECK(!run_power(&s, 3390, 25, false, 1000).shutdown); /* brief sag */
    CHECK(run_power(&s, 3390, 25, false, 3000).shutdown);

    lr_power_state usb = {0};
    lr_power_limit r = run_power(&usb, 3200, 25, true, 10000);
    CHECK(!r.shutdown && r.cap_ma == 100);

    lr_power_state flat = {0};
    r = run_power(&flat, 3300, 25, false, 100); /* first sample after boot */
    CHECK(r.shutdown && r.cap_ma == 0);

    lr_power_state hot = {0};
    CHECK(run_power(&hot, 3900, 50, false, 100).cap_ma == 500);
    CHECK(run_power(&hot, 3900, 51, false, 100).cap_ma == 100);
    CHECK(run_power(&hot, 3900, 47, false, 100).cap_ma == 100);
    CHECK(run_power(&hot, 3900, 61, false, 100).cap_ma == 0);
    CHECK(run_power(&hot, 3900, 40, false, 100).cap_ma == 500);

    lr_power_state bad = {0};
    lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .temp_valid = false, .dt_ms = 100};
    CHECK(lr_power_update(&bad, &in).cap_ma == 100);
}

static void test_usb(void)
{
    CHECK(lr_cc_classify(400, 0) == LR_CC_DEFAULT);
    CHECK(lr_cc_classify(0, 900) == LR_CC_1A5);
    CHECK(lr_cc_classify(1700, 0) == LR_CC_3A0);
    CHECK(lr_cc_classify(1700, 1700) == LR_CC_DEFAULT);
    CHECK(lr_cc_classify(3000, 0) == LR_CC_DEFAULT);

    lr_usb_state s = {0};
    lr_charger_pins p = lr_usb_update(&s, true, 900, 0, 100);
    CHECK(p.en1 && !p.en2); /* not yet stable */
    p = lr_usb_update(&s, true, 900, 0, 100);
    CHECK(!p.en1 && p.en2);
    p = lr_usb_update(&s, true, 400, 0, 10); /* source withdraws: revert at once */
    CHECK(p.en1 && !p.en2);
    for (int i = 0; i < 10; i++) {
        p = lr_usb_update(&s, false, 900, 0, 100);
    }
    CHECK(p.en1 && !p.en2);
}

static void test_sense(void)
{
    float t;
    CHECK(lr_ntc_from_adc_mv(1650, &t));
    NEAR(t, 25, 0.1f);
    CHECK(lr_ntc_from_adc_mv(970, &t) && t > 45 && t < 55);
    CHECK(!lr_ntc_from_adc_mv(0, &t) && !lr_ntc_from_adc_mv(3300, &t));
    CHECK(lr_vbat_from_adc_mv(1850) == 3700);
}

static lr_button_event press(lr_button *b, bool down, int ms)
{
    lr_button_event seen = LR_BTN_NONE;
    for (int t = 0; t < ms; t += 10) {
        lr_button_event e = lr_button_update(b, down, 10);
        if (e != LR_BTN_NONE) {
            CHECK(seen == LR_BTN_NONE);
            seen = e;
        }
    }
    return seen;
}

static void test_button(void)
{
    lr_button b = {0};
    CHECK(press(&b, true, 100) == LR_BTN_NONE);
    CHECK(press(&b, false, 500) == LR_BTN_CLICK);
    press(&b, true, 100);
    press(&b, false, 100);
    press(&b, true, 100);
    CHECK(press(&b, false, 500) == LR_BTN_DOUBLE);
    press(&b, true, 2000);
    CHECK(press(&b, false, 500) == LR_BTN_LONG);
    CHECK(press(&b, true, 6000) == LR_BTN_VERY_LONG);
    CHECK(press(&b, false, 500) == LR_BTN_NONE);
    for (int i = 0; i < 20; i++) { /* contact bounce */
        CHECK(lr_button_update(&b, i & 1, 5) == LR_BTN_NONE);
    }
    CHECK(press(&b, false, 500) == LR_BTN_NONE);
    lr_button_ignore_current(&b);
    CHECK(press(&b, true, 100) == LR_BTN_NONE);
    CHECK(press(&b, false, 500) == LR_BTN_NONE);
}

static void test_motion(void)
{
    /* docs 7.3: flat with the light face up, both Z chip axes read negative */
    CHECK(lr_imu_to_device(lr_v3(0, 0, -1)).z == 1);
    lr_vec3 v = lr_imu_to_device(lr_v3(1, 2, 3));
    CHECK(v.x == -1 && v.y == 2 && v.z == -3);
    v = lr_mag_to_device(lr_v3(1, 2, 3));
    CHECK(v.x == 2 && v.y == 1 && v.z == -3);

    lr_gyro_cal g = {0};
    lr_vec3 out = {0};
    for (int i = 0; i < 200; i++) {
        out = lr_gyro_apply(&g, lr_v3(2, -1, 0.5f), 10);
    }
    NEAR(out.x, 0, 0.01f);
    NEAR(g.bias.y, -1, 0.01f);
    for (int i = 0; i < 200; i++) {
        lr_gyro_apply(&g, lr_v3(200, 0, 0), 10); /* smooth spin is not a bias */
    }
    NEAR(g.bias.x, 2, 0.01f);

    lr_accel_faces faces = {0};
    lr_accel_cal cal;
    const lr_vec3 offset = {0.03f, -0.02f, 0.05f}, gain = {1.02f, 0.98f, 1.01f};
    bool done = false;
    for (int face = 0; face < 6; face++) {
        float s = face % 2 ? -1.0f : 1.0f;
        lr_vec3 t = lr_v3(face / 2 == 0 ? s : 0, face / 2 == 1 ? s : 0, face / 2 == 2 ? s : 0);
        lr_vec3 raw = lr_v3(t.x * gain.x + offset.x, t.y * gain.y + offset.y, t.z * gain.z + offset.z);
        for (int i = 0; i < 100 && !done; i++) {
            done = lr_accel_faces_update(&faces, raw, 10, &cal);
        }
    }
    CHECK(done);
    v = lr_accel_apply(&cal, lr_v3(gain.x + offset.x, offset.y, offset.z));
    NEAR(v.x, 1, 0.001f);
    NEAR(v.y, 0, 0.001f);

    float strength;
    /* right side (+X) raised: the accelerometer tilts towards +X, downhill is 180 deg */
    NEAR(lr_downhill_angle(lr_v3(0.5f, 0, 0.866f), &strength), 180, 0.1f);
    NEAR(strength, 0.5f, 0.01f);

    lr_shake shake = {0};
    bool shaken = false;
    for (int i = 0; i < 3; i++) {
        shaken |= lr_shake_update(&shake, lr_v3(2.5f, 0, 0), 100);
        lr_shake_update(&shake, lr_v3(0, 0, 1), 100);
    }
    CHECK(shaken);
}

/* A distorted Earth field seen from direction (az, el). */
static lr_vec3 distorted(float az, float el)
{
    lr_vec3 t = {50 * cosf(el) * cosf(az), 50 * cosf(el) * sinf(az), 50 * sinf(el)};
    return lr_v3(1.15f * t.x + 0.05f * t.y + 120, 0.05f * t.x + 0.9f * t.y - 80, 1.0f * t.z + 30);
}

static void test_magcal(void)
{
    static lr_mag_fit fit;
    lr_mag_fit_reset(&fit);
    lr_mag_cal cal;
    lr_mag_cal_identity(&cal);
    for (int i = 0; i < 20; i++) {
        lr_mag_fit_add(&fit, distorted(i * 0.3f, 0));
    }
    CHECK(!lr_mag_fit_solve(&fit, &cal) && !cal.valid); /* one plane is not enough */

    lr_mag_fit_reset(&fit);
    for (int i = 0; i < 300; i++) {
        lr_mag_fit_add(&fit, distorted(i * 2.4f, asinf(2 * (i + 0.5f) / 300 - 1)));
    }
    CHECK(lr_mag_fit_solve(&fit, &cal));
    NEAR(cal.offset.x, 120, 0.5f);
    NEAR(cal.offset.y, -80, 0.5f);
    float none[3] = {0};
    for (int i = 0; i < 20; i++) {
        lr_vec3 q = lr_mag_apply(&cal, distorted(i, i * 0.1f - 1), none);
        NEAR(sqrtf(lr_v3_dot(q, q)), cal.ref_field, 0.5f);
    }

    cal.led_per_ma[1] = lr_v3(0.02f, 0, 0);
    float ma[3] = {0, 100, 0};
    lr_vec3 with = lr_mag_apply(&cal, distorted(0, 0), ma), without = lr_mag_apply(&cal, distorted(0, 0), none);
    CHECK(without.x - with.x > 1.5f);
}

static void test_compass(void)
{
    lr_mag_cal cal;
    lr_mag_cal_identity(&cal);
    cal.valid = true;
    cal.ref_field = 50;
    lr_compass c = {0};
    lr_vec3 up = {0, 0, 1};
    lr_compass_update(&c, &cal, up, lr_v3(0, 0, 0), lr_v3(0, 30, -40), 20);
    NEAR(c.north_deg, 90, 0.1f); /* north at 12 o'clock */

    /* tilted 30 deg about X: the vertical field component must not bias the heading */
    float a = 30 * LR_PI / 180;
    lr_compass tilted = {0};
    lr_compass_update(&tilted, &cal, lr_v3(0, sinf(a), cosf(a)), lr_v3(0, 0, 0),
                      lr_v3(30, -40 * sinf(a), -40 * cosf(a)), 20);
    NEAR(tilted.north_deg, 0, 0.1f);

    /* disturbed: hold using the gyro; turning CCW moves north clockwise */
    for (int i = 0; i < 100; i++) {
        lr_compass_update(&c, &cal, up, lr_v3(0, 0, 45), lr_v3(200, 0, 0), 10);
    }
    CHECK(c.disturbed);
    NEAR(c.north_deg, 45, 0.5f);
}

static void test_audio(void)
{
    int32_t buf[256];
    for (int i = 0; i < 256; i++) {
        buf[i] = 100000000 + ((i & 1) ? 1000000 : -1000000); /* DC offset must not count */
    }
    NEAR(lr_audio_rms(buf, 256) * 2147483648.0f, 1000000, 10);
    lr_audio_meter m = {0};
    for (int i = 0; i < 100; i++) {
        lr_audio_level(&m, 0.001f, 10);
    }
    CHECK(m.level < 0.05f);
    for (int i = 0; i < 20; i++) {
        lr_audio_level(&m, 0.05f, 10);
    }
    CHECK(m.level > 0.9f);
}

/* ---- application ---- */

static lr_app app;
static lr_app_output out;

static lr_app_input rest(void)
{
    return (lr_app_input){
        .dt_ms = 10,
        .accel = {0, 0, 1},
        .power = {.cap_ma = LR_BUDGET_MAX_MA},
    };
}

/* Returns the first sleep request seen, stopping there. */
static lr_sleep run(lr_app_input in, int ms)
{
    for (int t = 0; t < ms; t += (int)in.dt_ms) {
        lr_app_step(&app, &in, &out);
        if (out.sleep != LR_SLEEP_NONE) {
            break;
        }
    }
    return out.sleep;
}

static lr_sleep tap(void)
{
    lr_app_input in = rest();
    in.key_down = true;
    run(in, 100);
    in.key_down = false;
    return run(in, 500);
}

static void test_app(void)
{
    lr_app_input in = rest();
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    CHECK(run(in, 1000) == LR_SLEEP_NONE);
    CHECK(lr_frame_current_ma(out.frame) > 0 && lr_frame_current_ma(out.frame) <= LR_BUDGET_DEFAULT_MA);

    tap();
    CHECK(app.settings.play == LR_PLAY_SOUND && out.mic_on);

    in.power.cap_ma = 100; /* derating reaches the output */
    in.audio_level = 1;
    run(in, 100);
    CHECK(lr_frame_current_ma(out.frame) <= 100 && lr_frame_current_ma(out.frame) > 50);

    /* face down mutes */
    in = rest();
    in.audio_level = 1;
    in.accel.z = -1;
    run(in, 1500);
    CHECK(lr_frame_current_ma(out.frame) == 0 && !out.mic_on);

    /* long press: off */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.key_down = true;
    CHECK(run(in, 2000) == LR_SLEEP_NONE);
    in.key_down = false;
    CHECK(run(in, 200) == LR_SLEEP_OFF);
    CHECK(lr_frame_current_ma(out.frame) == 0);

    /* idle: standby */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.dt_ms = 100;
    CHECK(run(in, LR_IDLE_TIMEOUT_MS - 1000) == LR_SLEEP_NONE);
    CHECK(run(in, 2000) == LR_SLEEP_STANDBY);

    /* a short press must not power on from off; a long one does */
    lr_app_init(&app, NULL, LR_WAKE_KEY_FROM_OFF);
    in = rest();
    in.key_down = true;
    CHECK(run(in, 500) == LR_SLEEP_NONE);
    CHECK(lr_frame_current_ma(out.frame) == 0);
    in.key_down = false;
    CHECK(run(in, 100) == LR_SLEEP_OFF);

    lr_app_init(&app, NULL, LR_WAKE_KEY_FROM_OFF);
    in.key_down = true;
    run(in, 2000);
    CHECK(app.mode == LR_MODE_ACTIVE);
    in.key_down = false;
    CHECK(run(in, 500) == LR_SLEEP_NONE && app.settings.play == LR_PLAY_AMBIENT);

    /* motion wake: dim, back to sleep unless confirmed */
    lr_app_init(&app, NULL, LR_WAKE_MOTION);
    in = rest();
    run(in, 1000);
    CHECK(lr_frame_current_ma(out.frame) <= LR_BUDGET_LOW_MA);
    CHECK(run(in, LR_CONFIRM_TIMEOUT_MS) == LR_SLEEP_STANDBY);
    lr_app_init(&app, NULL, LR_WAKE_MOTION);
    CHECK(tap() == LR_SLEEP_NONE && app.mode == LR_MODE_ACTIVE && app.settings.play == LR_PLAY_AMBIENT);

    /* critical battery */
    in = rest();
    in.power = (lr_power_limit){.cap_ma = 0, .shutdown = true};
    CHECK(run(in, 10) == LR_SLEEP_OFF && out.save);

    /* corrupt settings fall back to defaults */
    lr_settings bad;
    lr_settings_default(&bad);
    bad.play = 200;
    lr_app_init(&app, &bad, LR_WAKE_COLD);
    CHECK(app.settings.play == 0);
}

/* Full magnetometer calibration driven through the app, including LED compensation. */
static void test_app_mag_cal(void)
{
    lr_settings s;
    lr_settings_default(&s);
    s.play = LR_PLAY_COMPASS;
    lr_app_init(&app, &s, LR_WAKE_COLD);
    lr_app_input in = rest();
    in.key_down = true;
    run(in, 5200);
    CHECK(app.mode == LR_MODE_MAG_ROTATE && out.mag_on);

    in = rest();
    in.mag_fresh = true;
    for (int i = 0; i < 20000 && app.mode == LR_MODE_MAG_ROTATE; i++) {
        int n = i / 5;
        in.mag = distorted(n * 2.4f, asinf(2 * ((n % 300) + 0.5f) / 300 - 1));
        lr_app_step(&app, &in, &out);
        CHECK(lr_frame_current_ma(out.frame) <= 30);
    }
    CHECK(app.mode == LR_MODE_MAG_LEDS);

    const float per_ma = 0.03f;
    for (int i = 0; i < 2000 && app.mode == LR_MODE_MAG_LEDS; i++) {
        float ma = app.ring_ma[0] + app.ring_ma[1] + app.ring_ma[2];
        in.mag = distorted(0, -0.9f);
        in.mag.x += per_ma * ma;
        lr_app_step(&app, &in, &out);
        CHECK(lr_frame_current_ma(out.frame) <= 100);
    }
    CHECK(app.mode == LR_MODE_ACTIVE && app.settings.mag.valid);
    for (int ring = 0; ring < 3; ring++) {
        NEAR(app.settings.mag.led_per_ma[ring].x, per_ma, 0.001f);
    }

    /* compass mode is capped and disabled on USB */
    in.mag_fresh = true;
    run(in, 500);
    CHECK(lr_frame_current_ma(out.frame) <= 100);
    in.external_power = true;
    run(in, 100);
    CHECK(!out.mag_on);
}

static void test_voice_codec(void)
{
    CHECK(lr_mulaw(0) == 0xff && lr_mulaw(8) == 0xfe);
    CHECK(lr_mulaw(-32124) == 0 && lr_mulaw(32124) == 128);
    CHECK(lr_mulaw(INT32_MIN) == 0 && lr_mulaw(INT32_MAX) == 128);
    lr_voice_filter filter = {0};
    const int32_t zero[4] = {0};
    CHECK(lr_voice_sample(&filter, zero) == 0xff);
    const int32_t limits[4] = {INT32_MIN, INT32_MAX, INT32_MIN, INT32_MAX};
    for (int i = 0; i < 500; i++) lr_voice_sample(&filter, limits);
    CHECK((lr_voice_sample(&filter, limits) & 0x7f) >= 125);

    int16_t prev = 0, stereo[12];
    const int16_t pcm[] = {8000, INT16_MIN, INT16_MAX};
    lr_speaker_frames(&prev, pcm, 1, stereo);
    lr_speaker_frames(&prev, pcm + 1, 2, stereo + 4);
    CHECK(LR_SPEAKER_RATE == 48000 && stereo[0] == 1000 && stereo[2] == 2000);
    CHECK(stereo[4] == -3096 && stereo[6] == -8192 && stereo[8] == 0 && stereo[10] == 8191);
    for (int i = 0; i < 12; i += 2) CHECK(stereo[i] == stereo[i + 1]);
}

static void test_speaker(void)
{
    lr_app_input in = rest();
    in.speaker_enabled = in.voice_enabled = true;
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 330);
    CHECK(out.audio == LR_AUDIO_MODE && !out.mic_on && app.settings.play == LR_PLAY_SOUND);
    CHECK(lr_frame_current_ma(out.frame) <= 100);
    in.audio_state = LR_AUDIO_EFFECT;
    run(in, 100);
    CHECK(!out.mic_on && out.audio == LR_AUDIO_NONE);
    in.audio_state = LR_AUDIO_IDLE;
    run(in, 10);
    CHECK(out.mic_on);

    for (int i = 0; i < 2; ++i) {
        in.key_down = true;
        run(in, 80);
        in.key_down = false;
        run(in, i == 0 ? 100 : 30);
    }
    CHECK(out.audio == LR_AUDIO_LEVEL && app.settings.level == 2);

    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 100);
    in.key_down = true;
    run(in, LR_TALK_HOLD_MS + 10);
    CHECK(out.audio == LR_AUDIO_NONE);
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_RECORD && !out.mic_on && !out.save);
    CHECK(lr_frame_current_ma(out.frame) > 0 && lr_frame_current_ma(out.frame) <= 30);
    in.audio_state = LR_AUDIO_RECORDING;
    CHECK(run(in, 6000) == LR_SLEEP_NONE && out.audio == LR_AUDIO_NONE);
    lr_app held = app;
    in.key_down = false;
    run(in, 30);
    CHECK(out.audio == LR_AUDIO_SEND && app.settings.level == 2);
    in.audio_state = LR_AUDIO_WAITING;
    run(in, 200);
    CHECK(!out.mic_on && !out.mag_on && out.audio == LR_AUDIO_NONE);
    in.audio_state = LR_AUDIO_SPEAKING;
    in.key_down = true;
    run(in, 30);
    CHECK(out.audio == LR_AUDIO_CANCEL);
    in.key_down = false;
    in.audio_state = LR_AUDIO_IDLE;
    run(in, 500);
    CHECK(out.mic_on && app.settings.play == LR_PLAY_SOUND);

    app = held;
    in.audio_state = LR_AUDIO_RECORDING;
    in.accel.z = -1;
    run(in, 30); /* even on the release tick, do not upload */
    CHECK(out.audio == LR_AUDIO_CANCEL);
    app = held;
    in.accel.z = 1;
    in.key_down = true;
    in.power.cap_ma = LR_BUDGET_LOW_MA;
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_CANCEL);
    in.power.cap_ma = LR_BUDGET_MAX_MA;
    app = held;
    run(in, LR_TALK_MAX_MS - 6000);
    CHECK(out.audio == LR_AUDIO_CANCEL);
    in.power.shutdown = true;
    CHECK(run(in, 10) == LR_SLEEP_OFF && out.audio == LR_AUDIO_CANCEL);

    /* An ordinary long press still powers off, even with voice configured. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.voice_enabled = in.speaker_enabled = true;
    in.key_down = true;
    run(in, 1700);
    in.key_down = false;
    CHECK(run(in, 30) == LR_SLEEP_OFF && out.audio == LR_AUDIO_NONE);
}

int main(void)
{
    test_ring();
    test_limiter();
    test_derating();
    test_usb();
    test_sense();
    test_button();
    test_motion();
    test_magcal();
    test_compass();
    test_audio();
    test_app();
    test_voice_codec();
    test_speaker();
    test_app_mag_cal();
    printf(failures ? "%d check(s) failed\n" : "all checks passed\n", failures);
    return failures != 0;
}
