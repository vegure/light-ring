#pragma once

#include "lr/types.h"

/* Front view, 0 deg at 3 o'clock, CCW positive (docs/system-design.md 3.3). */
typedef struct {
    uint8_t first;    /* chain index of the first LED */
    uint8_t count;
    float radius_mm;
    float start_deg;  /* angle of the first LED */
    int8_t direction; /* +1: chain runs CCW, -1: CW */
} lr_ring_def;

extern const lr_ring_def lr_rings[LR_RING_COUNT]; /* outer, middle, inner */

float lr_wrap360(float deg);
/* Shortest signed difference a - b, in (-180, 180]. */
float lr_angle_diff(float a, float b);
int lr_ring_of(int led);
float lr_led_angle(int led);
void lr_led_xy(int led, float *x_mm, float *y_mm);
int lr_ring_nearest(int ring, float deg);

void lr_frame_clear(lr_rgb frame[LR_LED_COUNT]);
/* Saturating add of a soft dot centred at deg; half_width_deg is where it fades to zero. */
void lr_ring_add_dot(lr_rgb frame[LR_LED_COUNT], int ring, float deg, float half_width_deg, lr_rgb color);
