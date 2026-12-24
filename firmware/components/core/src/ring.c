#include "lr/ring.h"

#include <math.h>
#include <string.h>

/* The design fixes only the 5 deg offset of the outer ring. The start angle of the other rings and the
 * CCW chain direction are assumptions that the PCB layout has to confirm. */
const lr_ring_def lr_rings[LR_RING_COUNT] = {
    {.first = 0, .count = 36, .radius_mm = 33.0f, .start_deg = 5.0f, .direction = 1},
    {.first = 36, .count = 24, .radius_mm = 24.0f, .start_deg = 0.0f, .direction = 1},
    {.first = 60, .count = 16, .radius_mm = 15.0f, .start_deg = 0.0f, .direction = 1},
};

float lr_wrap360(float deg)
{
    float d = fmodf(deg, 360.0f);
    if (d < 0) {
        d += 360.0f;
    }
    return d >= 360.0f ? 0.0f : d;
}

float lr_angle_diff(float a, float b)
{
    float d = lr_wrap360(a - b);
    return d > 180.0f ? d - 360.0f : d;
}

int lr_ring_of(int led)
{
    for (int i = 0; i < LR_RING_COUNT; i++) {
        if (led >= lr_rings[i].first && led < lr_rings[i].first + lr_rings[i].count) {
            return i;
        }
    }
    return -1;
}

float lr_led_angle(int led)
{
    int ring = lr_ring_of(led);
    if (ring < 0) {
        return 0;
    }
    const lr_ring_def *r = &lr_rings[ring];
    return lr_wrap360(r->start_deg + r->direction * (led - r->first) * 360.0f / r->count);
}

void lr_led_xy(int led, float *x_mm, float *y_mm)
{
    int ring = lr_ring_of(led);
    float radius = ring < 0 ? 0 : lr_rings[ring].radius_mm;
    float a = lr_led_angle(led) * LR_PI / 180.0f;
    *x_mm = radius * cosf(a);
    *y_mm = radius * sinf(a);
}

int lr_ring_nearest(int ring, float deg)
{
    const lr_ring_def *r = &lr_rings[ring];
    float steps = r->direction * (deg - r->start_deg) * r->count / 360.0f;
    int k = (int)lroundf(fmodf(steps, r->count));
    k = ((k % r->count) + r->count) % r->count;
    return r->first + k;
}

void lr_frame_clear(lr_rgb frame[LR_LED_COUNT])
{
    memset(frame, 0, LR_LED_COUNT * sizeof(lr_rgb));
}

static uint8_t add_sat(uint8_t a, float b)
{
    float v = a + b;
    return v > 255.0f ? 255 : (uint8_t)v;
}

void lr_ring_add_dot(lr_rgb frame[LR_LED_COUNT], int ring, float deg, float half_width_deg, lr_rgb color)
{
    const lr_ring_def *r = &lr_rings[ring];
    for (int i = r->first; i < r->first + r->count; i++) {
        float d = fabsf(lr_angle_diff(lr_led_angle(i), deg));
        if (d >= half_width_deg) {
            continue;
        }
        float w = 1.0f - d / half_width_deg;
        frame[i].r = add_sat(frame[i].r, color.r * w);
        frame[i].g = add_sat(frame[i].g, color.g * w);
        frame[i].b = add_sat(frame[i].b, color.b * w);
    }
}
