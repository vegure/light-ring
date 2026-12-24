#include "lr/effects.h"

#include <math.h>

#include "lr/motion.h"
#include "lr/ring.h"

lr_rgb lr_hsv(float hue_deg, float value)
{
    float h = lr_wrap360(hue_deg) / 60.0f;
    float x = 1.0f - fabsf(fmodf(h, 2.0f) - 1.0f);
    float r = 0, g = 0, b = 0;
    switch ((int)h) {
    case 0: r = 1; g = x; break;
    case 1: r = x; g = 1; break;
    case 2: g = 1; b = x; break;
    case 3: g = x; b = 1; break;
    case 4: r = x; b = 1; break;
    default: r = 1; b = x; break;
    }
    float v = fmaxf(0, fminf(1, value)) * 255.0f;
    return (lr_rgb){(uint8_t)(r * v), (uint8_t)(g * v), (uint8_t)(b * v)};
}

static void fill_ring(lr_rgb *frame, int ring, lr_rgb color)
{
    for (int i = 0; i < lr_rings[ring].count; i++) {
        frame[lr_rings[ring].first + i] = color;
    }
}

static void ambient(lr_play_state *s, const lr_play_input *in, lr_rgb *frame)
{
    if (in->shaken) {
        s->variant = (s->variant + 1) % 2;
    }
    float t = s->t_ms / 1000.0f;
    if (s->variant == 0) {
        for (int i = 0; i < LR_LED_COUNT; i++) {
            frame[i] = lr_hsv(lr_led_angle(i) + t * 30.0f + lr_ring_of(i) * 40.0f, in->intensity);
        }
    } else {
        float breath = 0.55f + 0.45f * sinf(t * 2 * LR_PI / 4.0f);
        for (int ring = 0; ring < LR_RING_COUNT; ring++) {
            fill_ring(frame, ring, lr_hsv(t * 6.0f, in->intensity * breath));
        }
    }
}

static void sound(lr_play_state *s, const lr_play_input *in, lr_rgb *frame)
{
    /* inner ring first, then middle, then outer */
    for (int ring = 0; ring < LR_RING_COUNT; ring++) {
        float part = in->audio_level * 3.0f - (LR_RING_COUNT - 1 - ring);
        float v = fmaxf(0, fminf(1, part));
        fill_ring(frame, ring, lr_hsv(s->t_ms * 0.02f + ring * 60.0f, v * in->intensity));
    }
}

static void level(lr_play_state *s, const lr_play_input *in, lr_rgb *frame)
{
    (void)s;
    float strength;
    float angle = lr_downhill_angle(in->accel, &strength);
    if (strength < 0.05f) {
        fill_ring(frame, 2, lr_hsv(120, in->intensity * 0.4f));
        return;
    }
    int ring = strength < 0.2f ? 2 : (strength < 0.45f ? 1 : 0);
    lr_ring_add_dot(frame, ring, angle, 40.0f, lr_hsv(190, in->intensity));
}

static void spin(lr_play_state *s, const lr_play_input *in, lr_rgb *frame)
{
    float dt = in->dt_ms / 1000.0f;
    if (fabsf(in->gyro.z) > 60.0f) {
        /* the dot keeps its place in the room while the disc turns under it */
        s->velocity = -in->gyro.z;
    } else {
        s->velocity *= fmaxf(0, 1.0f - 0.8f * dt);
        if (fabsf(s->velocity) < 15.0f) {
            s->velocity = 0;
        }
    }
    s->angle = lr_wrap360(s->angle + s->velocity * dt);

    if (s->velocity == 0) {
        frame[lr_ring_nearest(0, s->angle)] = lr_hsv(45, in->intensity);
        return;
    }
    float tail = s->velocity > 0 ? -1.0f : 1.0f;
    for (int k = 0; k < 4; k++) {
        lr_ring_add_dot(frame, 0, s->angle + tail * k * 14.0f, 12.0f, lr_hsv(45.0f + k * 25.0f, in->intensity / (k + 1)));
    }
}

static void compass(lr_play_state *s, const lr_play_input *in, lr_rgb *frame)
{
    bool blink = (s->t_ms / 500) % 2 == 0;
    if (in->external_power) { /* charging current swamps the earth field */
        fill_ring(frame, 2, lr_hsv(290, blink ? in->intensity * 0.3f : 0));
    } else if (!in->compass_calibrated) {
        fill_ring(frame, 2, lr_hsv(230, blink ? in->intensity * 0.5f : 0));
    } else if (in->compass_disturbed) {
        lr_ring_add_dot(frame, 0, in->north_deg, 20.0f, lr_hsv(35, blink ? in->intensity : 0));
    } else if (in->compass_ready) {
        lr_ring_add_dot(frame, 0, in->north_deg, 15.0f, lr_hsv(0, in->intensity));
    }
}

const lr_play lr_plays[LR_PLAY_COUNT] = {
    [LR_PLAY_AMBIENT] = {"ambient", ambient},
    [LR_PLAY_SOUND] = {"sound", sound},
    [LR_PLAY_LEVEL] = {"level", level},
    [LR_PLAY_SPIN] = {"spin", spin},
    [LR_PLAY_COMPASS] = {"compass", compass},
};
