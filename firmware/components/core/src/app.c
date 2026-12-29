#include "lr/app.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#include "lr/ring.h"

#define COMPASS_BUDGET_MA 100
#define CALIB_UI_BUDGET_MA 30
#define COMP_BUDGET_MA 100
#define MAG_CAL_TIMEOUT_MS 120000
#define ACCEL_CAL_TIMEOUT_MS 120000

/* Rotation phase: LEDs dark while sampling, short coverage display in between. */
#define ROTATE_PERIOD_MS 1000
#define ROTATE_DARK_MS 700
#define ROTATE_SETTLE_MS 100

#define COMP_SETTLE_MS 300
#define COMP_SAMPLES 50

static const uint16_t budgets[LR_BRIGHTNESS_LEVELS] = {LR_BUDGET_LOW_MA, LR_BUDGET_DEFAULT_MA, LR_BUDGET_MAX_MA};
static const float intensities[LR_BRIGHTNESS_LEVELS] = {0.25f, 0.5f, 1.0f};

void lr_settings_default(lr_settings *s)
{
    memset(s, 0, sizeof(*s));
    s->version = LR_SETTINGS_VERSION;
    s->level = 1;
    lr_mag_cal_identity(&s->mag);
    lr_accel_cal_identity(&s->accel);
}

static void enter(lr_app *app, lr_mode mode)
{
    app->mode = mode;
    app->mode_ms = 0;
    app->idle_ms = 0;
}

void lr_app_init(lr_app *app, const lr_settings *saved, lr_wake wake)
{
    memset(app, 0, sizeof(*app));
    app->download_idle = wake == LR_WAKE_COLD;
    _Static_assert(offsetof(lr_settings, mag) == 8, "preserve v1 calibration offsets");
    if (saved && (saved->version >= 1 && saved->version <= LR_SETTINGS_VERSION) &&
        saved->play < LR_PLAY_COUNT &&
        saved->level < LR_BRIGHTNESS_LEVELS) {
        app->settings = *saved;
        app->settings.version = LR_SETTINGS_VERSION;
        app->settings.cooling = (saved->version >= 2 && saved->cooling) || saved->level == 2;
        app->settings.medium_cooling = (saved->version >= 3 && saved->medium_cooling) ||
                                       app->settings.cooling;
        if (app->settings.cooling) app->cooldown_ms = LR_COOLDOWN_MS;
    } else {
        lr_settings_default(&app->settings);
    }
    if (app->settings.medium_cooling) {
        app->settings.level = 0;
    } else {
        app->medium_ms = LR_MEDIUM_MS;
        /* Commit the restart guard before the very first medium frame. */
        app->settings.medium_cooling = app->settings.level == 1;
    }
    switch (wake) {
    case LR_WAKE_KEY_FROM_OFF:
        app->mode = LR_MODE_POWER_ON;
        break;
    case LR_WAKE_KEY_FROM_STANDBY:
        app->mode = LR_MODE_ACTIVE;
        lr_button_ignore_current(&app->button);
        break;
    case LR_WAKE_MOTION:
        app->mode = LR_MODE_CONFIRM;
        break;
    default:
        app->mode = LR_MODE_ACTIVE;
        break;
    }
}

static void start_mag_cal(lr_app *app)
{
    lr_mag_fit_reset(&app->fit);
    enter(app, LR_MODE_MAG_ROTATE);
}

static bool sound_allowed(const lr_app *app, const lr_app_input *in)
{
    return in->speaker_enabled && app->mode == LR_MODE_ACTIVE && !app->face_down &&
           app->settings.play != LR_PLAY_COMPASS && lr_power_allows_audio(in->power);
}

