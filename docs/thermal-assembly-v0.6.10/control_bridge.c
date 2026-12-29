/* Host adapter for v0.6.10. Policy, gestures, effects and RGB limiting come
 * from components/core. Keep the order of events in firmware/main/main.c. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "lr/app.h"
#include "lr/ring.h"
#include "lr/sense.h"

enum { TICK = 10, DISPLAY = 20, SLOW = 100 };
enum { BATTERY, USB100, RILIM, CC_FAULT, PG_FAULT };
enum { LOW, MEDIUM, HIGH, OFF, DARK };
enum { SILENT, EFFECT, VOICE };

typedef struct {
    lr_app app;
    lr_power_state state;
    lr_power_input sample;
    lr_power_limit raw;
    lr_usb_state usb;
    lr_app_input in;
    lr_sleep sleep;
    int request, button_ms, slow_ms, render_ms;
    bool in_service, blank250;
    bool pending, long_press, lit, audio_allowed, audio_on, mic_on;
    unsigned short pixel[LR_LED_COUNT];
} control;

typedef struct {
    const char *name;
    int ms;
} event;

/* Only this small result ABI is shared with Python, never firmware structs. */
typedef struct {
    double ma[LR_LED_COUNT];
    int awake, led, audio, mic, rilim, high;
    int sleep, level, cap, lit, allowed, en2, battery_seen;
    int warm, hot, dim, overheat, blocked, usb_lock, low, critical, fault, download_idle;
    int medium_ms, medium_cool_ms, boost_ms, cooldown_ms, cool_ms, idle_ms;
    int blank250, at250, below250;
    int count;
    event events[32];
} result;

control *control_new(void) { return calloc(1, sizeof(control)); }
void control_free(control *c) { free(c); }
size_t control_result_size(void) { return sizeof(result); }

static void mark(result *r, const char *name, int ms)
{
    /* One timestamp per kind of transition in the integration window. */
    for (int i = 0; i < r->count; ++i)
        if (!strcmp(name, r->events[i].name)) return;
    if (r->count < 32) r->events[r->count++] = (event){name, ms};
}

static void sample(control *c, lr_power_input in, int ms, result *r)
{
    lr_power_state old = c->state;
    in.dt_ms = c->slow_ms;
    c->slow_ms = 0;
    if (!old.started) {
        /* Time zero follows the cold-start divider settle and double check.
         * Both initial observations have the first supplied values. */
        lr_power_input before = in;
        lr_app_observe_pgood(&c->app, before.external_power);
        lr_app_observe_pgood(&c->app, in.external_power);
        lr_power_startup_temperatures(&c->state, &before, &in);
    }
    c->sample = in;
    c->raw = lr_power_update(&c->state, &in);
    if (c->state.low_voltage && !old.low_voltage) mark(r, "low_voltage", ms);
    if (c->state.critical && !old.critical) mark(r, "critical", ms);
    if (c->state.sensor_fault && !old.sensor_fault) mark(r, "sensor_fault", ms);
    if (!c->state.sensor_fault && old.sensor_fault) mark(r, "sensor_recovered", ms);
    if (c->state.warm && !old.warm) mark(r, "warm", ms);
    if (c->state.dim && !old.dim) mark(r, "dim", ms);
    if (c->state.dim_timeout && !old.dim_timeout) mark(r, "dim_timeout", ms);
    if (!c->state.dim && old.dim) mark(r, "dim_released", ms);
    if (!c->state.overheat && old.overheat) mark(r, "overheat_released", ms);
    if (c->state.thermal_shutdown && !old.thermal_shutdown) mark(r, "thermal_shutdown", ms);
    if (c->state.hot && !old.hot) mark(r, "hot", ms);
    if (c->state.overheat && !old.overheat) mark(r, "overheat", ms);
    if (c->state.usb_heat_lock != old.usb_heat_lock)
        mark(r, c->state.usb_heat_lock ? "usb_heat_lock" : "usb_lock_released", ms);
    if (c->state.rilim_blocked != old.rilim_blocked)
        mark(r, c->state.rilim_blocked ? "rilim_blocked" : "rilim_unblocked", ms);
}

/* Translate target changes into physical key sequences, never write a
 * brightness into the running app. A persistent HIGH is a single request. */
