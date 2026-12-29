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
    const float radii[] = {34, 24, 15};
    for (int ring = 0; ring < 3; ring++) {
        for (int i = lr_rings[ring].first; i < lr_rings[ring].first + lr_rings[ring].count; i++) {
            float x, y;
            lr_led_xy(i, &x, &y);
            NEAR(hypotf(x, y), radii[ring], 0.001f);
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
        lr_power_input in = {.vbat_valid = true, .vbat_mv = mv, .rt1_valid = true, .rt2_valid = true,
                             .rt1_c = temp, .rt2_c = 25, .external_power = usb, .dt_ms = 100};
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
    CHECK(s.battery_seen);
    CHECK(run_power(&s, 3649, 25, false, 100).cap_ma == 100);
    CHECK(run_power(&s, 3700, 25, false, 60000).cap_ma == 100); /* hysteresis */
    CHECK(run_power(&s, 3800, 25, false, 4900).cap_ma == 100);
    CHECK(run_power(&s, 3800, 25, false, 100).cap_ma == 500);
    CHECK(!run_power(&s, 3549, 25, false, 1000).shutdown); /* brief sag */
    CHECK(!s.battery_seen);
    CHECK(run_power(&s, 3549, 25, false, 1000).shutdown);

    lr_power_state usb = {0};
    lr_power_limit r = run_power(&usb, 3200, 25, true, 10000);
    CHECK(!r.shutdown && r.cap_ma == 0 && !usb.battery_seen);

    lr_power_state flat = {0};
    r = run_power(&flat, 3300, 25, false, 100); /* first sample after boot */
    CHECK(r.shutdown && r.cap_ma == 0);

    lr_power_state hot = {0};
    CHECK(run_power(&hot, 3900, 39.5f, false, 100).cap_ma == 250);
    CHECK(run_power(&hot, 3900, 40, false, 100).cap_ma == 100);
    CHECK(run_power(&hot, 3900, 40.5f, false, 100).cap_ma == 30);
    CHECK(run_power(&hot, 3900, 41, false, 100).cap_ma == 0);
    CHECK(!run_power(&hot, 3900, 44.9f, false, 100).shutdown);
    CHECK(run_power(&hot, 3900, 45, false, 100).shutdown);
    r = run_power(&hot, 3900, 39, true, 100);
    CHECK(r.shutdown && !r.cap_ma); /* irrevocable until deep sleep */

    lr_power_state bad = {0};
    lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .rt1_valid = false, .rt2_valid = true, .rt2_c = 25, .dt_ms = 100};
    CHECK(lr_power_update(&bad, &in).cap_ma == 0);
    in.vbat_valid = false;
    in.rt1_valid = true;
    in.rt1_c = 25;
    for (int i = 0; i < 19; i++) {
        r = lr_power_update(&bad, &in);
        CHECK(!r.shutdown && r.cap_ma == 0);
    }
    CHECK(lr_power_update(&bad, &in).shutdown);
    in.external_power = true;
    CHECK(!lr_power_update(&bad, &in).shutdown);
}

static void test_source_limit(void)
{
    lr_power_state s = {0};
    lr_power_limit p = run_power(&s, 4100, 25, true, 1000);
    CHECK(!s.battery_seen); /* The BAT terminal can read high on USB with no cell. */
    CHECK(lr_source_limit(p, true, false, s.battery_seen).cap_ma == 0);
    CHECK(lr_source_limit(p, true, true, s.battery_seen).cap_ma == 100);
    p = run_power(&s, 3900, 25, false, 1000);
    CHECK(lr_source_limit(p, false, false, s.battery_seen).cap_ma == 500);
    p = run_power(&s, 3900, 25, true, 1000);
    CHECK(lr_source_limit(p, true, false, s.battery_seen).cap_ma == 30);
    CHECK(lr_source_limit(p, true, true, s.battery_seen).cap_ma == 100);
    p = run_power(&s, 3900, 61, true, 1000);
    CHECK(lr_source_limit(p, true, true, s.battery_seen).cap_ma == 0);
    CHECK(lr_source_limit(p, true, false, s.battery_seen).cap_ma == 0);
}

static void test_pgood_dropout(void)
{
    lr_power_state s = {0};
    lr_power_input in = {.vbat_valid = true, .vbat_mv = 4080, .rt1_valid = true, .rt2_valid = true,
                         .rt1_c = 25, .rt2_c = 25, .external_power = true, .dt_ms = 10};
    for (int i = 0; i < 3; i++) {
        in.external_power = i != 1; /* USB-only, 10 ms PGOOD glitch, residual charge on C19 */
        lr_power_limit p = lr_power_update(&s, &in);
        p = lr_source_limit(p, in.external_power, false, s.battery_seen);
        CHECK(!s.battery_seen && !p.shutdown && p.cap_ma == 0);
    }
    /* A real unplug needs a fresh 500 ms with good battery readings. */
    CHECK(run_power(&s, 3900, 25, false, 500).cap_ma == 0 && !s.battery_seen);
    CHECK(run_power(&s, 3900, 25, false, 100).cap_ma == 500 && s.battery_seen);
    lr_power_limit p = run_power(&s, 3900, 25, true, 100);
    CHECK(lr_source_limit(p, true, false, s.battery_seen).cap_ma == LR_USB100_LED_MA);
    CHECK(run_power(&s, 3900, 25, false, 100).cap_ma == 0); /* even with prior evidence */
}

static void test_voltage_rebound(void)
{
    lr_power_state s = {0};
    run_power(&s, 3700, 25, false, 100);
    for (int i = 0; i < 20; i++) {
        lr_power_limit p = run_power(&s, i % 2 ? 3570 : 3540, 25, false, 100);
        CHECK(p.cap_ma == 0 && !s.battery_seen);
        CHECK(p.shutdown == (i == 19));
    }
    /* A short dip may recover, but an interrupted recovery starts over. */
    s = (lr_power_state){0};
    run_power(&s, 3900, 25, false, 100);
    CHECK(run_power(&s, 3540, 25, false, 100).cap_ma == 0);
    CHECK(run_power(&s, 3650, 25, false, 500).cap_ma == 0);
    CHECK(run_power(&s, 3649, 25, false, 100).cap_ma == 0);
    CHECK(run_power(&s, 3650, 25, false, 500).cap_ma == 0);
    lr_power_limit p = run_power(&s, 3650, 25, false, 100);
    CHECK(!p.shutdown && p.cap_ma == LR_BUDGET_LOW_MA && s.battery_seen);
    CHECK(run_power(&s, 3760, 25, false, 5000).cap_ma == LR_BUDGET_MAX_MA);
}

static void test_usb(void)
{
    CHECK(lr_cc_classify(400, 0) == LR_CC_DEFAULT);
    CHECK(lr_cc_classify(662, 0) == LR_CC_DEFAULT);
    CHECK(lr_cc_classify(759, 0) == LR_CC_DEFAULT);
    CHECK(lr_cc_classify(760, 0) == LR_CC_1A5);
    CHECK(lr_cc_classify(0, 900) == LR_CC_1A5);
    CHECK(lr_cc_classify(1700, 0) == LR_CC_3A0);
    CHECK(lr_cc_classify(1700, 1700) == LR_CC_INVALID);
    CHECK(lr_cc_classify(2101, 0) == LR_CC_INVALID);
    CHECK(lr_cc_classify(-1, 900) == LR_CC_INVALID);
    CHECK(lr_cc_classify(900, -1) == LR_CC_INVALID);

    lr_usb_state s = {0};
    const int faults[][2] = {{900, -1}, {-1, 900}, {662, 0}, {612, 0}, {-1, -1},
                             {900, 900}, {900, 151}, {709, 0}, {2101, 0}, {0, 0}};
    for (size_t i = 0; i < sizeof(faults) / sizeof(faults[0]); i++) {
        for (int j = 0; j < 20; j++) {
            lr_charger_pins p = lr_usb_update(&s, true, 900, 0, 10);
            CHECK(!p.en1 && !p.en2);
        }
        CHECK(lr_usb_update(&s, true, 900, 0, 10).en2);
        CHECK(lr_usb_update(&s, true, 710, 0, 10).en2); /* release hysteresis */
        for (int j = 0; j < 30; j++) {
            lr_charger_pins p = lr_usb_update(&s, true, faults[i][0], faults[i][1], 10);
            CHECK(!p.en1 && !p.en2 && s.stable_ms == 0);
        }
    }
    CHECK(!lr_usb_update(&s, true, 1700, 0, 100).en2);
    CHECK(!lr_usb_update(&s, true, 1700, 0, 100).en2);
    CHECK(!lr_usb_update(&s, true, 0, 1700, 100).en2); /* flipped */
    CHECK(!lr_usb_update(&s, true, 0, 1700, 100).en2);
    CHECK(lr_usb_update(&s, true, 0, 1700, 100).en2);
    CHECK(!lr_usb_update(&s, true, 0, 900, 10).en2); /* new advertisement */
    CHECK(!lr_usb_update(&s, true, 0, 900, 100).en2);
    CHECK(!lr_usb_update(&s, true, 0, 900, 101).en2); /* missed polling */
    CHECK(!lr_usb_update(&s, true, 0, 900, 100).en2);
    CHECK(lr_usb_update(&s, true, 0, 900, 100).en2);
    CHECK(!lr_usb_update(&s, false, 0, 900, 10).en2);
}

