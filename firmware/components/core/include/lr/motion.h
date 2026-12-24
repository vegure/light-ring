#pragma once

#include "lr/types.h"

/* Device frame: X to 3 o'clock, Y to 12 o'clock, Z out of the light face (docs 7.3). */
lr_vec3 lr_imu_to_device(lr_vec3 chip);
lr_vec3 lr_mag_to_device(lr_vec3 chip);

typedef struct {
    lr_vec3 bias;  /* dps */
    lr_vec3 sum, min, max;
    uint32_t count, ms;
} lr_gyro_cal;

/* Feed raw gyro continuously; the bias is refreshed after 1 s without movement. */
lr_vec3 lr_gyro_apply(lr_gyro_cal *c, lr_vec3 raw_dps, uint32_t dt_ms);

/* Accelerometer six-face calibration, values in g. */
typedef struct {
    lr_vec3 offset;
    lr_vec3 scale;
} lr_accel_cal;

typedef struct {
    uint8_t done;    /* bit per face: +X -X +Y -Y +Z -Z */
    float value[6];  /* reading of the dominant axis */
    lr_vec3 last;
    uint32_t still_ms;
} lr_accel_faces;

#define LR_ACCEL_ALL_FACES 0x3F

void lr_accel_cal_identity(lr_accel_cal *c);
lr_vec3 lr_accel_apply(const lr_accel_cal *c, lr_vec3 raw);
/* Returns true once all six faces were held still; out is then valid. */
bool lr_accel_faces_update(lr_accel_faces *f, lr_vec3 raw, uint32_t dt_ms, lr_accel_cal *out);

/* Disc angle (deg, CCW from +X) of the lowest point; strength is sin(tilt), 0..1. */
float lr_downhill_angle(lr_vec3 accel, float *strength);

typedef struct {
    uint8_t peaks;
    uint32_t window_ms;
    bool above;
} lr_shake;

bool lr_shake_update(lr_shake *s, lr_vec3 accel, uint32_t dt_ms);