static bool key(control *c, int target, bool retry, int ms, result *r)
{
    if (target != c->request) {
        c->request = target;
        c->pending = target != DARK;
    }
    if (!c->button_ms) {
        int level = lr_app_level(&c->app);
        bool ready = c->in.power.boost_ready && !c->app.cooldown_ms;
        if (level == target) c->pending = false;
        if (retry && target == HIGH && level != HIGH && ready && c->app.medium_ms) c->pending = true;
        if (!c->pending) return false;
        if (target != OFF && (!c->in.power.cap_ma || (target == HIGH && !ready) ||
                              ((target == HIGH || target == MEDIUM) && level == LOW &&
                               (!c->app.medium_ms || c->in.external_power || c->in.power.rilim_blocked)) ||
                              c->in.audio_state == LR_AUDIO_SPEAKING)) {
            mark(r, target == HIGH ? "high_denied" : "level_denied", ms);
            c->pending = false;
            return false;
        }
        c->long_press = target == OFF;
    }
    c->button_ms += TICK;
    int t = c->button_ms;
    if (c->long_press) {
        if (t >= LR_BTN_LONG_MS + 50) c->button_ms = 0;
        return t <= LR_BTN_LONG_MS + 20;
    }
    if (t == 300) c->button_ms = 0;
    return t <= 80 || (t > 190 && t <= 270);
}

static void render(control *c, lr_app_output *out, bool shed)
{
    if (out->boost_started || out->medium_started) {
        /* Assume a successful NVS commit. No high frame on the write tick. */
        lr_frame_limit(out->frame, out->boost_started ? LR_BUDGET_DEFAULT_MA : LR_BUDGET_LOW_MA);
        lr_ring_current_ma(out->frame, c->app.ring_ma);
    }
    c->render_ms += TICK;
    if (shed || out->sleep) {
        memset(c->pixel, 0, sizeof(c->pixel));
        memset(c->app.ring_ma, 0, sizeof(c->app.ring_ma));
        c->lit = false;
        c->render_ms = DISPLAY;
    } else if (c->render_ms >= DISPLAY || out->audio != LR_AUDIO_NONE || out->boost_ended || out->medium_ended) {
        c->render_ms = 0;
        c->lit = lr_frame_current_ma(out->frame) != 0;
        for (int i = 0; i < LR_LED_COUNT; ++i) {
            lr_rgb p = out->frame[i];
            c->pixel[i] = p.r + p.g + p.b;
        }
    }
}

