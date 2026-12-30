#include "lr/controller.h"

#include <string.h>
#include "lr/ring.h"

void lr_agent_controller_init(lr_agent_controller *c, lr_wake wake)
{
    *c = (lr_agent_controller){0};
    if (wake != LR_WAKE_COLD) lr_button_ignore_current(&c->key);
}

static void next_gesture(lr_agent_controller *c)
{
    if (++c->gesture == 0) ++c->gesture;
}

static void emit(lr_agent_controller *c, lr_agent_command *cmd, uint8_t action)
{
    cmd->generation = c->generation;
    cmd->notify = lr_agent_event(cmd->bytes, action, c->token, ++c->seq, c->gesture);
}

static void cancel(lr_agent_controller *c, lr_agent_command *cmd)
{
    if (c->recording) emit(c, cmd, LR_AGENT_CANCEL);
    c->recording = c->eligible = c->armed = false;
}

static void switch_mode(lr_agent_controller *c, lr_app *app, lr_app_output *out)
{
    lr_app_end_boost(app, out);
    app->idle_ms = 0;
    c->offline = !c->offline;
    c->switched = true;
    c->armed = c->eligible = c->reset_pending = c->pressed = false;
    lr_button_ignore_current(&c->key);
    lr_button_ignore_current(&app->button);
    out->mag_on = out->mic_on = false;
    lr_frame_clear(out->frame);
    memset(app->ring_ma, 0, sizeof(app->ring_ma));
}

static bool switch_held(const lr_button *b)
{
    return b->pressed && b->pending_click && !b->consumed && b->held_ms >= LR_BTN_LONG_MS;
}

static void gestures(lr_agent_controller *c, const lr_app_input *in, lr_app_output *out,
                     const lr_agent_peer *peer, const lr_agent_frame *f, uint32_t now,
                     bool back, bool front, lr_agent_command *cmd)
{
    lr_button *b = &c->key;
    bool was = b->pressed;
    lr_button_event key = lr_button_update(b, in->key_down, in->dt_ms);
    if (c->reset_pending) {
        if (now - c->reset_ms >= LR_FORGET_MS || !cmd->enable) {
            c->reset_pending = false;
            b->pending_click = false;
            if (b->pressed) lr_button_ignore_current(b);
        } else if (front && key == LR_BTN_DOUBLE) {
            c->reset_pending = false;
            cmd->forget = true;
        }
        return;
    }
    if (!was && b->pressed) {
        c->down_ms = now;
        c->press_back = back;
        c->pressed = true;
        /* Bind on the first down edge. Never acquire a new target mid-hold. */
        if (!b->pending_click) {
            c->token = f ? f->token : 0;
            c->generation = peer->generation;
            c->eligible = front && f;
            c->armed = c->eligible && (f->flags & LR_AGENT_ARMED);
            next_gesture(c);
        }
    }
    uint32_t held = now - c->down_ms;
    bool target = front && f && c->generation == peer->generation && c->token == f->token;
    if (!target || in->elapsed_ms > 150) c->eligible = false;
    /* An approval must be answered on the Mac. A button held while the
     * microphone was disabled cannot become a record gesture later. */
    if (!c->eligible || !(f->flags & LR_AGENT_ARMED) || f->state == LR_AGENT_APPROVAL)
        c->armed = false;
    if (c->recording) {
        if (!c->armed || held >= LR_AGENT_MAX_MS) {
            cancel(c, cmd);
        } else if (!b->pressed) {
            emit(c, cmd, LR_AGENT_END);
            c->recording = false;
        }
    }
    if (b->pressed && !b->pending_click && !b->consumed && in->key_down && front) {
        if (held >= 2000 && !peer->paired && peer->ready && cmd->enable) {
            b->consumed = true;
            cmd->pair = true;
        } else if (held >= LR_AGENT_HOLD_MS && c->armed) {
            b->consumed = true;
            c->recording = true;
            emit(c, cmd, LR_AGENT_BEGIN);
        } else if (held >= LR_AGENT_HOLD_MS && peer->paired) {
            /* A disabled mic or expired link cannot turn a long press into NEXT. */
            b->consumed = true;
        }
    }
    if (c->pressed && b->pressed && !back) c->press_back = false;
    if (c->pressed && was && !b->pressed) {
        c->pressed = false;
        if (c->press_back && back && held >= LR_AGENT_MAX_MS && peer->paired && cmd->enable) {
            b->pending_click = false;
            c->reset_pending = true;
            c->reset_ms = now;
        } else if (c->press_back && held >= LR_BTN_LONG_MS) {
            out->sleep = LR_SLEEP_OFF;
        }
    }
    if (c->eligible && (key == LR_BTN_CLICK || key == LR_BTN_DOUBLE)) {
        emit(c, cmd, key == LR_BTN_CLICK ? LR_AGENT_NEXT : LR_AGENT_ASK_QUOTA);
        c->eligible = false;
    }
}