static void test_sense(void)
{
    float t;
    CHECK(lr_ntc_from_adc_mv(641, &t));
    NEAR(t, 25, 0.1f);
    CHECK(lr_ntc_from_adc_mv(325, &t));
    NEAR(t, 50, 0.1f);
    CHECK(lr_ntc_from_adc_mv(239, &t));
    NEAR(t, 60, 0.1f);
    CHECK(lr_ntc_from_adc_mv(989, &t));
    NEAR(t, 0, 0.1f);
    CHECK(!lr_ntc_from_adc_mv(0, &t) && !lr_ntc_from_adc_mv(1241, &t));
    CHECK(!lr_ntc_from_adc_mv(1099, &t)); /* open with low supply, ADC offset and leakage */
    CHECK(lr_ntc_from_adc_mv(1050, &t) && !lr_ntc_from_adc_mv(1051, &t));
    CHECK(lr_ntc_from_adc_mv(80, &t) && !lr_ntc_from_adc_mv(79, &t));
    CHECK(!lr_ntc_from_adc_mv(-1, &t) && !lr_ntc_from_adc_mv(1600, &t));
    CHECK(lr_vbat_from_adc_mv(1000) == 3490 && lr_vbat_from_adc_mv(1203) == 4198);
    CHECK(lr_vbat_from_adc_mv(-1) == -1 && lr_vbat_from_adc_mv(1601) == -1);
    CHECK(lr_cc_from_adc_mv(-1) == -1 && lr_cc_from_adc_mv(1601) == -1);
    CHECK(lr_cc_from_adc_mv(450) == 900 && lr_cc_from_adc_mv(0) == 0);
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
        .power = {.cap_ma = LR_BUDGET_MAX_MA, .boost_ready = true},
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

static void test_usb_standby(void)
{
    lr_app_input in = rest();
    in.external_power = true;
    in.speaker_enabled = in.voice_enabled = true;
    in.power = lr_source_limit(in.power, true, false, false);
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in.dt_ms = 100;
    CHECK(run(in, LR_IDLE_TIMEOUT_MS + 2000) == LR_SLEEP_NONE);
    CHECK(lr_frame_current_ma(out.frame) == 0 && !out.mic_on && !out.mag_on);
    in.dt_ms = 10;
    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 100);
    in.power.cap_ma = LR_USB_LED_MA;
    run(in, 500);
    CHECK(app.settings.play == LR_PLAY_AMBIENT); /* no deferred blind click */
    CHECK(lr_frame_current_ma(out.frame) > 0 && lr_frame_current_ma(out.frame) <= LR_USB_LED_MA);

    in.power.cap_ma = LR_USB100_LED_MA;
    in.audio_state = LR_AUDIO_WAITING;
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_CANCEL && lr_frame_current_ma(out.frame) <= LR_USB100_LED_MA);
    in.power.cap_ma = 0;
    in.audio_state = LR_AUDIO_RECORDING;
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_CANCEL && lr_frame_current_ma(out.frame) == 0);
    in.audio_state = LR_AUDIO_IDLE;
    in.key_down = true;
    run(in, 1700);
    in.key_down = false;
    CHECK(run(in, 50) == LR_SLEEP_OFF);

    /* A previously lit battery board cannot enter download standby by
     * plugging in a cable or losing the CC/temperature reading. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.dt_ms = 100;
    CHECK(run(in, 1000) == LR_SLEEP_NONE);
    in.external_power = true;
    in.power = (lr_power_limit){0};
    CHECK(run(in, LR_IDLE_TIMEOUT_MS - 1200) == LR_SLEEP_NONE);
    in.elapsed_ms = 200; /* a slow loop still counts towards the deadline */
    CHECK(run(in, 100) == LR_SLEEP_OFF);

    /* A cold-start thermal lock is not an ordinary download boot, even if
     * it clears while a low-current port remains connected. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in.elapsed_ms = 0;
    in.power.rilim_blocked = true;
    CHECK(run(in, 100) == LR_SLEEP_NONE);
    in.power.rilim_blocked = false;
    CHECK(run(in, LR_IDLE_TIMEOUT_MS - 200) == LR_SLEEP_NONE);
    CHECK(run(in, 100) == LR_SLEEP_OFF);
    lr_app_init(&app, NULL, LR_WAKE_KEY_FROM_STANDBY);
    CHECK(run(in, LR_IDLE_TIMEOUT_MS) == LR_SLEEP_OFF);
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

static void test_emergency_load_shed(void)
{
    lr_app_input in = rest();
    in.speaker_enabled = in.voice_enabled = true;
    in.external_power = true;
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    run(in, 100);
    CHECK(lr_frame_current_ma(out.frame) > 0);
    /* USB-only: falling from RILIM to USB100 cannot replay a frame or keep a call. */
    in.power = lr_source_limit(in.power, true, false, false);
    CHECK(lr_power_shed_load(in.power, LR_USB_LED_MA, true));
    in.audio_state = LR_AUDIO_SPEAKING;
    for (int i = 0; i < 100; ++i) {
        run(in, 10);
        CHECK(!lr_power_allows_audio(in.power) && out.audio == LR_AUDIO_CANCEL);
        CHECK(lr_frame_current_ma(out.frame) == 0);
    }
    /* With a known battery the next tick may show a newly limited frame. */
    in.audio_state = LR_AUDIO_IDLE;
    in.power = lr_source_limit(rest().power, true, false, true);
    CHECK(lr_power_shed_load(in.power, LR_BUDGET_MAX_MA, false));
    CHECK(!lr_power_shed_load(in.power, LR_USB100_LED_MA, false));
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_NONE && lr_frame_current_ma(out.frame) > 0);
    CHECK(lr_frame_current_ma(out.frame) <= LR_USB100_LED_MA);

    in.external_power = false;
    in.power = (lr_power_limit){.cap_ma = LR_BUDGET_LOW_MA};
    CHECK(lr_power_shed_load(in.power, LR_BUDGET_MAX_MA, false));
    CHECK(!lr_power_shed_load(in.power, LR_BUDGET_LOW_MA, false));
    run(in, 10);
    CHECK(lr_frame_current_ma(out.frame) > 0 && lr_frame_current_ma(out.frame) <= LR_BUDGET_LOW_MA);
    CHECK(!lr_power_allows_audio(in.power));
    CHECK(!lr_power_shed_load(rest().power, LR_BUDGET_LOW_MA, false));
    CHECK(lr_power_shed_load((lr_power_limit){.shutdown = true}, 0, false));
}

