#include "lr/magcal.h"

#include <math.h>
#include <string.h>

#include "lr/ring.h"

#define MIN_SPACING_UT 4.0f
#define MIN_SAMPLES 100
#define MIN_BINS 18

void lr_mag_cal_identity(lr_mag_cal *c)
{
    memset(c, 0, sizeof(*c));
    c->soft[0] = c->soft[4] = c->soft[8] = 1;
    c->ref_dip_deg = NAN;
}

void lr_mag_fit_reset(lr_mag_fit *f)
{
    f->count = 0;
    f->coverage = 0;
}

static int direction_bin(lr_vec3 v)
{
    float n = sqrtf(lr_v3_dot(v, v));
    if (n < 5.0f) {
        return -1;
    }
    float az = lr_wrap360(atan2f(v.y, v.x) * 180.0f / LR_PI);
    float z = v.z / n;
    int band = z > 0.35f ? 0 : (z < -0.35f ? 2 : 1);
    return band * 8 + ((int)(az / 45.0f)) % 8;
}

void lr_mag_fit_add(lr_mag_fit *f, lr_vec3 raw)
{
    if (f->count > 0) {
        lr_vec3 d = lr_v3_sub(raw, f->sample[f->count - 1]);
        if (lr_v3_dot(d, d) < MIN_SPACING_UT * MIN_SPACING_UT) {
            return;
        }
    }
    if (f->count == 0) {
        f->min = f->max = raw;
    }
    if (f->count == LR_MAG_SAMPLES) {
        memmove(f->sample, f->sample + 1, (LR_MAG_SAMPLES - 1) * sizeof(f->sample[0]));
        f->count--;
    }
    f->sample[f->count++] = raw;
    f->min = lr_v3(fminf(f->min.x, raw.x), fminf(f->min.y, raw.y), fminf(f->min.z, raw.z));
    f->max = lr_v3(fmaxf(f->max.x, raw.x), fmaxf(f->max.y, raw.y), fmaxf(f->max.z, raw.z));

    /* The centre estimate moves while the min/max box grows, so recompute every bin. */
    lr_vec3 centre = lr_v3_scale(lr_v3_add(f->min, f->max), 0.5f);
    f->coverage = 0;
    for (int i = 0; i < f->count; i++) {
        int bin = direction_bin(lr_v3_sub(f->sample[i], centre));
        if (bin >= 0) {
            f->coverage |= 1u << bin;
        }
    }
}

bool lr_mag_fit_ready(const lr_mag_fit *f)
{
    return f->count >= MIN_SAMPLES && __builtin_popcount(f->coverage) >= MIN_BINS;
}

static bool solve9(double m[9][10])
{
    for (int col = 0; col < 9; col++) {
        int pivot = col;
        for (int r = col + 1; r < 9; r++) {
            if (fabs(m[r][col]) > fabs(m[pivot][col])) {
                pivot = r;
            }
        }
        if (fabs(m[pivot][col]) < 1e-9) {
            return false;
        }
        for (int k = 0; k < 10; k++) {
            double t = m[col][k];
            m[col][k] = m[pivot][k];
            m[pivot][k] = t;
        }
        for (int r = 0; r < 9; r++) {
            if (r == col) {
                continue;
            }
            double factor = m[r][col] / m[col][col];
            for (int k = col; k < 10; k++) {
                m[r][k] -= factor * m[col][k];
            }
        }
    }
    for (int i = 0; i < 9; i++) {
        m[i][9] /= m[i][i];
    }
    return true;
}

/* Jacobi eigen decomposition of a symmetric 3x3 matrix; a ends up diagonal. */
static void eigen3(double a[3][3], double v[3][3])
{
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            v[i][j] = i == j;
        }
    }
    for (int sweep = 0; sweep < 30; sweep++) {
        for (int p = 0; p < 2; p++) {
            for (int q = p + 1; q < 3; q++) {
                if (fabs(a[p][q]) < 1e-15) {
                    continue;
                }
                double theta = 0.5 * atan2(2 * a[p][q], a[q][q] - a[p][p]);
                double c = cos(theta), s = sin(theta);
                for (int k = 0; k < 3; k++) {
                    double akp = a[k][p], akq = a[k][q];
                    a[k][p] = c * akp - s * akq;
                    a[k][q] = s * akp + c * akq;
                }
                for (int k = 0; k < 3; k++) {
                    double apk = a[p][k], aqk = a[q][k];
                    a[p][k] = c * apk - s * aqk;
                    a[q][k] = s * apk + c * aqk;
                    double vkp = v[k][p], vkq = v[k][q];
                    v[k][p] = c * vkp - s * vkq;
                    v[k][q] = s * vkp + c * vkq;
                }
            }
        }
    }
}

