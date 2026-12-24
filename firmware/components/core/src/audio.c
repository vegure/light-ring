#include "lr/audio.h"

#include <math.h>

/* Smallest span above the floor that counts as full scale, about -50 dBFS. */
#define MIN_SPAN 0.003f

float lr_audio_rms(const int32_t *samples, size_t count)
{
    if (count == 0) {
        return 0;
    }
    double mean = 0;
    for (size_t i = 0; i < count; i++) {
        mean += samples[i];
    }
    mean /= count;
    double sum = 0;
    for (size_t i = 0; i < count; i++) {
        double d = samples[i] - mean;
        sum += d * d;
    }
    return (float)(sqrt(sum / count) / 2147483648.0);
}

float lr_audio_level(lr_audio_meter *m, float rms, uint32_t dt_ms)
{
    float dt = dt_ms / 1000.0f;
    if (m->floor <= 0 || rms < m->floor) {
        m->floor = rms;
    } else {
        m->floor += (rms - m->floor) * fminf(1.0f, dt / 10.0f);
    }
    float signal = fmaxf(0, rms - m->floor * 1.5f);
    m->peak = fmaxf(MIN_SPAN, fmaxf(signal, m->peak * (1.0f - fminf(1.0f, dt / 3.0f))));
    float target = fminf(1.0f, signal / m->peak);
    /* fast attack, slow release */
    float tau = target > m->level ? 0.02f : 0.2f;
    m->level += (target - m->level) * fminf(1.0f, dt / tau);
    return m->level;
}