/* The ordinary long press is never a record command. Claim only a held second tap. */
static bool voice_step(lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    lr_button *b = &app->button;
    lr_audio_state state = in->audio_state;
    if (state == LR_AUDIO_IDLE && b->pressed && b->pending_click && !b->consumed &&
        b->held_ms >= LR_TALK_HOLD_MS && b->held_ms - LR_TALK_HOLD_MS < in->dt_ms && in->key_down) {
        lr_button_ignore_current(b);
        out->audio = LR_AUDIO_RECORD;
        state = LR_AUDIO_RECORDING;
    }
    if (state == LR_AUDIO_IDLE || state == LR_AUDIO_EFFECT) {
        return false;
    }
    if (state == LR_AUDIO_RECORDING) {
        if (b->held_ms >= LR_TALK_MAX_MS) {
            out->audio = LR_AUDIO_CANCEL;
        } else if (!b->pressed) {
            out->audio = LR_AUDIO_SEND;
        }
    } else if (b->pressed && !b->consumed) {
        lr_button_ignore_current(b);
        out->audio = LR_AUDIO_CANCEL;
    }
    app->idle_ms = 0;
    lr_rgb color = {48, 0, 0};
    if (state == LR_AUDIO_RECORDING) {
        color = (lr_rgb){0, 44, 42};
    } else if (state == LR_AUDIO_WAITING) {
        color = (lr_rgb){45, 16, 0};
    } else if (state == LR_AUDIO_SPEAKING) {
        color = (lr_rgb){5, 15, 62};
    }
    if (state != LR_AUDIO_STOPPING && out->audio != LR_AUDIO_CANCEL) {
        lr_ring_add_dot(out->frame, 2, (app->mode_ms % 1800) * 0.2f, 65, color);
    }
    return true;
}

/* A boost is a temporary override of medium. No mode, voice task or reboot
 * can restart it. The cooling marker is committed before the first bright frame. */
void lr_app_end_boost(lr_app *app, lr_app_output *out)
{
    if (!app->boost_ms) return;
    app->boost_ms = 0;
    app->cooldown_ms = LR_COOLDOWN_MS;
    out->boost_ended = true;
}

/* Admission to either raised level depends on its restart guard being durable. */
void lr_app_storage_failed(lr_app *app, lr_app_output *out)
{
    lr_app_end_boost(app, out);
    app->settings.level = 0;
    app->settings.medium_cooling = 1;
    app->medium_ms = app->medium_cool_ms = 0;
    app->medium_cool = false;
    out->medium_ended = true;
    out->audio = LR_AUDIO_NONE;
    lr_frame_clear(out->frame);
    memset(app->ring_ma, 0, sizeof(app->ring_ma));
}

static void update_boost(lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    uint32_t elapsed = in->elapsed_ms ? in->elapsed_ms : in->dt_ms;
    if (app->boost_ms) {
        if (elapsed >= app->boost_ms || in->external_power || in->power.shutdown ||
            in->power.cap_ma < LR_BUDGET_MAX_MA || app->mode != LR_MODE_ACTIVE) {
            lr_app_end_boost(app, out);
        } else {
            app->boost_ms -= elapsed;
        }
    } else if (app->cooldown_ms) {
        if (elapsed >= app->cooldown_ms) {
            app->cooldown_ms = 0;
            app->settings.cooling = 0;
            out->save = true;
        } else {
            app->cooldown_ms -= elapsed;
        }
    }
}

/* The allowance follows the selected level, not the animation, load cap,
 * current USB state or mode. A boost consumes the same wall-clock interval. */
static void update_medium(lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    uint32_t elapsed = in->elapsed_ms ? in->elapsed_ms : in->dt_ms;
    lr_settings *s = &app->settings;
    if (s->level == 1) {
        out->medium_timeout = elapsed >= app->medium_ms;
        out->medium_thermal = in->power.rilim_blocked;
        if (out->medium_timeout || out->medium_thermal) {
            lr_app_end_boost(app, out);
            app->medium_ms = 0;
            s->level = 0;
            out->medium_ended = out->save = true;
        } else {
            app->medium_ms -= elapsed;
        }
    } else if (in->power.rilim_blocked) {
        /* A voluntary dip to low just before a trip cannot save a session. */
        if (!s->medium_cooling) s->medium_cooling = out->save = true;
        app->medium_ms = 0;
    }

    bool cool = !s->level && s->medium_cooling && !in->external_power &&
                in->power.boost_ready && !in->power.rilim_blocked && !in->power.shutdown;
    if (!cool || !app->medium_cool || elapsed > 150) {
        app->medium_cool_ms = 0;
    } else if ((app->medium_cool_ms += elapsed) >= LR_MEDIUM_COOL_MS) {
        app->medium_ms = LR_MEDIUM_MS;
        app->medium_cool_ms = 0;
        s->medium_cooling = 0;
        out->save = true;
        cool = false;
    }
    app->medium_cool = cool;
}