bool lr_mag_fit_solve(const lr_mag_fit *f, lr_mag_cal *out)
{
    if (!lr_mag_fit_ready(f)) {
        return false;
    }
    const double unit = 50.0; /* conditioning */
    lr_vec3 mid = lr_v3_scale(lr_v3_add(f->min, f->max), 0.5f);

    /* Least squares for x'Ax + 2b'x = 1, with the origin moved inside the ellipsoid. */
    double m[9][10] = {{0}};
    for (int i = 0; i < f->count; i++) {
        lr_vec3 p = lr_v3_sub(f->sample[i], mid);
        double x = p.x / unit, y = p.y / unit, z = p.z / unit;
        double row[9] = {x * x, y * y, z * z, 2 * x * y, 2 * x * z, 2 * y * z, 2 * x, 2 * y, 2 * z};
        for (int r = 0; r < 9; r++) {
            for (int c = 0; c < 9; c++) {
                m[r][c] += row[r] * row[c];
            }
            m[r][9] += row[r];
        }
    }
    if (!solve9(m)) {
        return false;
    }

    double a[3][3] = {
        {m[0][9], m[3][9], m[4][9]},
        {m[3][9], m[1][9], m[5][9]},
        {m[4][9], m[5][9], m[2][9]},
    };
    double b[3] = {m[6][9], m[7][9], m[8][9]};
    double e[3][3], v[3][3];
    memcpy(e, a, sizeof(e));
    eigen3(e, v);
    if (e[0][0] <= 0 || e[1][1] <= 0 || e[2][2] <= 0) {
        return false;
    }

    /* centre = -A^-1 b using the eigen decomposition of A */
    double centre[3] = {0};
    for (int k = 0; k < 3; k++) {
        double proj = v[0][k] * b[0] + v[1][k] * b[1] + v[2][k] * b[2];
        for (int i = 0; i < 3; i++) {
            centre[i] -= v[i][k] * proj / e[k][k];
        }
    }
    double r = 1;
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            r += centre[i] * a[i][j] * centre[j];
        }
    }
    if (r <= 0) {
        return false;
    }

    double lambda[3], min_l = 1e30, max_l = 0;
    for (int k = 0; k < 3; k++) {
        lambda[k] = e[k][k] / r;
        min_l = fmin(min_l, lambda[k]);
        max_l = fmax(max_l, lambda[k]);
    }
    double radius = pow(lambda[0] * lambda[1] * lambda[2], -1.0 / 6.0);
    double field = radius * unit;
    if (max_l / min_l > 4.0 || field < 20 || field > 100) {
        return false;
    }

    lr_mag_cal cal;
    lr_mag_cal_identity(&cal);
    cal.offset = lr_v3(mid.x + (float)(centre[0] * unit), mid.y + (float)(centre[1] * unit),
                       mid.z + (float)(centre[2] * unit));
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            double w = 0;
            for (int k = 0; k < 3; k++) {
                w += v[i][k] * sqrt(lambda[k]) * v[j][k];
            }
            cal.soft[i * 3 + j] = (float)(w * radius);
        }
    }
    cal.ref_field = (float)field;

    float none[LR_RING_COUNT] = {0};
    double err = 0;
    for (int i = 0; i < f->count; i++) {
        lr_vec3 q = lr_mag_apply(&cal, f->sample[i], none);
        double d = sqrtf(lr_v3_dot(q, q)) / field - 1;
        err += d * d;
    }
    if (sqrt(err / f->count) > 0.08) {
        return false;
    }
    cal.valid = true;
    *out = cal;
    return true;
}

lr_vec3 lr_mag_apply(const lr_mag_cal *c, lr_vec3 raw, const float ring_ma[LR_RING_COUNT])
{
    for (int i = 0; i < LR_RING_COUNT; i++) {
        raw = lr_v3_sub(raw, lr_v3_scale(c->led_per_ma[i], ring_ma[i]));
    }
    lr_vec3 p = lr_v3_sub(raw, c->offset);
    const float *w = c->soft;
    return lr_v3(w[0] * p.x + w[1] * p.y + w[2] * p.z,
                 w[3] * p.x + w[4] * p.y + w[5] * p.z,
                 w[6] * p.x + w[7] * p.y + w[8] * p.z);
}

float lr_mag_dip_deg(lr_vec3 accel, lr_vec3 mag)
{
    float n = sqrtf(lr_v3_dot(accel, accel) * lr_v3_dot(mag, mag));
    if (n <= 0) {
        return 0;
    }
    float s = fmaxf(-1, fminf(1, lr_v3_dot(accel, mag) / n));
    return asinf(s) * 180.0f / LR_PI;
}

void lr_compass_update(lr_compass *s, const lr_mag_cal *c, lr_vec3 accel, lr_vec3 gyro, lr_vec3 mag,
                       uint32_t dt_ms)
{
    float an = sqrtf(lr_v3_dot(accel, accel));
    if (an < 0.3f) {
        return;
    }
    lr_vec3 up = lr_v3_scale(accel, 1.0f / an);
    float dt = dt_ms / 1000.0f;

    s->disturbed = false;
    if (c->valid) {
        float field = sqrtf(lr_v3_dot(mag, mag));
        s->disturbed = fabsf(field - c->ref_field) > 0.2f * c->ref_field;
        /* Dip is only meaningful when the accelerometer reads gravity alone. */
        if (!isnan(c->ref_dip_deg) && fabsf(an - 1.0f) < 0.1f) {
            s->disturbed |= fabsf(lr_mag_dip_deg(accel, mag) - c->ref_dip_deg) > 15.0f;
        }
    }

    /* Turning the device counterclockwise makes north move clockwise on the disc. */
    s->north_deg = lr_wrap360(s->north_deg - lr_v3_dot(gyro, up) * dt);

    lr_vec3 h = lr_v3_sub(mag, lr_v3_scale(up, lr_v3_dot(mag, up)));
    if (s->disturbed || h.x * h.x + h.y * h.y < 1.0f) {
        return;
    }
    float measured = lr_wrap360(atan2f(h.y, h.x) * 180.0f / LR_PI);
    if (!s->initialised) {
        s->north_deg = measured;
        s->initialised = true;
        return;
    }
    float k = fminf(1.0f, dt / 0.5f);
    s->north_deg = lr_wrap360(s->north_deg + k * lr_angle_diff(measured, s->north_deg));
}
