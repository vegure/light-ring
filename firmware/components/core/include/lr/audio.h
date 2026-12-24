#pragma once

#include <stddef.h>
#include <stdint.h>

/* RMS of one block with DC removed, relative to full scale. samples are I2S 32-bit slots. */
float lr_audio_rms(const int32_t *samples, size_t count);

typedef struct {
    float floor; /* tracked background noise (also absorbs LED supply ripple) */
    float peak;  /* automatic gain reference */
    float level;
} lr_audio_meter;

/* Returns a display level 0..1. */
float lr_audio_level(lr_audio_meter *m, float rms, uint32_t dt_ms);