static bool idle_timeout(lr_app *app, const lr_app_input *in, bool reset)
{
    uint32_t dt = in->elapsed_ms ? in->elapsed_ms : in->dt_ms;
    if (reset) {
        app->idle_ms = 0;
    } else if (dt >= LR_IDLE_TIMEOUT_MS - app->idle_ms) {
        app->idle_ms = LR_IDLE_TIMEOUT_MS;
    } else {
        app->idle_ms += dt;
    }
    return app->idle_ms >= LR_IDLE_TIMEOUT_MS;
}

static void step_active(lr_app *app, const lr_app_input *in, lr_button_event ev, bool shaken, lr_vec3 gyro,
                        lr_app_output *out)
{
    lr_settings *s = &app->settings;
    switch (ev) {
    case LR_BTN_CLICK:
        s->play = (s->play + 1) % LR_PLAY_COUNT;
        memset(&app->play_state, 0, sizeof(app->play_state));
        out->save = true;
        break;
    case LR_BTN_DOUBLE:
        if (out->boost_ended || out->medium_ended) break;
        if (app->boost_ms) {
            lr_app_end_boost(app, out);
            s->level = 0;
            out->medium_ended = true;
        } else if (s->level == 1 && !app->cooldown_ms &&
                   in->power.boost_ready && in->power.cap_ma == LR_BUDGET_MAX_MA &&
                   !in->external_power && !app->face_down && in->accel.z >= -0.8f &&
                   s->play != LR_PLAY_COMPASS) {
            s->cooling = 1;
            app->boost_ms = LR_BOOST_MS;
            out->boost_started = true;
        } else if (s->level == 1) {
            s->level = 0;
            out->medium_ended = true;
        } else {
            if (!app->medium_ms || in->external_power || in->power.rilim_blocked ||
                in->power.cap_ma < LR_BUDGET_DEFAULT_MA) break;
            s->level = 1;
            s->medium_cooling = 1;
            app->medium_cool = false;
            app->medium_cool_ms = 0;
            out->medium_started = true;
        }
        out->save = true;
        break;
    case LR_BTN_LONG:
        out->sleep = LR_SLEEP_OFF;
        break;
    case LR_BTN_VERY_LONG:
        if (s->play == LR_PLAY_COMPASS && !in->external_power) {
            start_mag_cal(app);
        } else if (s->play == LR_PLAY_LEVEL) {
            memset(&app->faces, 0, sizeof(app->faces));
            enter(app, LR_MODE_ACCEL_CAL);
        } else {
            out->sleep = LR_SLEEP_OFF;
        }
        break;
    default:
        break;
    }

    bool moving = fabsf(gyro.x) > 30 || fabsf(gyro.y) > 30 || fabsf(gyro.z) > 30;
    bool loud = s->play == LR_PLAY_SOUND && in->audio_level > 0.5f;
    if (idle_timeout(app, in, in->key_down || moving || shaken || loud) && out->sleep == LR_SLEEP_NONE) {
        out->sleep = LR_SLEEP_STANDBY;
    }
}

static void render_mag_rotate(lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    uint32_t phase = app->mode_ms % ROTATE_PERIOD_MS;
    if (phase >= ROTATE_DARK_MS) {
        for (int i = 0; i < LR_MAG_BINS; i++) {
            out->frame[lr_rings[1].first + i] =
                (app->fit.coverage & (1u << i)) ? lr_hsv(120, 0.3f) : lr_hsv(0, 0.1f);
        }
    } else if (phase >= ROTATE_SETTLE_MS && in->mag_fresh) {
        lr_mag_fit_add(&app->fit, in->mag);
    }

    if (lr_mag_fit_ready(&app->fit) && phase < ROTATE_DARK_MS) {
        if (lr_mag_fit_solve(&app->fit, &app->pending)) {
            app->comp_step = 0;
            app->comp_ms = 0;
            app->comp_n = 0;
            app->comp_sum = lr_v3(0, 0, 0);
            enter(app, LR_MODE_MAG_LEDS);
        } else {
            lr_mag_fit_reset(&app->fit);
        }
    }
}

