#include "lr/audio.h"

#include <math.h>

/* MAX98357A does not accept 24 kHz LRCLK. Retain continuity between HTTP reads. */
void lr_speaker_frames(int16_t *previous, const int16_t *mono, size_t count, int16_t *stereo)
{
    for (size_t i = 0; i < count; i++) {
        stereo[4 * i] = stereo[4 * i + 1] = (*previous + mono[i]) / 8;
        stereo[4 * i + 2] = stereo[4 * i + 3] = mono[i] / 4;
        *previous = mono[i];
    }
}

/* Smallest span above the floor that counts as full scale, about -50 dBFS. */
#define MIN_SPAN 0.003f

uint8_t lr_mulaw(int32_t pcm)
{
    if (pcm > 32635) pcm = 32635;
    if (pcm < -32635) pcm = -32635;
    unsigned magnitude = (unsigned)(pcm < 0 ? -pcm : pcm) + 132;
    unsigned segment = 0;
    for (unsigned v = magnitude >> 8; v; v >>= 1) {
        segment++;
    }
    unsigned mantissa = (magnitude >> (segment + 3)) & 15;
    return (pcm < 0 ? 0x7f : 0xff) ^ ((segment << 4) | mantissa);
}

uint8_t lr_voice_sample(lr_voice_filter *f, const int32_t samples[4])
{
    /* Symmetric Hamming-windowed 3350 Hz low-pass, Q15, decimate by four. */
    static const int16_t taps[] = {
        -37, -7, 47, 126, 194, 172, -14, -368, -764, -953, -645, 344, 1972, 3920, 5678, 6721,
    };
    for (int i = 0; i < 4; i++) {
        f->history[f->next] = samples[i] >> 16;
        f->next = (f->next + 1) & 31;
    }
    int64_t sum = 0;
    for (unsigned i = 0; i < 16; i++) {
        int32_t pair = f->history[(f->next + i) & 31] + f->history[(f->next + 31 - i) & 31];
        sum += (int64_t)taps[i] * pair;
    }
    /* DC blocker (~82 Hz), 24 dB digital speech gain before companding. */
    int32_t voice = (int32_t)(sum / 2048) - f->dc;
    f->dc += voice / 16;
    return lr_mulaw(voice);
}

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
