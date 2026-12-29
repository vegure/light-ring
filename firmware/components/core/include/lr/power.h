#pragma once

#include "lr/types.h"

#define LR_LED_CHANNEL_MA 12
#define LR_BUDGET_MAX_MA 500
#define LR_BUDGET_DEFAULT_MA 250
#define LR_BUDGET_LOW_MA 100

#define LR_USB100_LED_MA 30 /* only if a healthy battery was observed before plug-in */
#define LR_USB_LED_MA 100
#define LR_USB100_HOT_MA 15 /* confirmed cell during a thermally locked cable session */
#define LR_VBAT_LOW_MV 3650
#define LR_VBAT_LOW_EXIT_MV 3750 /* hysteresis: assumption, tune under load */
#define LR_VBAT_CRITICAL_MV 3550
/* Provisional limits on the warmer of RT1 and RT2, to validate on closed units. */
#define LR_BOOST_START_C 39.0f /* only below this temperature */
#define LR_BOOST_EXIT_C 39.5f
#define LR_TEMP_HOT_C 40.0f
#define LR_TEMP_HOT_EXIT_C 38.0f
#define LR_TEMP_DIM_C 40.5f
#define LR_TEMP_DIM_EXIT_C 38.5f
#define LR_TEMP_OFF_C 41.0f
#define LR_TEMP_OFF_EXIT_C 39.0f
#define LR_TEMP_SHUTDOWN_C 45.0f
#define LR_THERMAL_DIM_MA 30
#define LR_THERMAL_DIM_MS 180000u
#define LR_RILIM_COOL_MS 60000u

/* Estimated current of a frame, rounded up. */
uint32_t lr_frame_current_ma(const lr_rgb frame[LR_LED_COUNT]);
void lr_ring_current_ma(const lr_rgb frame[LR_LED_COUNT], float ma[LR_RING_COUNT]);
/* Scales the frame in place so it never exceeds min(budget_ma, LR_BUDGET_MAX_MA). */
void lr_frame_limit(lr_rgb frame[LR_LED_COUNT], uint32_t budget_ma);

typedef struct {
    bool vbat_valid;
    int vbat_mv;
    bool rt1_valid, rt2_valid;
    float rt1_c, rt2_c;
    bool external_power; /* asserted PGOOD, the only evidence that defers critical shutdown */
    bool usb_conflict;   /* no PGOOD but charging, active CC or unreadable CC */
    uint32_t dt_ms;      /* true time between samples, not the animation delta */
} lr_power_input;

typedef struct {
    bool active;
    uint32_t ms;
} lr_power_hold;

typedef struct {
    bool started;
    bool battery_seen; /* USB alone can put voltage on BAT, even with the cell absent */
    bool critical;
    bool low_voltage;
    bool warm, hot, dim, overheat;
    bool dim_trip, dim_timeout; /* observed heat only, never a missing sample */
    uint32_t dim_ms; /* elapsed since dim trip, excluding thermally blanked intervals */
    bool thermal_shutdown; /* latched through the current run */
    bool sensor_fault;
    bool rilim_blocked; /* thermal lock, includes the cable-session latch */
    bool usb_heat_lock; /* require both a proven unplug and a cool interval */
    lr_power_hold unplugged;
    lr_power_hold rilim_cool, dim_cool, off_cool;
    lr_power_hold sensors_good;
    lr_power_hold battery_only;
    lr_power_hold recovery;
    uint32_t low_exit_ms;
    uint32_t critical_ms;
} lr_power_state;

/* Keep only genuine thermal trips across deep sleep. Do not reuse old
 * cooldown time, ADC samples, cell qualification or charger state. */
typedef struct {
    bool hot, dim, overheat, dim_trip, dim_timeout, usb_heat_lock;
    uint32_t dim_ms;
} lr_thermal_memory;