/* Device still and flat or not, measure the field each ring adds (docs 7.10 step 2). */
static void render_mag_leds(lr_app *app, const lr_app_input *in, lr_vec3 accel, lr_vec3 gyro,
                            uint32_t cap_ma, lr_app_output *out)
{
    bool still = fabsf(gyro.x) < 3 && fabsf(gyro.y) < 3 && fabsf(gyro.z) < 3;
    if (!still) {
        app->comp_step = 0;
        app->comp_ms = 0;
        app->comp_n = 0;
        app->comp_sum = lr_v3(0, 0, 0);
        /* amber hint: put it down */
        lr_ring_add_dot(out->frame, 0, 90, 30, lr_hsv(35, 0.3f));
        return;
    }

    if (app->comp_step > 0) {
        const lr_ring_def *r = &lr_rings[app->comp_step - 1];
        for (int i = r->first; i < r->first + r->count; i++) {
            out->frame[i] = (lr_rgb){80, 80, 80};
        }
        uint32_t budget = cap_ma < COMP_BUDGET_MA ? cap_ma : COMP_BUDGET_MA;
        lr_frame_limit(out->frame, budget);
        app->comp_ma = (float)lr_frame_current_ma(out->frame);
    }

    app->comp_ms += in->dt_ms;
    if (app->comp_ms < COMP_SETTLE_MS || !in->mag_fresh) {
        return;
    }
    app->comp_sum = lr_v3_add(app->comp_sum, in->mag);
    if (++app->comp_n < COMP_SAMPLES) {
        return;
    }

    lr_vec3 mean = lr_v3_scale(app->comp_sum, 1.0f / app->comp_n);
    if (app->comp_step == 0) {
        float none[LR_RING_COUNT] = {0};
        app->comp_base = mean;
        app->pending.ref_dip_deg = lr_mag_dip_deg(accel, lr_mag_apply(&app->pending, mean, none));
    } else if (app->comp_ma > 1) {
        app->pending.led_per_ma[app->comp_step - 1] =
            lr_v3_scale(lr_v3_sub(mean, app->comp_base), 1.0f / app->comp_ma);
    }
    app->comp_step++;
    app->comp_ms = 0;
    app->comp_n = 0;
    app->comp_sum = lr_v3(0, 0, 0);

    if (app->comp_step > LR_RING_COUNT) {
        app->settings.mag = app->pending;
        memset(&app->compass, 0, sizeof(app->compass));
        out->save = true;
        enter(app, LR_MODE_ACTIVE);
    }
}

