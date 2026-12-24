#pragma once

#include "lr/audio.h"
#include "lr/button.h"
#include "lr/effects.h"
#include "lr/magcal.h"
#include "lr/motion.h"
#include "lr/power.h"
#include "lr/types.h"

#define LR_SETTINGS_VERSION 1
#define LR_BRIGHTNESS_LEVELS 3
#define LR_IDLE_TIMEOUT_MS (5 * 60 * 1000)
#define LR_CONFIRM_TIMEOUT_MS 5000

/* Persisted as one blob; bump the version on any layout change. */
typedef struct {
    uint32_t version;
    uint8_t play;
    uint8_t level;
    lr_mag_cal mag;
    lr_accel_cal accel;
} lr_settings;

typedef enum {
    LR_WAKE_COLD,
    LR_WAKE_KEY_FROM_OFF,
    LR_WAKE_KEY_FROM_STANDBY,
    LR_WAKE_MOTION,
} lr_wake;

typedef enum {
    LR_SLEEP_NONE,
    LR_SLEEP_STANDBY, /* key or motion wakes */
    LR_SLEEP_OFF,     /* only the key wakes */
} lr_sleep;

typedef enum {
    LR_MODE_POWER_ON, /* woken by key from off, waiting for the long press */
    LR_MODE_CONFIRM,  /* woken by motion, dim until confirmed */
    LR_MODE_ACTIVE,
    LR_MODE_MAG_ROTATE,
    LR_MODE_MAG_LEDS,
    LR_MODE_ACCEL_CAL,
} lr_mode;

typedef struct {
    uint32_t dt_ms;
    bool key_down;
    lr_vec3 accel; /* device frame, uncalibrated, g */
    lr_vec3 gyro;  /* device frame, raw, dps */
    bool mag_fresh;
    lr_vec3 mag;   /* device frame, raw, uT */
    float audio_level;
    bool speaker_enabled, voice_enabled;
    lr_audio_state audio_state;
    lr_power_limit power;
    bool external_power;
} lr_app_input;

typedef struct {
    lr_rgb frame[LR_LED_COUNT]; /* already current limited */
    lr_sleep sleep;
    bool mic_on;
    lr_audio_action audio;
    bool mag_on;
    bool save; /* settings changed and should be written */
} lr_app_output;

typedef struct {
    lr_settings settings;
    lr_mode mode;
    lr_button button;
    lr_gyro_cal gyro_cal;
    lr_shake shake;
    lr_play_state play_state;
    lr_compass compass;
    lr_mag_fit fit;
    lr_accel_faces faces;
    uint32_t mode_ms;
    uint32_t idle_ms;
    uint32_t face_down_ms;
    bool face_down;
    float ring_ma[LR_RING_COUNT]; /* of the frame currently on the LEDs */
    /* LED compensation measurement */
    int comp_step; /* 0: all off, 1..3: ring lit */
    uint32_t comp_ms;
    int comp_n;
    lr_vec3 comp_sum, comp_base;
    float comp_ma;
    lr_mag_cal pending;
} lr_app;

void lr_settings_default(lr_settings *s);
/* saved may be NULL or stale; defaults are used in that case. */
void lr_app_init(lr_app *app, const lr_settings *saved, lr_wake wake);
void lr_app_step(lr_app *app, const lr_app_input *in, lr_app_output *out);
