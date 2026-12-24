#pragma once

#include "lr/types.h"

#define LR_LED_CHANNEL_MA 12
#define LR_BUDGET_MAX_MA 500
#define LR_BUDGET_DEFAULT_MA 250
#define LR_BUDGET_LOW_MA 100

#define LR_VBAT_LOW_MV 3500
#define LR_VBAT_LOW_EXIT_MV 3600 /* hysteresis: assumption, tune under load */
#define LR_VBAT_CRITICAL_MV 3400
#define LR_TEMP_HOT_C 50.0f      /* unverified threshold */
#define LR_TEMP_HOT_EXIT_C 45.0f
#define LR_TEMP_OFF_C 60.0f      /* second stage is a firmware assumption */
#define LR_TEMP_OFF_EXIT_C 55.0f

/* Estimated current of a frame, rounded up. */
uint32_t lr_frame_current_ma(const lr_rgb frame[LR_LED_COUNT]);
void lr_ring_current_ma(const lr_rgb frame[LR_LED_COUNT], float ma[LR_RING_COUNT]);
/* Scales the frame in place so it never exceeds min(budget_ma, LR_BUDGET_MAX_MA). */
void lr_frame_limit(lr_rgb frame[LR_LED_COUNT], uint32_t budget_ma);

typedef struct {
    bool vbat_valid;
    int vbat_mv;
    bool temp_valid;
    float temp_c;
    bool external_power;
    uint32_t dt_ms;
} lr_power_input;

typedef struct {
    bool started;
    bool low_voltage;
    bool hot;
    bool overheat;
    uint32_t low_exit_ms;
    uint32_t critical_ms;
} lr_power_state;

typedef struct {
    uint32_t cap_ma;
    bool shutdown; /* save state and deep sleep */
} lr_power_limit;

lr_power_limit lr_power_update(lr_power_state *s, const lr_power_input *in);

/* USB input current selection (4.2). */
typedef enum {
    LR_CC_DEFAULT,
    LR_CC_1A5,
    LR_CC_3A0,
} lr_cc_level;

#define LR_CC_STABLE_MS 200

typedef struct {
    bool high;
    uint32_t stable_ms;
} lr_usb_state;

typedef struct {
    bool en1;
    bool en2;
} lr_charger_pins;

lr_cc_level lr_cc_classify(int cc1_mv, int cc2_mv);
/* Returns the BQ24074 EN pins: USB500 by default, RILIM once a >=1.5 A source has been stable. */
lr_charger_pins lr_usb_update(lr_usb_state *s, bool power_good, int cc1_mv, int cc2_mv, uint32_t dt_ms);