void lr_app_step(lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    memset(out, 0, sizeof(*out));
    update_boost(app, in, out);
    update_medium(app, in, out);
    /* Neither plugging in a running board nor cycling between RILIM and
     * thermal shutdown may restore the cold USB100 download exemption. */
    lr_app_observe_pgood(app, in->external_power);
    if (in->power.cap_ma || in->power.rilim_blocked) app->download_idle = false;
    app->mode_ms += in->dt_ms;

    lr_button_event ev = lr_button_update(&app->button, in->key_down, in->dt_ms);
    lr_vec3 gyro = lr_gyro_apply(&app->gyro_cal, in->gyro, in->dt_ms);
    lr_vec3 accel = lr_accel_apply(&app->settings.accel, in->accel);
    bool shaken = lr_shake_update(&app->shake, accel, in->dt_ms);

    if (in->power.shutdown) {
        out->audio = LR_AUDIO_CANCEL;
        out->sleep = LR_SLEEP_OFF;
        out->save = true;
        memset(app->ring_ma, 0, sizeof(app->ring_ma));
        return;
    }

    if (app->mode == LR_MODE_POWER_ON) {
        if (!in->key_down) {
            out->sleep = LR_SLEEP_OFF;
        } else if (app->mode_ms >= LR_BTN_LONG_MS) {
            lr_button_ignore_current(&app->button);
            enter(app, LR_MODE_ACTIVE);
        }
        return;
    }

    if (in->power.cap_ma == 0) {
        /* No visible feedback: allow power-off but never change settings or
         * start a recording. Keep a USB-only board accessible for flashing. */
        if (in->audio_state != LR_AUDIO_IDLE) {
            out->audio = LR_AUDIO_CANCEL;
        }
        if (ev == LR_BTN_LONG || ev == LR_BTN_VERY_LONG) {
            out->sleep = LR_SLEEP_OFF;
        }
        app->button.pending_click = false;
        if (app->mode != LR_MODE_ACTIVE && app->mode != LR_MODE_CONFIRM) {
            enter(app, LR_MODE_ACTIVE);
        }
        if (idle_timeout(app, in, app->download_idle) && out->sleep == LR_SLEEP_NONE) {
            out->sleep = LR_SLEEP_OFF;
        }
        memset(app->ring_ma, 0, sizeof(app->ring_ma));
        return;
    }

    float ring_ma[LR_RING_COUNT];
    memcpy(ring_ma, app->ring_ma, sizeof(ring_ma));
    bool compass_ready = false;
    if (in->mag_fresh) {
        lr_vec3 field = lr_mag_apply(&app->settings.mag, in->mag, ring_ma);
        if (app->settings.mag.valid && !in->external_power) {
            lr_compass_update(&app->compass, &app->settings.mag, accel, gyro, field, in->dt_ms);
        }
    }
    compass_ready = app->compass.initialised;

    /* face down mutes the light */
    app->face_down_ms = accel.z < -0.8f ? app->face_down_ms + in->dt_ms : 0;
    if (app->face_down_ms >= 1000) {
        app->face_down = true;
    } else if (accel.z > -0.5f) {
        app->face_down = false;
    }

    if (app->face_down) lr_app_end_boost(app, out);

    /* A face-down sample cancels audio immediately, before the light's 1 s debounce. */
    bool allow_audio = accel.z >= -0.8f && sound_allowed(app, in);
    if (allow_audio && in->voice_enabled && voice_step(app, in, out)) {
        lr_frame_limit(out->frame, 30);
        lr_ring_current_ma(out->frame, app->ring_ma);
        return;
    }

    uint8_t level = lr_app_level(app);
    uint32_t budget = budgets[level];
    lr_play_input play_in = {
        .dt_ms = in->dt_ms,
        .accel = accel,
        .gyro = gyro,
        .audio_level = in->audio_level,
        .intensity = intensities[level],
        .shaken = shaken,
        .compass_calibrated = app->settings.mag.valid,
        .compass_ready = compass_ready,
        .compass_disturbed = app->compass.disturbed,
        .external_power = in->external_power,
        .north_deg = app->compass.north_deg,
    };

    switch (app->mode) {
    case LR_MODE_CONFIRM:
        if (ev == LR_BTN_LONG || ev == LR_BTN_VERY_LONG) {
            out->sleep = LR_SLEEP_OFF;
        } else if (ev != LR_BTN_NONE || shaken) {
            enter(app, LR_MODE_ACTIVE);
        } else if (in->key_down || app->button.pending_click) {
            app->mode_ms = 0;
        } else if (app->mode_ms >= LR_CONFIRM_TIMEOUT_MS) {
            out->sleep = LR_SLEEP_STANDBY;
        }
        budget = LR_BUDGET_LOW_MA;
        play_in.intensity = intensities[0];
        break;
    case LR_MODE_ACTIVE:
        step_active(app, in, ev, shaken, gyro, out);
        if (app->mode != LR_MODE_ACTIVE || app->settings.play == LR_PLAY_COMPASS ||
            out->sleep != LR_SLEEP_NONE) {
            lr_app_end_boost(app, out);
        }
        level = lr_app_level(app);
        budget = budgets[level];
        play_in.intensity = intensities[level];
        break;
    default:
        break;
    }

    switch (app->mode) {
    case LR_MODE_MAG_ROTATE:
    case LR_MODE_MAG_LEDS:
        if (ev == LR_BTN_CLICK || in->external_power || app->mode_ms >= MAG_CAL_TIMEOUT_MS) {
            enter(app, LR_MODE_ACTIVE);
        } else if (app->mode == LR_MODE_MAG_ROTATE) {
            budget = CALIB_UI_BUDGET_MA;
            render_mag_rotate(app, in, out);
        } else {
            budget = COMP_BUDGET_MA;
            render_mag_leds(app, in, accel, gyro, in->power.cap_ma, out);
        }
        break;
    case LR_MODE_ACCEL_CAL:
        if (ev == LR_BTN_CLICK || app->mode_ms >= ACCEL_CAL_TIMEOUT_MS) {
            enter(app, LR_MODE_ACTIVE);
        } else if (lr_accel_faces_update(&app->faces, in->accel, in->dt_ms, &app->settings.accel)) {
            out->save = true;
            enter(app, LR_MODE_ACTIVE);
        } else {
            /* two LEDs per collected face */
            for (int i = 0; i < 6; i++) {
                lr_rgb c = lr_hsv((app->faces.done & (1u << i)) ? 120 : 0, 0.3f);
                out->frame[lr_rings[2].first + 2 * i] = c;
                out->frame[lr_rings[2].first + 2 * i + 1] = c;
            }
        }
        break;
    default:
        app->play_state.t_ms += in->dt_ms;
        if (!app->face_down) {
            lr_plays[app->settings.play].render(&app->play_state, &play_in, out->frame);
        }
        if (app->settings.play == LR_PLAY_COMPASS && budget > COMPASS_BUDGET_MA) {
            budget = COMPASS_BUDGET_MA;
        }
        break;
    }

    if (out->sleep != LR_SLEEP_NONE) {
        lr_frame_clear(out->frame);
        out->save = true;
    }
    if (!allow_audio || !sound_allowed(app, in) || out->sleep != LR_SLEEP_NONE) {
        if (in->audio_state != LR_AUDIO_IDLE) {
            out->audio = LR_AUDIO_CANCEL;
        }
    } else if (in->audio_state == LR_AUDIO_IDLE && out->save) {
        if (ev == LR_BTN_CLICK) out->audio = LR_AUDIO_MODE;
        if (ev == LR_BTN_DOUBLE && (out->boost_started || out->medium_started ||
            (out->medium_ended && !out->medium_timeout && !out->medium_thermal))) {
            out->audio = LR_AUDIO_LEVEL;
        }
    }
    bool feedback = in->audio_state == LR_AUDIO_EFFECT || out->audio == LR_AUDIO_MODE ||
                    out->audio == LR_AUDIO_LEVEL;
    if (feedback && budget > LR_BUDGET_LOW_MA) {
        budget = LR_BUDGET_LOW_MA;
    }
    /* A cancelled HTTPS transaction may still be unwinding in the worker. */
    if (in->audio_state != LR_AUDIO_IDLE && in->audio_state != LR_AUDIO_EFFECT && budget > 30) {
        budget = 30;
    }
    if (in->power.cap_ma < budget) {
        budget = in->power.cap_ma;
    }
    lr_frame_limit(out->frame, budget);
    lr_ring_current_ma(out->frame, app->ring_ma);

    bool calibrating = app->mode == LR_MODE_MAG_ROTATE || app->mode == LR_MODE_MAG_LEDS;
    out->mic_on = app->mode == LR_MODE_ACTIVE && app->settings.play == LR_PLAY_SOUND && !app->face_down &&
                  !feedback && out->sleep == LR_SLEEP_NONE;
    out->mag_on = calibrating || (app->settings.play == LR_PLAY_COMPASS && !in->external_power);
}

/* Replace only the displayed frame. Keep the normal input, power and sleep paths. */
void lr_led_test_step(uint32_t *ms, lr_app *app, const lr_app_input *in, lr_app_output *out)
{
    static const lr_rgb colors[] = {{16, 0, 0}, {0, 16, 0}, {0, 0, 16}};
    const uint32_t step_ms = 200;
    out->audio = LR_AUDIO_NONE;
    out->save = out->mag_on = out->mic_on = false;
    lr_frame_clear(out->frame);
    if (!lr_power_allows_audio(in->power) || (in->external_power && !in->power.rilim) ||
        out->sleep != LR_SLEEP_NONE || app->mode != LR_MODE_ACTIVE || app->face_down) {
        *ms = 0;
    } else {
        uint32_t step = *ms / step_ms;
        out->frame[step % LR_LED_COUNT] = colors[step / LR_LED_COUNT];
        lr_frame_limit(out->frame, in->power.cap_ma);
        *ms = (*ms + in->dt_ms) % (3 * LR_LED_COUNT * step_ms);
    }
    lr_ring_current_ma(out->frame, app->ring_ma);
}
