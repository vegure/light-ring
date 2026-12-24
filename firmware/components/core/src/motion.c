#include "lr/motion.h"

#include <math.h>

#include "lr/ring.h"

#define GYRO_STILL_SPREAD_DPS 1.5f
#define GYRO_MAX_BIAS_DPS 10.0f
#define GYRO_STILL_MS 1000

lr_vec3 lr_imu_to_device(lr_vec3 c)
{
    return lr_v3(-c.x, c.y, -c.z);
}

lr_vec3 lr_mag_to_device(lr_vec3 c)
{
    return lr_v3(c.y, c.x, -c.z);
}

lr_vec3 lr_gyro_apply(lr_gyro_cal *c, lr_vec3 raw, uint32_t dt_ms)
{
    if (c->count == 0) {
        c->min = c->max = raw;
        c->sum = lr_v3(0, 0, 0);
        c->ms = 0;
    }
    c->min = lr_v3(fminf(c->min.x, raw.x), fminf(c->min.y, raw.y), fminf(c->min.z, raw.z));
    c->max = lr_v3(fmaxf(c->max.x, raw.x), fmaxf(c->max.y, raw.y), fmaxf(c->max.z, raw.z));
    c->sum = lr_v3_add(c->sum, raw);
    c->count++;
    c->ms += dt_ms;

    lr_vec3 spread = lr_v3_sub(c->max, c->min);
    if (spread.x > GYRO_STILL_SPREAD_DPS || spread.y > GYRO_STILL_SPREAD_DPS || spread.z > GYRO_STILL_SPREAD_DPS) {
        c->count = 0;
    } else if (c->ms >= GYRO_STILL_MS) {
        lr_vec3 mean = lr_v3_scale(c->sum, 1.0f / c->count);
        /* A large steady rate is a smooth rotation, not a bias. */
        if (fabsf(mean.x) < GYRO_MAX_BIAS_DPS && fabsf(mean.y) < GYRO_MAX_BIAS_DPS &&
            fabsf(mean.z) < GYRO_MAX_BIAS_DPS) {
            c->bias = mean;
        }
        c->count = 0;
    }
    return lr_v3_sub(raw, c->bias);
}

void lr_accel_cal_identity(lr_accel_cal *c)
{
    c->offset = lr_v3(0, 0, 0);
    c->scale = lr_v3(1, 1, 1);
}

lr_vec3 lr_accel_apply(const lr_accel_cal *c, lr_vec3 raw)
{
    lr_vec3 v = lr_v3_sub(raw, c->offset);
    return lr_v3(v.x * c->scale.x, v.y * c->scale.y, v.z * c->scale.z);
}

bool lr_accel_faces_update(lr_accel_faces *f, lr_vec3 raw, uint32_t dt_ms, lr_accel_cal *out)
{
    lr_vec3 d = lr_v3_sub(raw, f->last);
    if (lr_v3_dot(d, d) > 0.03f * 0.03f) {
        f->last = raw;
        f->still_ms = 0;
        return false;
    }
    f->still_ms += dt_ms;
    if (f->still_ms < 700) {
        return false;
    }

    const float v[3] = {raw.x, raw.y, raw.z};
    int axis = 0;
    for (int i = 1; i < 3; i++) {
        if (fabsf(v[i]) > fabsf(v[axis])) {
            axis = i;
        }
    }
    float other = sqrtf(fmaxf(0, lr_v3_dot(raw, raw) - v[axis] * v[axis]));
    if (fabsf(v[axis]) < 0.85f || other > 0.25f) {
        return false;
    }
    int face = axis * 2 + (v[axis] < 0);
    f->value[face] = v[axis];
    f->done |= 1u << face;
    if (f->done != LR_ACCEL_ALL_FACES) {
        return false;
    }

    float offset[3], scale[3];
    for (int i = 0; i < 3; i++) {
        offset[i] = (f->value[2 * i] + f->value[2 * i + 1]) / 2;
        scale[i] = 2.0f / (f->value[2 * i] - f->value[2 * i + 1]);
    }
    out->offset = lr_v3(offset[0], offset[1], offset[2]);
    out->scale = lr_v3(scale[0], scale[1], scale[2]);
    return true;
}

float lr_downhill_angle(lr_vec3 accel, float *strength)
{
    float n = sqrtf(lr_v3_dot(accel, accel));
    if (n < 0.1f) {
        *strength = 0;
        return 0;
    }
    /* The accelerometer points up at rest, so downhill is the opposite of its in-plane part. */
    *strength = fminf(1.0f, sqrtf(accel.x * accel.x + accel.y * accel.y) / n);
    return lr_wrap360(atan2f(-accel.y, -accel.x) * 180.0f / LR_PI);
}

bool lr_shake_update(lr_shake *s, lr_vec3 accel, uint32_t dt_ms)
{
    float n = sqrtf(lr_v3_dot(accel, accel));
    if (s->peaks) {
        s->window_ms += dt_ms;
        if (s->window_ms > 1000) {
            s->peaks = 0;
        }
    }
    if (!s->above && n > 2.0f) {
        s->above = true;
        if (s->peaks == 0) {
            s->window_ms = 0;
        }
        if (++s->peaks >= 3) {
            s->peaks = 0;
            return true;
        }
    } else if (n < 1.4f) {
        s->above = false;
    }
    return false;
}