static void test_amp_inhibit(void)
{
    lr_app_input in = rest();
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    /* The stock build still runs the light modes without triggering U15. */
    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 330);
    CHECK(out.audio == LR_AUDIO_NONE && out.mic_on && app.settings.play == LR_PLAY_SOUND);

    /* Turning on playback support alone never plays a startup sound. */
    in.speaker_enabled = in.voice_enabled = true;
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    run(in, 10);
    CHECK(lr_power_allows_audio(in.power) && out.audio == LR_AUDIO_NONE);
    CHECK(lr_power_allows_audio(lr_source_limit(in.power, true, true, false)));
    const lr_power_limit blocked[] = {
        lr_source_limit(in.power, true, false, false),
        lr_source_limit(in.power, true, false, true),
        {.cap_ma = LR_BUDGET_LOW_MA},
        {.cap_ma = LR_BUDGET_MAX_MA, .shutdown = true},
    };
    const lr_audio_state active[] = {LR_AUDIO_EFFECT, LR_AUDIO_RECORDING, LR_AUDIO_WAITING, LR_AUDIO_SPEAKING};
    for (size_t i = 0; i < sizeof(blocked) / sizeof(blocked[0]); i++) {
        in.power = blocked[i];
        CHECK(!lr_power_allows_audio(in.power));
        for (size_t j = 0; j < sizeof(active) / sizeof(active[0]); j++) {
            in.audio_state = active[j];
            run(in, 10);
            CHECK(out.audio == LR_AUDIO_CANCEL);
        }
    }

    /* A missing fresh IMU sample disables the speaker even during a reply. */
    in.power = rest().power;
    in.speaker_enabled = false;
    in.audio_state = LR_AUDIO_SPEAKING;
    run(in, 10);
    CHECK(out.audio == LR_AUDIO_CANCEL);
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
    CHECK(out.audio == LR_AUDIO_LEVEL && lr_app_level(&app) == 2);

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
    CHECK(out.audio == LR_AUDIO_SEND && lr_app_level(&app) == 2);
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

static void test_board_temperature_codes(void)
{
    /* Assert the two neighboring calibrated millivolt codes on both dividers.
     * The 39 C point is shared by boost admission and off-band recovery. */
    CHECK(LR_BOOST_START_C == LR_TEMP_OFF_EXIT_C);
    static const struct { float c; int rt1, rt2; } edges[] = {
        {LR_TEMP_HOT_EXIT_C, 459, 395}, {LR_TEMP_DIM_EXIT_C, 453, 401},
        {LR_BOOST_START_C, 447, 407}, {LR_BOOST_EXIT_C, 441, 413},
        {LR_TEMP_HOT_C, 434, 419}, {LR_TEMP_DIM_C, 428, 425},
        {LR_TEMP_OFF_C, 422, 430}, {LR_TEMP_SHUTDOWN_C, 376, 478},
    };
    for (unsigned i = 0; i < sizeof(edges) / sizeof(edges[0]); ++i) {
        float t;
        CHECK(lr_ntc_from_adc_mv(edges[i].rt1, &t) && t >= edges[i].c);
        CHECK(lr_ntc_from_adc_mv(edges[i].rt1 + 1, &t) && t < edges[i].c);
        CHECK(lr_rt2_from_adc_mv(edges[i].rt2, &t) && t >= edges[i].c);
        CHECK(lr_rt2_from_adc_mv(edges[i].rt2 - 1, &t) && t < edges[i].c);
    }
}

static void test_dual_temperature(void)
{
    float t, previous = -100;
    for (int mv = -1; mv <= 1601; ++mv) {
        bool valid = lr_rt2_from_adc_mv(mv, &t);
        CHECK(valid == (mv >= 60 && mv <= 920));
        if (valid) {
            CHECK(t > previous);
            previous = t;
        }
    }
    /* SEMITEC 104NT-4-R025H42G Rst values through the real 18k/10k divider. */
    const int mv[] = {86, 258, 361, 418, 454, 477, 537};
    const int target[] = {0, 25, 35, 40, 43, 45, 50};
    for (unsigned i = 0; i < sizeof(mv) / sizeof(mv[0]); ++i) {
        CHECK(lr_rt2_from_adc_mv(mv[i], &t));
        NEAR(t, target[i], 0.12f);
    }
    CHECK(!lr_rt2_from_adc_mv(0, &t) && !lr_rt2_from_adc_mv(1179, &t));
    CHECK(!lr_rt2_from_adc_mv(1047, &t)); /* short with low 3V3, tolerances, ADC error */
    for (int rt = 0; rt < 2; ++rt) {
        lr_power_state s = {0};
        lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .rt1_valid = true, .rt2_valid = true,
                             .rt1_c = 25, .rt2_c = 25, .dt_ms = 100};
        bool *valid = rt ? &in.rt2_valid : &in.rt1_valid;
        float *hotter = rt ? &in.rt2_c : &in.rt1_c;
        *hotter = 35;
        CHECK(lr_power_update(&s, &in).boost_ready);
        *hotter = 39;
        lr_power_limit p = lr_power_update(&s, &in);
        CHECK(p.cap_ma == 500 && !p.boost_ready);
        *hotter = 39.5f;
        p = lr_power_update(&s, &in);
        CHECK(p.cap_ma == 250 && !p.boost_ready && lr_power_allows_audio(p));
        *hotter = 39;
        CHECK(lr_power_update(&s, &in).cap_ma == 250);
        *hotter = 38.99f;
        CHECK(lr_power_update(&s, &in).boost_ready);
        *hotter = 39.99f;
        CHECK(lr_power_update(&s, &in).cap_ma == 250);
        *hotter = 40;
        p = lr_power_update(&s, &in);
        CHECK(p.cap_ma == 100 && !p.boost_ready && !lr_power_allows_audio(p) && p.rilim_blocked);
        *hotter = 40.5f;
        CHECK(lr_power_update(&s, &in).cap_ma == 30);
        *hotter = 41;
        CHECK(!lr_power_update(&s, &in).cap_ma);
        *hotter = 39; /* equality is not below the recovery threshold */
        for (int n = 0; n < 620; ++n) CHECK(!lr_power_update(&s, &in).cap_ma);
        *hotter = 38.5f;
        for (int n = 0; n < 600; ++n) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(lr_power_update(&s, &in).cap_ma == 30);
        *hotter = 38;
        for (int n = 0; n < 600; ++n) CHECK(lr_power_update(&s, &in).cap_ma == 30);
        CHECK(lr_power_update(&s, &in).cap_ma == 100);
        *hotter = 37.99f;
        for (int n = 0; n < 600; ++n) CHECK(lr_power_update(&s, &in).cap_ma == 100);
        CHECK(lr_power_update(&s, &in).boost_ready);
        *valid = false;
        p = lr_power_update(&s, &in);
        CHECK(!p.cap_ma && !p.boost_ready && !lr_power_allows_audio(p) && lr_power_shed_load(p, 500, false));
        *valid = true;
        for (int n = 0; n < 5; ++n) CHECK(!lr_power_update(&s, &in).cap_ma);
        *hotter = NAN;
        CHECK(!lr_power_update(&s, &in).cap_ma);
        *hotter = 25;
        for (int n = 0; n < 5; ++n) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(lr_power_update(&s, &in).cap_ma == 500);
    }
}

