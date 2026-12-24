#pragma once

#include "lr/types.h"

/* A play is an init-free render function over shared state; add one by extending lr_plays. */
typedef enum {
    LR_PLAY_AMBIENT,
    LR_PLAY_SOUND,
    LR_PLAY_LEVEL,
    LR_PLAY_SPIN,
    LR_PLAY_COMPASS,
    LR_PLAY_COUNT,
} lr_play_id;

typedef struct {
    uint32_t dt_ms;
    lr_vec3 accel; /* device frame, calibrated, g */
    lr_vec3 gyro;  /* device frame, bias corrected, dps */
    float audio_level;
    float intensity; /* 0..1, from the brightness setting */
    bool shaken;
    bool compass_calibrated;
    bool compass_ready;
    bool compass_disturbed;
    bool external_power;
    float north_deg;
} lr_play_input;

typedef struct {
    uint32_t t_ms;
    float angle;
    float velocity; /* deg/s */
    uint8_t variant;
} lr_play_state;

typedef struct {
    const char *name;
    void (*render)(lr_play_state *s, const lr_play_input *in, lr_rgb frame[LR_LED_COUNT]);
} lr_play;

extern const lr_play lr_plays[LR_PLAY_COUNT];

lr_rgb lr_hsv(float hue_deg, float value);