int control_step(control *c, int duration_ms, float rt1, float rt2, int source,
                 int mv, int request, int active, int audio, int repeat, result *r)
{
    memset(r, 0, sizeof(*r));
    /* An explicit off request ends the injected playback before the long
     * press. A speaking worker would otherwise consume the key to cancel. */
    if (request == OFF) audio = SILENT;
    bool pg = source != BATTERY && source != PG_FAULT;
    int cc = source == BATTERY ? 0 : source == USB100 ? 400 : source == CC_FAULT ? -1 : 970;
    lr_power_input input = {
        .vbat_mv = mv, .vbat_valid = lr_vbat_plausible(mv),
        .rt1_c = rt1, .rt1_valid = isfinite(rt1), .rt2_c = rt2, .rt2_valid = isfinite(rt2),
        .external_power = pg, .usb_conflict = !pg && lr_usb_present(pg, false, cc, 0),
    };
    if (!c->state.started && !c->sleep) {
        if (request == OFF) {
            c->sleep = LR_SLEEP_OFF; /* already off when this simulation starts */
        } else {
            lr_settings saved;
            lr_settings_default(&saved);
            saved.level = request == LOW ? 0 : 1;
            lr_app_init(&c->app, &saved, LR_WAKE_COLD);
            c->request = -1;
            sample(c, input, 0, r);
            if (c->raw.shutdown) {
                c->sleep = LR_SLEEP_OFF;
                mark(r, "off", 0);
            }
        }
    }
    lr_app_input *in = &c->in;
    for (int ms = TICK; ms <= duration_ms && !c->sleep; ms += TICK) {
        /* Integrate the held outputs over [t-10 ms, t), then update at t. */
        r->awake++;
        /* Classify the held 10 ms slot. A new order at t affects [t,t+10ms). */
        if (c->in_service) {
            r->at250 += in->power.cap_ma == LR_BUDGET_DEFAULT_MA;
            r->below250 += in->power.cap_ma < LR_BUDGET_DEFAULT_MA;
            r->blank250 += c->blank250 && !c->lit;
        }
        r->led += c->lit;
        r->audio += c->audio_on;
        r->mic += c->mic_on;
        r->rilim += c->usb.high && source != BATTERY;
        r->high += c->app.boost_ms != 0;
        if (c->lit)
            for (int i = 0; i < LR_LED_COUNT; ++i) r->ma[i] += c->pixel[i];

        in->external_power = pg;
        in->dt_ms = in->elapsed_ms = TICK;
        c->slow_ms += TICK;
        if (c->slow_ms >= SLOW || c->sample.external_power != pg ||
            c->sample.usb_conflict != input.usb_conflict)
            sample(c, input, ms, r);
        bool was_high = c->usb.high;
        uint32_t previous = in->power.cap_ma;
        lr_charger_pins pins;
        in->power = lr_supply_update(&c->usb, &pins, c->raw, pg, false,
                                     c->state.battery_seen, cc, 0, TICK);
        if (pins.en1 || pins.en2 != in->power.rilim) return -1;
        bool shed = lr_power_shed_load(in->power, previous, was_high && !c->usb.high);
        c->in_service = true;
        c->blank250 = shed && source == BATTERY && previous > LR_BUDGET_DEFAULT_MA &&
                     in->power.cap_ma == LR_BUDGET_DEFAULT_MA;
        if (shed) {
            mark(r, "shed", ms);
            memset(c->app.ring_ma, 0, sizeof(c->app.ring_ma));
        }
        if (in->power.shutdown) {
            c->sleep = LR_SLEEP_OFF;
            c->lit = c->audio_on = c->audio_allowed = c->mic_on = c->usb.high = false;
            memset(c->pixel, 0, sizeof(c->pixel));
            mark(r, "off", ms);
            break;
        }
        in->accel.z = request == DARK ? -1 : 1;
        in->gyro.z = active ? 60 : 0;
        in->speaker_enabled = audio != SILENT;
        in->voice_enabled = audio == VOICE;
        c->audio_allowed = lr_power_allows_audio(in->power) && request != DARK;
        in->audio_state = !c->audio_allowed || !audio ? LR_AUDIO_IDLE :
                          audio == VOICE ? LR_AUDIO_SPEAKING : LR_AUDIO_EFFECT;
        in->key_down = key(c, request, repeat && active, ms, r);
        lr_app_output out;
        lr_app_step(&c->app, in, &out);
        if (out.medium_started) mark(r, "medium_started", ms);
        if (out.medium_timeout) mark(r, "medium_timeout", ms);
        if (out.medium_thermal) mark(r, "medium_thermal", ms);
        if (out.medium_ended) mark(r, "medium_ended", ms);
        if (out.boost_started) mark(r, "boost_started", ms);
        if (out.boost_ended) mark(r, "boost_ended", ms);
        if (out.sleep) {
            mark(r, out.sleep == LR_SLEEP_OFF ? "off" : "standby", ms);
            c->sleep = out.sleep;
            c->usb.high = false; /* power_sleep() sets EN1/2 low */
            c->audio_allowed = false;
        }
        if (was_high != c->usb.high) mark(r, c->usb.high ? "rilim_on" : "rilim_off", ms);
        if (c->audio_on && !c->audio_allowed) mark(r, "audio_cut", ms);
        c->audio_on = audio && c->audio_allowed && out.audio != LR_AUDIO_CANCEL;
        c->mic_on = out.mic_on && !c->sleep;
        render(c, &out, shed);
        if (!shed && lr_frame_current_ma(out.frame) > in->power.cap_ma) return -2;
        if (lr_app_level(&c->app) == request) c->pending = false;
    }
    for (int i = 0; i < LR_LED_COUNT; ++i)
        r->ma[i] *= LR_LED_CHANNEL_MA * (double)TICK / (255.0 * duration_ms);
    r->sleep = c->sleep;
    r->level = lr_app_level(&c->app);
    r->cap = c->sleep ? 0 : in->power.cap_ma;
    r->lit = c->lit;
    r->allowed = c->audio_allowed;
    r->en2 = c->usb.high;
    r->battery_seen = c->state.battery_seen;
    r->medium_ms = c->app.medium_ms;
    r->medium_cool_ms = c->app.medium_cool_ms;
    r->warm = c->state.warm;
    r->dim = c->state.dim;
    r->hot = c->state.hot;
    r->overheat = c->state.overheat;
    r->blocked = c->state.rilim_blocked;
    r->usb_lock = c->state.usb_heat_lock;
    r->low = c->state.low_voltage;
    r->critical = c->state.critical;
    r->fault = c->state.sensor_fault;
    r->download_idle = !c->sleep && c->app.download_idle;
    r->boost_ms = c->app.boost_ms;
    r->cooldown_ms = c->app.cooldown_ms;
    r->cool_ms = c->state.rilim_blocked ? c->state.rilim_cool.ms : 0;
    r->idle_ms = c->app.idle_ms;
    return 0;
}