static void test_supplies_and_fixture(void)
{
    lr_power_state ps = {0};
    lr_usb_state usb = {0};
    lr_charger_pins charger;
    lr_power_limit raw = run_power(&ps, 3900, 25, true, 100);
    lr_app_input in = rest();
    in.external_power = true;
    in.speaker_enabled = in.voice_enabled = true;
    in.audio_state = LR_AUDIO_WAITING;
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    uint32_t scan = 0;
    for (int n = 0; n <= 20; ++n) {
        in.power = lr_supply_update(&usb, &charger, raw, true, false, false, 970, 0, 10);
        CHECK(charger.en2 == (n == 20) && !charger.en1);
        CHECK(in.power.cap_ma == (n == 20 ? 100u : 0u));
        CHECK(lr_power_allows_audio(in.power) == charger.en2 && !in.power.boost_ready);
        run(in, 10);
        CHECK((out.audio == LR_AUDIO_CANCEL) == !charger.en2);
        lr_led_test_step(&scan, &app, &in, &out);
        CHECK(lr_frame_current_ma(out.frame) == (charger.en2 ? 1u : 0u));
    }
    /* Repeated normal RILIM must not fold back merely because LEDs are capped at 100. */
    in.audio_state = LR_AUDIO_IDLE;
    for (int i = 0; i < 100; i++) {
        in.power = lr_supply_update(&usb, &charger, raw, true, false, true, 970, 0, 10);
        run(in, 10);
        CHECK(charger.en2 && in.power.rilim && lr_power_allows_audio(in.power));
        CHECK(lr_frame_current_ma(out.frame) > 0 && lr_frame_current_ma(out.frame) <= 100);
    }
    for (int cc = 0; cc < 2; ++cc) {
        in.power = lr_supply_update(&usb, &charger, raw, true, false, true, cc ? 970 : -1, cc ? -1 : 0, 10);
        CHECK(!charger.en1 && !charger.en2 && !in.power.cap_ma && !lr_power_allows_audio(in.power));
        CHECK(lr_power_shed_load(in.power, 100, true));
        in.audio_state = LR_AUDIO_SPEAKING;
        run(in, 10);
        CHECK(!lr_frame_current_ma(out.frame) && out.audio == LR_AUDIO_CANCEL);
        lr_led_test_step(&scan, &app, &in, &out);
        CHECK(!scan && !lr_frame_current_ma(out.frame));
        in.audio_state = LR_AUDIO_IDLE;
        for (int n = 0; n < 20; ++n) {
            in.power = lr_supply_update(&usb, &charger, raw, true, false, true, 970, 0, 10);
            CHECK(!charger.en2 && in.power.cap_ma == 30 && !lr_power_allows_audio(in.power));
            run(in, 10);
            CHECK(lr_frame_current_ma(out.frame) <= 30);
            lr_led_test_step(&scan, &app, &in, &out);
            CHECK(!scan && !lr_frame_current_ma(out.frame));
        }
        in.power = lr_supply_update(&usb, &charger, raw, true, false, true, 970, 0, 10);
        CHECK(charger.en2 && in.power.cap_ma == 100 && lr_power_allows_audio(in.power));
    }
    raw = run_power(&ps, 3900, 40, true, 100);
    in.power = lr_supply_update(&usb, &charger, raw, true, false, true, 970, 0, 10);
    CHECK(!charger.en2 && in.power.cap_ma == 15 && !lr_power_allows_audio(in.power));
    CHECK(!lr_supply_update(&usb, &charger, raw, true, false, false, 970, 0, 10).cap_ma);
    raw = run_power(&ps, 3900, 41, true, 100);
    CHECK(!lr_supply_update(&usb, &charger, raw, true, false, true, 970, 0, 10).cap_ma);
    raw = run_power(&ps, 3900, 25, false, 60100);
    in.external_power = false;
    in.power = lr_supply_update(&usb, &charger, raw, false, false, true, 0, 0, 10);
    CHECK(in.power.cap_ma == 500 && !charger.en2 && lr_power_allows_audio(in.power));
    run(in, 10);
    lr_led_test_step(&scan, &app, &in, &out);
    CHECK(scan == 10 && out.frame[0].r == 16 && !out.save);
    in.power = run_power(&ps, 3600, 25, false, 100);
    run(in, 10);
    lr_led_test_step(&scan, &app, &in, &out);
    CHECK(!scan && !lr_frame_current_ma(out.frame));
}

static void double_tap(lr_app_input in)
{
    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 100);
    in.key_down = true;
    run(in, 80);
    in.key_down = false;
    run(in, 30); /* second release after debounce */
}

static void test_boost(void)
{
    lr_app_input in = rest();
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    double_tap(in);
    CHECK(out.boost_started && out.save && app.boost_ms == 60000 && lr_app_level(&app) == 2);
    CHECK(app.settings.level == 1 && app.settings.cooling);
    lr_settings saved = app.settings;
    run(in, 59990);
    CHECK(app.boost_ms == 10 && lr_frame_current_ma(out.frame) > 450);
    run(in, 10);
    CHECK(out.boost_ended && app.cooldown_ms == 60000 && lr_app_level(&app) == 1);
    CHECK(lr_frame_current_ma(out.frame) > 200 && lr_frame_current_ma(out.frame) <= 250);
    for (int k = 0; k < 4; ++k) {
        double_tap(in);
        CHECK(lr_app_level(&app) == k % 2 && !out.boost_started);
    }
    run(in, app.cooldown_ms);
    CHECK(!app.cooldown_ms && !app.settings.cooling && out.save && lr_app_level(&app) == 1);
    double_tap(in);
    CHECK(out.boost_started);
    tap();
    CHECK(app.settings.play == LR_PLAY_SOUND && app.boost_ms == 59400);
    in.audio_level = 1;
    CHECK(lr_app_level(&app) == 2);
    in.speaker_enabled = in.voice_enabled = true;
    in.audio_state = LR_AUDIO_WAITING;
    in.elapsed_ms = 59400; /* stalled worker, animation dt remains capped */
    run(in, 10);
    CHECK(out.boost_ended && lr_app_level(&app) == 1 && lr_frame_current_ma(out.frame) <= 30);
    in = rest();
    run(in, 10);
    CHECK(!app.boost_ms && app.cooldown_ms == 59990);
    for (int wake = LR_WAKE_COLD; wake <= LR_WAKE_MOTION; ++wake) {
        lr_app_init(&app, &saved, wake);
        CHECK(lr_app_level(&app) == 0 && app.cooldown_ms == 60000 && !app.boost_ms && !app.medium_ms);
    }
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    double_tap(in);
    CHECK(!app.boost_ms && lr_app_level(&app) == 0);
    saved.level = 2;
    saved.version = 1;
    saved.play = LR_PLAY_SPIN;
    saved.mag.valid = true;
    lr_app_init(&app, &saved, LR_WAKE_COLD);
    CHECK(lr_app_level(&app) == 0 && app.settings.play == LR_PLAY_SPIN && app.settings.mag.valid);
    CHECK(app.settings.version == LR_SETTINGS_VERSION && app.settings.cooling);

    lr_power_state ps = {0};
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in.power = run_power(&ps, 3900, 39, false, 100);
    double_tap(in);
    CHECK(!app.boost_ms && lr_app_level(&app) == 0);
    double_tap(in);
    in.power = run_power(&ps, 3900, 35, false, 100);
    double_tap(in);
    CHECK(lr_app_level(&app) == 2);
    in.power = run_power(&ps, 3900, 39.49f, false, 100);
    run(in, 100);
    CHECK(lr_app_level(&app) == 2);
    in.power = run_power(&ps, 3900, 39.5f, false, 100);
    run(in, 10);
    CHECK(out.boost_ended && lr_app_level(&app) == 1 && lr_frame_current_ma(out.frame) <= 250);
    in.power = run_power(&ps, 3900, 30, false, 100);
    run(in, 60100);
    CHECK(lr_app_level(&app) == 1); /* cooling never resumes boost on its own */

    for (int scenario = 0; scenario < 5; ++scenario) {
        in = rest();
        lr_app_init(&app, NULL, LR_WAKE_COLD);
        double_tap(in);
        switch (scenario) {
        case 0: in.external_power = true; in.power = lr_source_limit(in.power, true, true, true); break;
        case 1: in.power.cap_ma = 100; break;
        case 2: in.power.cap_ma = 0; break;
        case 3: in.accel.z = -1; break;
        case 4: in.power.shutdown = true; break;
        }
        run(in, 1000);
        CHECK(!app.boost_ms && app.cooldown_ms && app.settings.level == 1);
        in = rest();
        run(in, 10);
        CHECK(!app.boost_ms && lr_frame_current_ma(out.frame) <= 250);
    }
}

