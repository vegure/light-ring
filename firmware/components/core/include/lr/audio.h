#pragma once

#include <stddef.h>
#include <stdint.h>

typedef enum {
    LR_AUDIO_IDLE,
    LR_AUDIO_EFFECT,
    LR_AUDIO_RECORDING,
    LR_AUDIO_WAITING,
    LR_AUDIO_SPEAKING,
    LR_AUDIO_STOPPING,
    LR_AUDIO_FAILED,
} lr_audio_state;

typedef enum {
    LR_AUDIO_NONE,
    LR_AUDIO_MODE,
    LR_AUDIO_LEVEL,
    LR_AUDIO_RECORD,
    LR_AUDIO_SEND,
    LR_AUDIO_CANCEL,
} lr_audio_action;

#define LR_TALK_HOLD_MS 500
#define LR_TALK_MAX_MS 8000
#define LR_TALK_MIN_BYTES 2000
#define LR_TALK_MAX_BYTES (LR_TALK_MAX_MS * 8)
#define LR_REPLY_RATE 24000
#define LR_SPEAKER_RATE (2 * LR_REPLY_RATE)
#define LR_REPLY_MAX_BYTES (20 * LR_REPLY_RATE * 2)

/* ICS-43434, 32 kHz left-justified slots to 8 kHz mono G.711 mu-law. */
typedef struct {
    int16_t history[32];
    unsigned next;
    int32_t dc;
} lr_voice_filter;

uint8_t lr_mulaw(int32_t pcm);
uint8_t lr_voice_sample(lr_voice_filter *filter, const int32_t samples[4]);
/* PCM24k to two 48k I2S frames (L,R,L,R) per input sample, including -12 dB gain. */
void lr_speaker_frames(int16_t *previous, const int16_t *mono, size_t count, int16_t *stereo);

/* RMS of one block with DC removed, relative to full scale. samples are I2S 32-bit slots. */
float lr_audio_rms(const int32_t *samples, size_t count);

typedef struct {
    float floor; /* tracked background noise (also absorbs LED supply ripple) */
    float peak;  /* automatic gain reference */
    float level;
} lr_audio_meter;

/* Returns a display level 0..1. */
float lr_audio_level(lr_audio_meter *m, float rms, uint32_t dt_ms);
