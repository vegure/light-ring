#include "lr/agent.h"

#include <string.h>
#include "lr/power.h"
#include "lr/ring.h"

static uint16_t get16(const uint8_t *bytes)
{
    return (uint16_t)(bytes[0] | ((uint16_t)bytes[1] << 8));
}

static void put16(uint8_t *bytes, uint16_t n)
{
    bytes[0] = (uint8_t)n;
    bytes[1] = (uint8_t)(n >> 8);
}

static bool percentage(uint8_t n)
{
    return n <= 100 || n == LR_AGENT_UNKNOWN_PERCENT;
}

bool lr_agent_decode(const uint8_t *p, size_t len, lr_agent_frame *out)
{
    /* Status source 0 is neutral, 1 is Codex. Retired source IDs never alias Codex. */
    if (!out || !p || len != LR_AGENT_LEN || p[0] != 1 || p[1] > 1 ||
        p[2] > LR_AGENT_STOPPED || (p[3] & 0xf0) || !percentage(p[14]) ||
        !percentage(p[15]) || p[16] > 100 || p[17] || p[18] || p[19]) return false;
    lr_agent_frame f = {
        .provider = p[1], .state = p[2], .flags = p[3],
        .token = get16(p + 4) | ((uint32_t)get16(p + 6) << 16),
        .seq = get16(p + 8), .done = get16(p + 10), .total = get16(p + 12),
        .short_left = p[14], .week_left = p[15], .volume = p[16]
    };
    if (!f.token || f.done > f.total) return false;
    *out = f;
    return true;
}

bool lr_agent_receive(lr_agent_stream *s, const uint8_t *packet, size_t len, uint32_t now_ms)
{
    lr_agent_frame f;
    if (!s || !lr_agent_decode(packet, len, &f)) return false;
    uint16_t delta = (uint16_t)(f.seq - s->frame.seq);
    if (s->seen && (!delta || delta >= 0x8000)) return false;
    *s = (lr_agent_stream){.seen = true, .received_ms = now_ms, .frame = f};
    return true;
}

bool lr_agent_fresh(const lr_agent_stream *s, uint32_t now_ms)
{
    return s && s->seen && now_ms - s->received_ms < LR_AGENT_TTL_MS;
}

bool lr_agent_event(uint8_t p[LR_AGENT_LEN], uint8_t action, uint32_t token,
                    uint16_t seq, uint16_t gesture)
{
    if (!p || !token || action < LR_AGENT_NEXT || action > LR_AGENT_CANCEL) return false;
    memset(p, 0, LR_AGENT_LEN);
    p[0] = 1;
    p[1] = action;
    /* No calibrated fuel gauge on the standard board. */
    p[2] = LR_AGENT_UNKNOWN_PERCENT;
    put16(p + 4, (uint16_t)token);
    put16(p + 6, (uint16_t)(token >> 16));
    put16(p + 8, seq);
    put16(p + 10, gesture);
    return true;
}

/* Clockwise from noon, including the half-step offset of the outer ring.
 * Chain starts at 5, 0, 0 degrees CCW from +X. */
static int led(int ring, int step)
{
    const lr_ring_def *r = lr_rings + ring;
    int start = r->count / 4 - (ring == 0); /* Film order 8, 6, 4. */
    return r->first + (start + r->count - step % r->count) % r->count;
}

static void meter(lr_rgb *rgb, int ring, unsigned remaining)
{
    if (remaining == LR_AGENT_UNKNOWN_PERCENT || !remaining) {
        /* Unknown and exhausted are deliberately different from a dark gauge. */
        rgb[led(2, ring ? 8 : 0)] = remaining ? (lr_rgb){18, 12, 3} : (lr_rgb){32, 0, 0};
        return;
    }
    int count = (int)((lr_rings[ring].count * remaining + 50) / 100);
    if (!count) count = 1;
    lr_rgb color = ring ? (lr_rgb){32, 7, 46} : (lr_rgb){0, 37, 30};
    for (int i = 0; i < count; ++i) rgb[led(ring, i)] = color;
}

static void spinner(lr_rgb *rgb, int ring, uint32_t t, bool purple)
{
    uint32_t period = purple ? 2500u : 1400u;
    float angle = 90.f - (float)(t % period) * (360.f / period);
    lr_ring_add_dot(rgb, ring, angle, 36.f,
                    purple ? (lr_rgb){42, 5, 55} : (lr_rgb){3, 30, 60});
}