static void test_medium_budget(void)
{
    lr_app_input in = rest();
    in.gyro.x = 90;
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    CHECK(app.medium_ms == 900000 && app.settings.medium_cooling && lr_app_level(&app) == 1);
    for (int n = 0; n < 89999; ++n) {
        lr_app_step(&app, &in, &out);
        CHECK(!out.save && out.sleep == LR_SLEEP_NONE && !out.medium_ended);
    }
    CHECK(app.medium_ms == 10 && lr_frame_current_ma(out.frame) > 200);
    lr_app_step(&app, &in, &out);
    CHECK(out.medium_timeout && !out.medium_thermal && out.medium_ended && out.save);
    CHECK(!app.medium_ms && lr_app_level(&app) == 0 && lr_frame_current_ma(out.frame) <= 100);
    double_tap(in);
    CHECK(!out.medium_started && !app.medium_ms && !lr_app_level(&app));
    /* A scheduler stall or USB use does not count as verified low/cool time. */
    in.elapsed_ms = 60000;
    run(in, 10);
    CHECK(!app.medium_ms && !app.medium_cool_ms);
    in.elapsed_ms = 0;
    in.external_power = true;
    in.power = lr_source_limit(in.power, true, true, true);
    run(in, 70000);
    CHECK(!app.medium_ms && !app.medium_cool_ms);
    in = rest();
    run(in, 60000);
    CHECK(!app.medium_ms && app.medium_cool_ms == 59990);
    run(in, 10);
    CHECK(app.medium_ms == 900000 && !app.settings.medium_cooling && !lr_app_level(&app));
    double_tap(in);
    CHECK(out.medium_started && out.save && lr_app_level(&app) == 1 && app.medium_ms == 900000);

    /* Force a real double click on the very tick that expires the allowance. */
    app.medium_ms = 290;
    in.speaker_enabled = true;
    double_tap(in);
    CHECK(out.medium_timeout && !out.boost_started && !out.medium_started && !lr_app_level(&app));
    CHECK(out.audio == LR_AUDIO_NONE && lr_frame_current_ma(out.frame) <= 100);

    /* Short manual low intervals pause the countdown, never refill it. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.power.boost_ready = false;
    run(in, 1200);
    double_tap(in);
    CHECK(out.medium_ended && !out.medium_timeout && !out.medium_thermal);
    uint32_t left = 900000 - 1200 - 290;
    CHECK(!lr_app_level(&app) && app.medium_ms == left);
    in.power.boost_ready = true;
    run(in, 12000);
    double_tap(in);
    CHECK(out.medium_started && app.medium_ms == left && app.settings.medium_cooling);
    /* USB, blanking and recovery all debit elapsed time, independent of animation dt. */
    for (int i = 0; i < 3; ++i) {
        in = rest();
        if (!i) {
            in.external_power = true;
            in.power = lr_source_limit(in.power, true, true, true);
        } else if (i == 1) {
            in.power = (lr_power_limit){0};
        }
        in.elapsed_ms = 31000;
        run(in, 10);
        left -= 31000;
        CHECK(app.medium_ms == left && !out.save && lr_app_level(&app) == 1);
    }
    in = rest();
    tap();
    left -= 600;
    CHECK(app.medium_ms == left && app.settings.play == LR_PLAY_SOUND);
    in.speaker_enabled = in.voice_enabled = true;
    in.audio_state = LR_AUDIO_WAITING;
    in.elapsed_ms = left + 15;
    run(in, 10);
    CHECK(out.medium_timeout && !lr_app_level(&app) && lr_frame_current_ma(out.frame) <= 30);
    /* Seven full high/cool cycles and a final truncated boost. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    in = rest();
    in.gyro.x = 90;
    for (int i = 0; i < 7; ++i) {
        double_tap(in);
        CHECK(out.boost_started && app.boost_ms == 60000);
        run(in, 120000);
        CHECK(!app.cooldown_ms && lr_app_level(&app) == 1 &&
              app.medium_ms == 900000u - 120290u * (i + 1));
    }
    double_tap(in);
    CHECK(out.boost_started && app.medium_ms < app.boost_ms);
    run(in, app.medium_ms);
    CHECK(!lr_app_level(&app) && out.boost_ended && out.medium_timeout && app.cooldown_ms == 60000);
    CHECK(lr_frame_current_ma(out.frame) <= 100);
}

static void test_medium_persistence(void)
{
    lr_app_input in = rest();
    lr_settings old;
    lr_settings_default(&old);
    old.version = 2;
    old.medium_cooling = 123; /* previous padding */
    old.mag.valid = true;
    old.play = LR_PLAY_SPIN;
    lr_app_init(&app, &old, LR_WAKE_COLD);
    CHECK(lr_app_level(&app) == 1 && app.settings.medium_cooling && app.settings.mag.valid);
    lr_settings committed = app.settings;
    for (int wake = LR_WAKE_COLD; wake <= LR_WAKE_MOTION; ++wake) {
        lr_app_init(&app, &committed, wake);
        CHECK(!lr_app_level(&app) && !app.medium_ms && app.settings.mag.valid && app.settings.play == old.play);
    }
    old.cooling = 1;
    lr_app_init(&app, &old, LR_WAKE_COLD);
    CHECK(!lr_app_level(&app) && !app.medium_ms && app.cooldown_ms == 60000);
    old.cooling = old.level = 0;
    lr_app_init(&app, &old, LR_WAKE_COLD);
    CHECK(!lr_app_level(&app) && app.medium_ms == 900000);
    double_tap(in);
    CHECK(out.medium_started && app.settings.medium_cooling);
    lr_app_storage_failed(&app, &out);
    CHECK(!lr_app_level(&app) && !app.medium_ms && !lr_frame_current_ma(out.frame));
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    double_tap(in);
    CHECK(app.boost_ms);
    lr_app_storage_failed(&app, &out);
    CHECK(!app.boost_ms && !app.medium_ms && out.boost_ended && out.medium_ended &&
          !lr_frame_current_ma(out.frame) && out.audio == LR_AUDIO_NONE);
}

static void test_hot_shutdown(void)
{
    lr_power_state s = {0};
    lr_app_input in = rest();
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    double_tap(in);
    in.power = run_power(&s, 3900, 40, false, 100);
    run(in, 10);
    CHECK(out.medium_thermal && out.medium_ended && out.boost_ended && !out.medium_timeout);
    CHECK(!lr_app_level(&app) && !app.medium_ms && lr_frame_current_ma(out.frame) <= 100);
    in.power = run_power(&s, 3900, 40.5f, false, 100);
    run(in, 10);
    CHECK(!out.save && lr_frame_current_ma(out.frame) <= 30);
    in.power = run_power(&s, 3900, 41, false, 100);
    run(in, 10);
    CHECK(!lr_frame_current_ma(out.frame) && !out.save);
    in.power = run_power(&s, 3900, 32, false, 60100);
    run(in, 10);
    CHECK(!app.medium_ms && !lr_app_level(&app) && in.power.boost_ready);
    run(in, 60000);
    CHECK(app.medium_ms == 900000 && !lr_app_level(&app));
    double_tap(in);
    CHECK(out.medium_started && lr_app_level(&app) == 1);

    /* Either startup reading can veto even a USB-powered boot, including
     * when the other (or the replacement) probe is disconnected. */
    for (int i = 0; i < 4; ++i) {
        lr_power_input pair[2] = {
            {.external_power = true, .rt1_valid = true, .rt2_valid = true, .rt1_c = 32, .rt2_c = 32},
            {.external_power = true, .rt1_valid = true, .rt2_valid = true, .rt1_c = 32, .rt2_c = 32},
        };
        if (i % 2) pair[i / 2].rt2_c = 50;
        else pair[i / 2].rt1_c = 50;
        pair[1 - i / 2].rt1_valid = pair[1 - i / 2].rt2_valid = false;
        s = (lr_power_state){0};
        lr_power_startup_temperatures(&s, &pair[0], &pair[1]);
        in.power = lr_power_update(&s, &pair[1]);
        CHECK(s.thermal_shutdown && !in.power.cap_ma && in.power.shutdown && in.power.rilim_blocked);
        lr_app_init(&app, NULL, LR_WAKE_COLD);
        CHECK(run(in, 10) == LR_SLEEP_OFF && !app.download_idle && out.audio == LR_AUDIO_CANCEL);
        lr_thermal_memory sleep = lr_power_suspend(&s);
        s = (lr_power_state){0};
        lr_power_resume(&s, sleep);
        CHECK(!s.battery_seen && !s.thermal_shutdown && s.overheat && s.dim && s.rilim_blocked);
        in.power = run_power(&s, 3900, 32, true, 60000);
        CHECK(!in.power.cap_ma && !in.power.shutdown && !lr_power_allows_rilim(in.power));
        CHECK(!lr_power_allows_rilim(run_power(&s, 3900, 32, true, 100)));
        CHECK(s.usb_heat_lock && !s.overheat && !s.dim);
        CHECK(lr_power_allows_rilim(run_power(&s, 3900, 32, false, 600)));
    }
}

