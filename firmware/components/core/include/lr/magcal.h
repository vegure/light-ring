#pragma once

#include "lr/types.h"

/* All fields in microtesla, device frame. */
typedef struct {
    bool valid;
    lr_vec3 offset;                    /* hard iron */
    float soft[9];                     /* soft iron, row major */
    float ref_field;                   /* |B| after correction */
    float ref_dip_deg;                 /* NAN until measured */
    lr_vec3 led_per_ma[LR_RING_COUNT]; /* field added by each ring per mA */
} lr_mag_cal;

#define LR_MAG_SAMPLES 400
#define LR_MAG_BINS 24

typedef struct {
    lr_vec3 sample[LR_MAG_SAMPLES];
    int count;
    lr_vec3 min, max;
    uint32_t coverage; /* bit per direction bin */
} lr_mag_fit;

void lr_mag_cal_identity(lr_mag_cal *c);
void lr_mag_fit_reset(lr_mag_fit *f);
/* Keeps a sample only if it differs enough from the previous one. */
void lr_mag_fit_add(lr_mag_fit *f, lr_vec3 raw);
bool lr_mag_fit_ready(const lr_mag_fit *f);
/* Ellipsoid fit. Leaves out untouched and returns false if the data is unusable. */
bool lr_mag_fit_solve(const lr_mag_fit *f, lr_mag_cal *out);

lr_vec3 lr_mag_apply(const lr_mag_cal *c, lr_vec3 raw, const float ring_ma[LR_RING_COUNT]);

typedef struct {
    bool initialised;
    float north_deg; /* disc angle pointing to magnetic north */
    bool disturbed;
} lr_compass;

/* accel points up at rest (g), gyro is bias corrected (dps), mag is calibrated. */
void lr_compass_update(lr_compass *s, const lr_mag_cal *c, lr_vec3 accel, lr_vec3 gyro, lr_vec3 mag,
                       uint32_t dt_ms);
/* Angle between the field and the horizontal plane, positive when the field points upwards. */
float lr_mag_dip_deg(lr_vec3 accel, lr_vec3 mag);
