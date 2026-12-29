#pragma once

#include "lr/audio.h"
#include "lr/button.h"
#include "lr/effects.h"
#include "lr/magcal.h"
#include "lr/motion.h"
#include "lr/power.h"
#include "lr/types.h"

#define LR_SETTINGS_VERSION 3
#define LR_MEDIUM_MS 900000u
#define LR_MEDIUM_COOL_MS 60000u
#define LR_BOOST_MS 60000u
#define LR_COOLDOWN_MS 60000u
#define LR_BRIGHTNESS_LEVELS 3
#define LR_IDLE_TIMEOUT_MS (5 * 60 * 1000)
#define LR_CONFIRM_TIMEOUT_MS 5000

/* Persisted as one blob; bump the version on any layout change. */
typedef struct {
    uint32_t version;
    uint8_t play;
    uint8_t level; /* persistent low or medium, never boost */
    uint8_t cooling; /* v2 uses one byte of v1 padding, never resumes a boost */
    uint8_t medium_cooling; /* v3: boot low if a session was in progress or cooling */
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
    uint32_t elapsed_ms; /* wall time for brightness and idle, zero uses dt_ms */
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
    bool boost_started; /* persist the cooling flag before raising the load */
    bool boost_ended;   /* replace the high frame immediately */
    bool medium_started;
    bool medium_ended; /* includes manual reduction */
    bool medium_timeout, medium_thermal; /* automatic causes, may coincide */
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
    bool download_idle; /* cold USB100 only, revoked for the rest of this boot */
    uint32_t boost_ms, cooldown_ms; /* remaining, independent of animations */
    uint32_t medium_ms;      /* remaining allowance for medium and boost combined */
    uint32_t medium_cool_ms; /* verified continuous low/cool time */
    bool medium_cool;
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

static inline uint8_t lr_app_level(const lr_app *app)
{
    return app->boost_ms ? 2 : app->settings.level;
}

/* Observe both startup samples, even before the first application tick. */
static inline void lr_app_observe_pgood(lr_app *app, bool pgood)
{
    if (!pgood) app->download_idle = false;
}

void lr_app_storage_failed(lr_app *app, lr_app_output *out);
void lr_app_end_boost(lr_app *app, lr_app_output *out);
void lr_settings_default(lr_settings *s);
/* saved may be NULL or stale; defaults are used in that case. */
void lr_app_init(lr_app *app, const lr_settings *saved, lr_wake wake);
void lr_app_step(lr_app *app, const lr_app_input *in, lr_app_output *out);
/* First-article scanner runs after the same app and power checks as normal frames. */
void lr_led_test_step(uint32_t *ms, lr_app *app, const lr_app_input *in, lr_app_output *out);