static void test_thermal_dim_deadline(void)
{
    for (int probe = 0; probe < 2; ++probe) {
        lr_power_state s = {0};
        lr_power_input in = {.dt_ms = 100, .vbat_valid = true, .vbat_mv = 3950,
                             .rt1_valid = true, .rt2_valid = true, .rt1_c = 35, .rt2_c = 35};
        float *temp = probe ? &in.rt1_c : &in.rt2_c;
        bool *other = probe ? &in.rt2_valid : &in.rt1_valid;
        *temp = 40.5f;
        CHECK(lr_power_update(&s, &in).cap_ma == 30 && s.dim_trip && s.dim_ms == 0);
        *temp = 40; /* below trip, not below the release threshold */
        for (int k = 0; k < 1799; ++k) CHECK(lr_power_update(&s, &in).cap_ma == 30);
        CHECK(s.dim_ms == 179900 && !s.dim_timeout);
        CHECK(!lr_power_update(&s, &in).cap_ma && s.dim_timeout && s.overheat);
        CHECK(s.dim_ms == 180000);
        *temp = 38.5f;
        for (int k = 0; k < 700; ++k) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(s.dim_timeout && s.overheat);
        lr_thermal_memory memory = lr_power_suspend(&s);
        s = (lr_power_state){0};
        lr_power_resume(&s, memory);
        CHECK(s.dim_timeout && s.dim_ms == 180000 && s.overheat);
        *temp = 38.4f;
        for (int k = 0; k < 600; ++k) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(lr_power_update(&s, &in).cap_ma == 100 && !s.dim_trip && !s.dim_ms && !s.dim_timeout);
        CHECK(s.rilim_blocked); /* the hot lock still requires both below 38 */
        *temp = 37.9f;
        for (int k = 0; k < 600; ++k) CHECK(lr_power_update(&s, &in).cap_ma == 100);
        CHECK(lr_power_update(&s, &in).cap_ma == 500 && !s.rilim_blocked);

        /* A transient missing sample without a qualifying hot reading cannot
         * create a dim timeout even if the protective hysteresis stays set. */
        *temp = 39.5f;
        *other = false;
        CHECK(!lr_power_update(&s, &in).cap_ma);
        *other = true;
        for (int k = 0; k < 1900; ++k) lr_power_update(&s, &in);
        CHECK(!s.dim_trip && !s.dim_ms && !s.dim_timeout && !s.rilim_blocked);
        *temp = 37;
        CHECK(lr_power_update(&s, &in).boost_ready);

        *temp = 40.5f;
        for (int k = 0; k < 1000; ++k) CHECK(lr_power_update(&s, &in).cap_ma == 30);
        *other = false;
        CHECK(!lr_power_update(&s, &in).cap_ma);
        *other = true;
        *temp = 38.8f;
        CHECK(s.dim_ms == 100000);
        for (int k = 0; k < 600; ++k) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(lr_power_update(&s, &in).cap_ma == 30 && s.dim_ms == 100000);
        memory = lr_power_suspend(&s);
        s = (lr_power_state){0};
        lr_power_resume(&s, memory);
        CHECK(s.dim_ms == 100000 && s.dim_trip);
        in.dt_ms = 80000; /* do not cap protection time to animation dt */
        CHECK(!lr_power_update(&s, &in).cap_ma && s.dim_timeout);
    }

    /* The 180 s trip and subsequent dark time do not reset idle sleep. */
    lr_app_init(&app, NULL, LR_WAKE_COLD);
    lr_power_state s = {0};
    lr_app_input in = rest();
    in.dt_ms = 100;
    for (int k = 0; k < 3000; ++k) {
        in.power = run_power(&s, 3900, 40.5f, false, 100);
        lr_app_step(&app, &in, &out);
        CHECK(lr_frame_current_ma(out.frame) <= (k < 1800 ? 30u : 0u));
        CHECK(out.sleep == (k == 2999 ? LR_SLEEP_OFF : LR_SLEEP_NONE));
    }
    CHECK(s.dim_timeout && app.idle_ms == 300000);
}

static void test_conflicting_supply(void)
{
    CHECK(!lr_usb_present(false, false, 150, 150));
    CHECK(lr_usb_present(false, false, 151, 0));
    CHECK(lr_usb_present(true, false, 0, 0));
    const struct { bool chg; int cc1, cc2; } conflict[] = {
        {false, 970, 0}, {false, 0, 350}, {true, 0, 0}, {false, -1, 0}, {false, 0, -1}
    };
    for (unsigned k = 0; k < sizeof(conflict) / sizeof(conflict[0]); ++k) {
        lr_power_state s = {0};
        lr_usb_state usb = {0};
        lr_charger_pins charger;
        bool chg = conflict[k].chg;
        int cc1 = conflict[k].cc1, cc2 = conflict[k].cc2;
        bool possible = lr_usb_present(false, chg, cc1, cc2);
        CHECK(possible);
        /* Cold start with missing PGOOD, then a valid supply and >500 ms PG fault. */
        for (int phase = 0; phase < 3; ++phase) {
            bool pg = phase == 1;
            lr_power_input in = {.vbat_valid = true, .vbat_mv = 4070, .rt1_valid = true, .rt2_valid = true,
                                 .rt1_c = 25, .rt2_c = 25, .dt_ms = 100, .external_power = pg,
                                 .usb_conflict = !pg && possible};
            lr_power_limit raw = {0};
            for (int n = 0; n < 13; ++n) raw = lr_power_update(&s, &in);
            CHECK(!s.battery_seen && !raw.boost_ready && !raw.shutdown);
            for (int j = 0; j < 120; ++j) {
                lr_power_limit lim = lr_supply_update(&usb, &charger, raw, pg, chg, false,
                                                      pg ? 970 : cc1, pg ? 0 : cc2, 10);
                CHECK(charger.en2 == (pg && j >= 20));
                CHECK(lim.cap_ma == (charger.en2 ? 100u : 0u));
                CHECK(!lim.boost_ready && lr_power_allows_audio(lim) == charger.en2);
            }
        }
        /* Residual CC voltage, followed by an actual unplug. */
        CHECK(lr_usb_present(false, false, 170, 0));
        CHECK(!lr_usb_present(false, false, 20, 0));
        CHECK(!run_power(&s, 3900, 25, false, 500).cap_ma);
        CHECK(!s.battery_seen);
        CHECK(run_power(&s, 3900, 25, false, 100).boost_ready);
        CHECK(s.battery_seen);
        lr_power_limit raw = run_power(&s, 3900, 25, possible, 100);
        CHECK(!lr_supply_update(&usb, &charger, raw, false, chg, true, cc1, cc2, 10).cap_ma);
    }
    /* A missing ADC calibration can invalidate CC and VBAT at once. Neither
     * contradictory CC nor CHG alone can defer the 2 s battery shutdown. */
    lr_power_input lost = {.usb_conflict = true, .dt_ms = 100};
    lr_power_state state = {0};
    for (int n = 0; n < 19; ++n) CHECK(!lr_power_update(&state, &lost).shutdown);
    CHECK(lr_power_update(&state, &lost).shutdown && !state.battery_seen);
    lost.external_power = true;
    lost.usb_conflict = false;
    CHECK(!lr_power_update(&state, &lost).shutdown);
}

static void test_thermal_recovery(void)
{
    for (int i = 0; i < 2; ++i) {
        for (int high = 0; high < 2; ++high) {
            lr_power_state s = {0};
            lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .dt_ms = 100,
                                 .rt1_valid = !i, .rt2_valid = i, .rt1_c = 25, .rt2_c = 25};
            float *working = i ? &in.rt2_c : &in.rt1_c;
            *working = high ? 52 : 41;
            CHECK(!lr_power_update(&s, &in).cap_ma);
            in.rt1_valid = in.rt2_valid = true;
            *working = high ? 44 : 39;
            lr_power_limit lim = {0};
            for (int k = 0; k < 6; ++k) {
                in.dt_ms = k % 3 == 1 ? 101 : 100;
                lim = lr_power_update(&s, &in);
                if (k < 5) CHECK(lim.cap_ma == 0);
            }
            CHECK(!s.sensor_fault && s.hot && s.overheat && s.thermal_shutdown == high);
            CHECK(!lim.cap_ma && !lr_power_allows_audio(lim));
            *working = 37;
            CHECK(!lr_power_update(&s, &in).boost_ready);
            for (int k = 0; k < 600; ++k) lim = lr_power_update(&s, &in);
            CHECK(lim.boost_ready == !high && lim.shutdown == high);
        }
    }
    lr_power_state s = {0};
    lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .dt_ms = 100,
                         .rt1_valid = false, .rt2_valid = true, .rt1_c = 25, .rt2_c = 25};
    CHECK(!lr_power_update(&s, &in).cap_ma);
    in.rt1_valid = true;
    for (int j = 0; j < 5; ++j) CHECK(!lr_power_update(&s, &in).cap_ma);
    in.dt_ms = 2500; /* stall does not prove 500 ms of healthy readings */
    CHECK(!lr_power_update(&s, &in).cap_ma);
    in.dt_ms = 101;
    for (int j = 0; j < 4; ++j) CHECK(!lr_power_update(&s, &in).cap_ma);
    CHECK(lr_power_update(&s, &in).boost_ready);
    in.external_power = true;
    lr_power_update(&s, &in);
    in.external_power = false;
    CHECK(!lr_power_update(&s, &in).cap_ma);
    in.dt_ms = 2000;
    CHECK(!lr_power_update(&s, &in).cap_ma);
}