static void display(lr_agent_controller *c, const lr_agent_frame *f, const lr_agent_peer *peer,
                    uint32_t now, lr_rgb *rgb, uint32_t cap)
{
    uint32_t token = f ? f->token : 0;
    uint8_t state = f ? f->state : LR_AGENT_UNKNOWN;
    uint8_t flags = f ? (f->flags & (LR_AGENT_QUOTA | LR_AGENT_MIC)) : 0;
    if (c->visual_token != token || c->visual_state != state || c->visual_flags != flags) {
        c->visual_token = token;
        c->visual_state = state;
        c->visual_flags = flags;
        c->visual_start = now;
    }
    if (c->reset_pending || peer->pairing) {
        lr_frame_clear(rgb);
        lr_ring_add_dot(rgb, 0, (now % 1500) * 0.24f, 45,
                        c->reset_pending ? (lr_rgb){45, 8, 0} : (lr_rgb){10, 22, 45});
        lr_frame_limit(rgb, cap < 10 ? cap : 10);
    } else {
        lr_agent_render(f, now - c->visual_start, cap, rgb);
    }
}

void lr_agent_step(lr_agent_controller *c, lr_app *app, const lr_app_input *in,
                   lr_app_output *out, const lr_agent_peer *peer, uint32_t now,
                   bool sensing_ok, lr_agent_command *cmd)
{
    *cmd = (lr_agent_command){0};
    c->switched = false;
    bool allowed = !in->power.rilim_blocked && lr_power_allows_audio(in->power);
    bool active = app->mode == LR_MODE_ACTIVE;
    bool fallback = !sensing_ok || !in->power.cap_ma || in->power.shutdown;

    if (c->offline || !active || fallback) {
        cancel(c, cmd);
        c->pressed = c->reset_pending = false;
        if (in->key_down) lr_button_ignore_current(&c->key);
        else c->key = (lr_button){0};
        lr_app_input local = *in;
        if (!c->offline && active && fallback && in->power.cap_ma) {
            /* Missing IMU or LEDs does not enable blind playback or boosts. */
            local.power.cap_ma = 0;
        }
        lr_app_step(app, &local, out);
        if (!c->offline) {
            out->mic_on = out->mag_on = false;
            if (!active && app->mode == LR_MODE_ACTIVE) lr_frame_clear(out->frame);
        } else if (active && app->mode == LR_MODE_ACTIVE && switch_held(&app->button) &&
                   !fallback && !app->face_down && out->sleep == LR_SLEEP_NONE) {
            switch_mode(c, app, out);
        }
        return;
    }

    cmd->enable = allowed;
    const lr_agent_frame *f = allowed && peer->ready && peer->paired &&
        lr_agent_fresh(&peer->stream, now) ? &peer->stream.frame : NULL;
    lr_app_input local = *in;
    local.key_down = false;
    local.speaker_enabled = local.voice_enabled = false;
    local.audio_state = LR_AUDIO_IDLE;
    /* Only a healthy, live lease or deliberate interaction prevents standby. */
    if (f || in->key_down || (allowed && peer->pairing)) app->idle_ms = 0;
    lr_app_step(app, &local, out);
    out->mic_on = out->mag_on = false;
    lr_vec3 accel = lr_accel_apply(&app->settings.accel, in->accel);
    bool back = accel.z < -0.8f;
    bool front = !app->face_down && accel.z > -0.5f;
    gestures(c, in, out, peer, f, now, back, front, cmd);
    if (switch_held(&c->key) && front && !c->reset_pending && out->sleep == LR_SLEEP_NONE) {
        cancel(c, cmd);
        switch_mode(c, app, out);
        cmd->enable = false;
        return;
    }
    if (out->sleep != LR_SLEEP_NONE) {
        cancel(c, cmd);
        cmd->enable = false;
        out->save = true;
    }
    lr_frame_clear(out->frame);
    if (front && out->sleep == LR_SLEEP_NONE && !cmd->forget) {
        display(c, f, peer, now, out->frame, in->power.cap_ma);
    }
    lr_ring_current_ma(out->frame, app->ring_ma);
}