static void idle(lr_rgb *rgb, uint32_t t)
{
    /* Duty-cycle VLED itself. The other 75 LEDs also draw current when dark. */
    uint32_t pulse = t % 6000u;
    if (pulse < 1200u) {
        unsigned level = (pulse < 600 ? pulse : 1200 - pulse) / 24;
        rgb[led(1, 0)] = (lr_rgb){0, 3 + level / 2, 6 + level};
    }
}

void lr_agent_render(const lr_agent_frame *f, uint32_t t, uint32_t cap_ma, lr_rgb rgb[LR_LED_COUNT])
{
    lr_frame_clear(rgb);
    if (!cap_ma) return;
    uint32_t budget = 10;
    if (!f || f->state == LR_AGENT_UNKNOWN) {
        if (t % 4000 < 350) rgb[led(0, 0)] = (lr_rgb){12, 12, 12};
    }
    if (!f) {
        budget = 3;
    } else if ((f->flags & LR_AGENT_MIC) && f->state != LR_AGENT_APPROVAL) {
        lr_frame_clear(rgb);
        budget = 25;
        int half = 1 + (7 * f->volume + 50) / 100;
        for (int i = 0; i < half; i++) {
            rgb[led(2, i)] = rgb[led(2, 15 - i)] = (lr_rgb){0, 36, 33};
        }
    } else if ((f->flags & LR_AGENT_QUOTA) && f->state != LR_AGENT_APPROVAL) {
        lr_frame_clear(rgb);
        meter(rgb, 0, f->short_left);
        meter(rgb, 1, f->week_left);
        budget = 20;
    } else {
        switch (f->state) {
        case LR_AGENT_RUNNING:
            if (f->total) {
                /* A partial run can never round up to all 36 segments. */
                int count = (36u * f->done) / f->total;
                for (int i = 0; i < count; i++) rgb[led(0, i)] = (lr_rgb){1, 5, 11};
            }
            spinner(rgb, 1, t, false);
            break;
        case LR_AGENT_INPUT: {
            unsigned p = t % 2000;
            unsigned v = 9 + (p < 1000 ? p : 2000 - p) / 21;
            lr_rgb color = {v, v * 2 / 5, 0};
            lr_ring_add_dot(rgb, 0, 0, 38, color);
            lr_ring_add_dot(rgb, 0, 180, 38, color);
            budget = 15;
            break;
        }
        case LR_AGENT_APPROVAL: {
            unsigned p = t % 1500;
            if (p < 170 || (p >= 300 && p < 470)) {
                for (int i = 0; i < 12; i++) rgb[led(0, 3 * i)] = (lr_rgb){40, 8, 0};
            }
            budget = 15;
            break;
        }
        case LR_AGENT_SERVICE:
            spinner(rgb, 1, t, true);
            break;
        case LR_AGENT_SUCCESS:
            if (t < 1500) {
                int ring = 2 - (int)(t / 500);
                for (int i = 0; i < lr_rings[ring].count; ++i) {
                    rgb[led(ring, i)] = (lr_rgb){1, 26, 7};
                }
                budget = 30;
            } else {
                idle(rgb, t);
            }
            break;
        case LR_AGENT_FAILED:
            if (t < 1500 && t % 500 < 260) {
                for (int i = 0; i < 16; i++) rgb[led(2, i)] = (lr_rgb){32, 1, 0};
                budget = 25;
            } else if (t >= 1500 && t % 4000 < 500) {
                rgb[led(2, 0)] = (lr_rgb){30, 0, 0};
            }
            break;
        case LR_AGENT_STOPPED:
            if (t < 1200) {
                rgb[led(2, 4)] = rgb[led(2, 12)] = (lr_rgb){18, 12, 9};
            } else idle(rgb, t);
            break;
        case LR_AGENT_IDLE:
            budget = 3;
            idle(rgb, t);
            break;
        default:
            break;
        }
    }
    lr_frame_limit(rgb, budget < cap_ma ? budget : cap_ma);
}

bool lr_agent_preview(const uint8_t *packet, size_t len, uint32_t t, uint32_t cap_ma,
                      uint8_t *rgb, size_t rgb_len)
{
    lr_rgb frame[LR_LED_COUNT];
    _Static_assert(sizeof(lr_rgb) == 3, "Expected RGB888");
    lr_agent_frame state;
    if (!rgb || rgb_len < sizeof(frame)) return false;
    if ((packet || len) && !lr_agent_decode(packet, len, &state)) {
        memset(rgb, 0, sizeof(frame));
        return false;
    }
    lr_agent_render(packet ? &state : NULL, t, cap_ma, frame);
    memcpy(rgb, frame, sizeof(frame));
    return true;
}