static void test_usb_thermal_idle(void)
{
    /* Cold USB, no proven cell. Repeated heat trips must not reset the
     * five-minute timer regardless of the output state at the deadline. */
    for (int dark = 0; dark < 2; ++dark) {
        lr_power_state s = {0};
        lr_usb_state usb = {0};
        lr_charger_pins pins;
        lr_app_input in = rest();
        in.external_power = true;
        in.dt_ms = 100;
        lr_app_init(&app, NULL, LR_WAKE_COLD);
        int starts = 0;
        const int last = LR_IDLE_TIMEOUT_MS / 100 + 1; /* first budget at tick 2 */
        for (int i = 0; i <= last; ++i) {
            bool trip = i % 700 == 10 && (dark || i < 2000);
            lr_power_limit raw = run_power(&s, 3900, trip ? 41 : 35, true, 100);
            bool previous = usb.high;
            in.power = lr_supply_update(&usb, &pins, raw, true, false, s.battery_seen, 970, 0, 100);
            CHECK(!s.battery_seen && !pins.en1 && pins.en2 == in.power.rilim);
            if (pins.en2 && !previous) ++starts;
            if (i >= 10) CHECK(!pins.en2 && s.usb_heat_lock && !in.power.cap_ma);
            lr_app_step(&app, &in, &out);
            if (i < last) CHECK(out.sleep == LR_SLEEP_NONE);
        }
        CHECK(starts == 1);
        CHECK(out.sleep == LR_SLEEP_OFF);
        CHECK(!lr_frame_current_ma(out.frame));
    }
}

static void test_usb_download_boot(void)
{
    lr_app_input in = rest();
    in.external_power = true;
    in.power = (lr_power_limit){0};
    in.dt_ms = 100;
    /* A cable inserted between either boot sample and the first loop tick
     * must not turn a battery start into an indefinite download standby. */
    for (int mask = 0; mask < 4; ++mask) {
        lr_app_init(&app, NULL, LR_WAKE_COLD);
        lr_app_observe_pgood(&app, mask & 1);
        lr_app_observe_pgood(&app, mask & 2);
        CHECK(run(in, LR_IDLE_TIMEOUT_MS + 1000) == (mask == 3 ? LR_SLEEP_NONE : LR_SLEEP_OFF));
    }
    enum { LATE_PLUG, PG_GLITCH, PG_LOST, UNPLUG_FAULT, UNPLUG_HEALTHY };
    for (int mode = LATE_PLUG; mode <= UNPLUG_HEALTHY; ++mode) {
        bool fault = mode == LATE_PLUG || mode == UNPLUG_FAULT;
        lr_power_state s = {0};
        lr_usb_state usb = {0};
        lr_charger_pins pins;
        lr_app_init(&app, NULL, LR_WAKE_COLD);
        /* With a missing RT2 the budget can stay zero for the entire test. */
        lr_power_input p = {.vbat_valid = true, .vbat_mv = 3900, .rt1_valid = true,
                            .rt2_valid = !fault, .rt1_c = 25, .rt2_c = 25};
        int deadline = LR_IDLE_TIMEOUT_MS + (mode == LATE_PLUG ? 0 : 20000);
        for (int t = 0; t < deadline; t += 100) {
            bool cable = mode == LATE_PLUG ? t >= 20000 :
                         mode < UNPLUG_FAULT || t < 20000 || t >= 25000;
            int cc = cable ? 360 : 0;
            bool pg = cable && !(mode == PG_GLITCH && t == 20000) && !(mode == PG_LOST && t >= 20000);
            in.external_power = p.external_power = pg;
            p.usb_conflict = !pg && lr_usb_present(pg, false, cc, 0);
            p.dt_ms = 100;
            lr_power_limit raw = lr_power_update(&s, &p);
            in.power = lr_supply_update(&usb, &pins, raw, pg, false, s.battery_seen, cc, 0, 100);
            CHECK(!pins.en2 && !pins.en1);
            if (mode != UNPLUG_HEALTHY) CHECK(!in.power.cap_ma);
            lr_app_step(&app, &in, &out);
            if (t + 100 < deadline) CHECK(!out.sleep);
        }
        CHECK(!app.download_idle && app.idle_ms == LR_IDLE_TIMEOUT_MS);
        CHECK(out.sleep == (mode == UNPLUG_HEALTHY ? LR_SLEEP_STANDBY : LR_SLEEP_OFF));
        if (mode == UNPLUG_HEALTHY) CHECK(s.battery_seen && in.power.cap_ma == LR_USB100_LED_MA);
    }
}

static void test_rilim_cooling(void)
{
    for (int probe = 0; probe < 2; ++probe) {
        lr_power_state s = {0};
        lr_usb_state usb = {0};
        lr_charger_pins pins;
        lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .dt_ms = 100,
                             .rt1_valid = true, .rt2_valid = true, .rt1_c = 35, .rt2_c = 35,
                             .external_power = true};
        float *temp = probe ? &in.rt2_c : &in.rt1_c;
        bool *other = probe ? &in.rt1_valid : &in.rt2_valid;
        *temp = 41;
        *other = false; /* one failed probe cannot hide a genuine trip */
        lr_power_limit raw = lr_power_update(&s, &in);
        CHECK(!raw.cap_ma && raw.rilim_blocked);
        *other = true;
        *temp = 38.4f;
        in.external_power = false; /* a confirmed battery is still thermally locked */
        for (int n = 0; n <= 5; ++n) raw = lr_power_update(&s, &in);
        CHECK(raw.rilim_blocked && !raw.boost_ready && !raw.cap_ma && s.battery_seen);
        CHECK(!lr_power_allows_audio(raw) && !lr_power_allows_rilim(raw));
        for (int n = 0; n < 595; ++n) raw = lr_power_update(&s, &in);
        CHECK(raw.rilim_blocked && raw.cap_ma == 100);
        in.external_power = true;
        for (int n = 0; n < 100; ++n) {
            raw = lr_power_update(&s, &in);
            lr_power_limit p = lr_supply_update(&usb, &pins, raw, true, false, true, 970, 0, 100);
            CHECK(!pins.en2 && p.cap_ma == 15 && !lr_power_allows_audio(p));
        }
        CHECK(!lr_source_limit(raw, true, true, false).cap_ma);
        *temp = 38; /* exact boundary restarts the full cool interval */
        CHECK(lr_power_update(&s, &in).rilim_blocked);
        *temp = 37.9f;
        for (int n = 0; n < 500; ++n) CHECK(lr_power_update(&s, &in).rilim_blocked);
        *other = false;
        CHECK(!lr_power_update(&s, &in).cap_ma);
        *other = true;
        for (int n = 0; n < 500; ++n) CHECK(lr_power_update(&s, &in).rilim_blocked);
        in.dt_ms = 151;
        CHECK(lr_power_update(&s, &in).rilim_blocked);
        in.dt_ms = 100;
        for (int n = 1; n < 600; ++n) CHECK(lr_power_update(&s, &in).rilim_blocked);
        raw = lr_power_update(&s, &in);
        CHECK(raw.rilim_blocked && s.usb_heat_lock && s.rilim_cool.ms == 60000 && !s.dim && !s.overheat);
        in.external_power = false;
        for (int n = 0; n < 5; ++n) CHECK(lr_power_update(&s, &in).rilim_blocked);
        raw = lr_power_update(&s, &in);
        CHECK(!raw.rilim_blocked && lr_power_allows_rilim(raw));
        in.external_power = true;
        raw = lr_power_update(&s, &in);
        for (int n = 0; n <= 20; ++n) {
            lr_power_limit p = lr_supply_update(&usb, &pins, raw, true, false, true, 970, 0, 10);
            CHECK(pins.en2 == (n == 20) && p.cap_ma == (pins.en2 ? 100u : 30u));
        }

        /* A cold battery trip also survives inserting USB after brief cooling. */
        s = (lr_power_state){0};
        CHECK(run_power(&s, 3900, 40, false, 100).cap_ma == 100);
        raw = run_power(&s, 3900, 35, true, 800);
        CHECK(raw.rilim_blocked && !lr_power_allows_rilim(raw));
        /* A new boot does not inherit the RAM lock. A fault without observed
         * heat takes only 500 ms of healthy readings, then normal CC checks. */
        s = (lr_power_state){0};
        *other = false;
        raw = lr_power_update(&s, &in);
        CHECK(!raw.cap_ma && !raw.rilim_blocked);
        *other = true;
        for (int n = 0; n < 5; ++n) CHECK(!lr_power_update(&s, &in).cap_ma);
        CHECK(lr_power_allows_rilim(lr_power_update(&s, &in)));
        lr_power_input bad = in;
        bad.rt1_valid = false;
        in.rt1_c = 41;
        lr_power_input second = probe ? bad : in;
        lr_power_startup_temperatures(&s, probe ? &in : &bad, &second);
        raw = lr_power_update(&s, &second);
        CHECK(!second.rt1_valid && !raw.cap_ma && raw.rilim_blocked);
    }
}