static inline lr_thermal_memory lr_power_suspend(const lr_power_state *s)
{
    if (!s->rilim_blocked) return (lr_thermal_memory){0};
    return (lr_thermal_memory){
        .hot = true, .dim = s->dim, .overheat = s->overheat, .dim_trip = s->dim_trip,
        .dim_timeout = s->dim_timeout, .dim_ms = s->dim_ms, .usb_heat_lock = s->usb_heat_lock,
    };
}

static inline void lr_power_resume(lr_power_state *s, lr_thermal_memory saved)
{
    if (saved.hot) {
        s->warm = s->hot = s->rilim_blocked = true;
        s->dim = saved.dim;
        s->overheat = saved.overheat;
        s->dim_trip = saved.dim_trip;
        s->dim_timeout = saved.dim_timeout;
        s->dim_ms = saved.dim_ms;
        s->usb_heat_lock = saved.usb_heat_lock;
    }
}

typedef struct {
    uint32_t cap_ma;
    bool shutdown; /* save state and deep sleep */
    bool boost_ready; /* only for a new boost, separate from sustaining it */
    bool rilim;       /* verified external high-current source */
    bool rilim_blocked; /* thermal lock on USB and on medium/boost */
} lr_power_limit;

/* Consult the un-clamped battery/thermal limit before selecting the input mode. */
static inline bool lr_power_allows_rilim(lr_power_limit raw)
{
    return !raw.shutdown && !raw.rilim_blocked && raw.cap_ma > LR_BUDGET_LOW_MA;
}

/* Normal USB RILIM deliberately has the same LED ceiling as a derated battery.
 * Only the former may drive audio and the production lamp test. */
static inline bool lr_power_allows_audio(lr_power_limit power)
{
    return !power.shutdown && (power.cap_ma > LR_BUDGET_LOW_MA ||
                               (power.rilim && power.cap_ma == LR_USB_LED_MA));
}

/* Shed the old frame once. Later ticks may light a fresh, reduced frame. */
static inline bool lr_power_shed_load(lr_power_limit power, uint32_t previous_cap_ma, bool lost_rilim)
{
    return lost_rilim || power.cap_ma < previous_cap_ma || power.shutdown;
}

/* Keep valid trips from either startup sample even if its partner failed. */
void lr_power_startup_temperatures(lr_power_state *s, const lr_power_input *first, lr_power_input *second);
lr_power_limit lr_power_update(lr_power_state *s, const lr_power_input *in);
/* Apply on every loop tick, including the tick that loses a CC advertisement. */
lr_power_limit lr_source_limit(lr_power_limit power, bool external, bool high, bool battery_seen);

/* USB input current selection (4.2). */
typedef enum {
    LR_CC_DEFAULT,
    LR_CC_1A5,
    LR_CC_3A0,
    LR_CC_INVALID,
} lr_cc_level;

#define LR_CC_STABLE_MS 200

typedef struct {
    bool high;
    bool cc2;
    lr_cc_level level;
    uint32_t stable_ms;
} lr_usb_state;

typedef struct {
    bool en1;
    bool en2;
} lr_charger_pins;

/* Inputs are connector mV after divider correction. A failed conversion is negative. */
lr_cc_level lr_cc_classify(int cc1_mv, int cc2_mv);
/* BQ24074: USB100 by default, RILIM only after a stable >=1.5 A advertisement. */
lr_charger_pins lr_usb_update(lr_usb_state *s, bool power_good, int cc1_mv, int cc2_mv, uint32_t dt_ms);

/* Either open-drain status or an active/unknown CC pin vetoes battery-only mode. */
bool lr_usb_present(bool pgood, bool charging, int cc1_mv, int cc2_mv);

/* Feed raw power and CC samples together so that selected input and output
 * limits always agree. CC ADC failures blank even a battery-backed USB100. */
lr_power_limit lr_supply_update(lr_usb_state *usb, lr_charger_pins *charger, lr_power_limit raw,
                                bool pgood, bool charging, bool battery_seen, int cc1_mv, int cc2_mv,
                                uint32_t elapsed_ms);