static void test_usb_session_lock(void)
{
    for (int cell = 0; cell <= 1; ++cell) {
        lr_power_state s = {0};
        lr_usb_state usb = {0};
        lr_charger_pins pins;
        if (cell) CHECK(run_power(&s, 3900, 25, false, 100).boost_ready);
        /* One hour with the same high-current cable. No second RILIM start,
         * even if an external fixture repeatedly drives the probes hot/cold. */
        int starts = 0;
        for (int k = 0; k < 36000; ++k) {
            float t = k == 291 ? 40 : k > 291 && k % 900 == 0 ? 41 : 35;
            lr_power_limit raw = run_power(&s, 3900, t, true, 100);
            bool high = usb.high;
            lr_power_limit p = lr_supply_update(&usb, &pins, raw, true, false,
                                                s.battery_seen, 970, 0, 100);
            if (!high && pins.en2) ++starts;
            if (k < 291) {
                CHECK(p.rilim == (k >= 2) && !s.usb_heat_lock);
            } else {
                CHECK(!p.rilim && !pins.en2 && s.usb_heat_lock && !lr_power_allows_audio(p));
                CHECK(p.cap_ma == (cell && !s.overheat ? 15u : 0u));
                if (k >= 900) CHECK(s.overheat == (k % 900 <= 600));
            }
        }
        CHECK(starts == 1 && s.rilim_cool.ms >= 60000);
        /* Repeated heat must reset each hold even while locked on USB. */
        CHECK(run_power(&s, 3900, 40.5f, true, 100).cap_ma == 30);
        CHECK(run_power(&s, 3900, 35, true, 60000).cap_ma == 30 && s.dim);
        CHECK(run_power(&s, 3900, 35, true, 100).cap_ma == 100 && !s.dim);
        CHECK(run_power(&s, 3900, 40, true, 100).rilim_blocked);
        CHECK(run_power(&s, 3900, 35, false, 60000).rilim_blocked);
        CHECK(run_power(&s, 3900, 35, false, 100).boost_ready && !s.usb_heat_lock);
    }
}

static void test_usb_false_disconnect(void)
{
    lr_power_state s = {0};
    lr_power_input in = {.vbat_valid = true, .vbat_mv = 3900, .dt_ms = 100,
                         .rt1_valid = true, .rt2_valid = true, .rt1_c = 35, .rt2_c = 35};
    CHECK(run_power(&s, 3900, 40, true, 100).rilim_blocked);
    CHECK(run_power(&s, 3900, 35, true, 70000).rilim_blocked);
    /* No PGOOD but live CC, unreadable CC or CHG still active. */
    for (int k = 0; k < 3; ++k) {
        in.usb_conflict = lr_usb_present(false, k == 2, k == 0 ? 970 : k == 1 ? -1 : 0, 0);
        for (int i = 0; i < 30; ++i) {
            CHECK(lr_power_update(&s, &in).rilim_blocked && !s.unplugged.ms && !s.battery_seen);
        }
    }
    in.usb_conflict = false;
    for (int i = 0; i < 5; ++i) CHECK(lr_power_update(&s, &in).rilim_blocked && !s.battery_seen);
    CHECK(s.unplugged.ms == 400);
    CHECK(run_power(&s, 3900, 35, true, 100).rilim_blocked && !s.unplugged.ms);
    CHECK(run_power(&s, 3900, 35, false, 500).rilim_blocked);
    in.dt_ms = 151; /* no credit for scheduling gaps */
    CHECK(lr_power_update(&s, &in).rilim_blocked && !s.unplugged.ms && !s.rilim_cool.ms);
    CHECK(run_power(&s, 3900, 35, true, 60100).rilim_blocked);
    /* Neither C19 rebound nor a weak battery is an acceptable disconnect. */
    CHECK(run_power(&s, 3900, 35, false, 500).rilim_blocked);
    CHECK(run_power(&s, 3530, 35, false, 100).rilim_blocked && !s.unplugged.ms);
    CHECK(run_power(&s, 3700, 35, false, 8000).rilim_blocked && s.low_voltage);
    CHECK(run_power(&s, 3800, 35, false, 5400).rilim_blocked);
    CHECK(run_power(&s, 3800, 35, false, 100).boost_ready && !s.usb_heat_lock);
    /* Deep sleep retains the latch but not the presumed cell or old credits. */
    CHECK(run_power(&s, 3900, 41, true, 100).rilim_blocked);
    CHECK(run_power(&s, 3900, 35, true, 63000).rilim_blocked);
    lr_thermal_memory m = lr_power_suspend(&s);
    s = (lr_power_state){0};
    lr_power_resume(&s, m);
    CHECK(s.usb_heat_lock && !s.battery_seen && !s.unplugged.ms && !s.rilim_cool.ms);
    CHECK(!run_power(&s, 3900, 35, false, 500).cap_ma && !s.battery_seen);
    CHECK(run_power(&s, 3900, 35, true, 71000).rilim_blocked && !s.battery_seen);
    CHECK(run_power(&s, 3900, 35, false, 600).boost_ready);
    /* A genuinely cold restart is a new session. The two fresh readings can
     * independently veto charging even if the second reading has cooled. */
    s = (lr_power_state){0};
    in.external_power = true;
    in.dt_ms = 0;
    lr_power_input hot = in;
    hot.rt2_c = 40;
    lr_power_startup_temperatures(&s, &hot, &in);
    CHECK(lr_power_update(&s, &in).rilim_blocked && s.usb_heat_lock);
    s = (lr_power_state){0};
    in.rt2_c = 30;
    lr_power_input before = in;
    lr_power_startup_temperatures(&s, &before, &in);
    CHECK(lr_power_allows_rilim(lr_power_update(&s, &in)) && !s.usb_heat_lock);
}

int main(void)
{
    test_ring();
    test_limiter();
    test_derating();
    test_source_limit();
    test_board_temperature_codes();
    test_dual_temperature();
    test_conflicting_supply();
    test_thermal_recovery();
    test_rilim_cooling();
    test_usb_session_lock();
    test_usb_false_disconnect();
    test_usb_thermal_idle();
    test_usb_download_boot();
    test_supplies_and_fixture();
    test_boost();
    test_medium_budget();
    test_medium_persistence();
    test_hot_shutdown();
    test_thermal_dim_deadline();
    test_pgood_dropout();
    test_voltage_rebound();
    test_usb();
    test_sense();
    test_button();
    test_motion();
    test_magcal();
    test_compass();
    test_audio();
    test_app();
    test_usb_standby();
    test_voice_codec();
    test_emergency_load_shed();
    test_amp_inhibit();
    test_speaker();
    test_app_mag_cal();
    printf(failures ? "%d check(s) failed\n" : "all checks passed\n", failures);
    return failures != 0;
}
