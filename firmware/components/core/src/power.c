#include "lr/power.h"

#include <math.h>

#include "lr/ring.h"

#define LOW_EXIT_HOLD_MS 5000
#define CRITICAL_HOLD_MS 2000
#define POWER_STABLE_MS 500 /* Qualification window shared by battery, sensor and unplug checks */
#define MAX_POWER_GAP_MS 150 /* 100 ms nominal plus scheduling margin */
#define CC_QUIET_MV 150
#define CC_ENTER_MV 760
#define CC_RELEASE_MV 710

static uint32_t channel_sum(const lr_rgb *px, int count)
{
    uint32_t sum = 0;
    for (int i = 0; i < count; i++) {
        sum += px[i].r + px[i].g + px[i].b;
    }
    return sum;
}

uint32_t lr_frame_current_ma(const lr_rgb frame[LR_LED_COUNT])
{
    return (channel_sum(frame, LR_LED_COUNT) * LR_LED_CHANNEL_MA + 254) / 255;
}

void lr_ring_current_ma(const lr_rgb frame[LR_LED_COUNT], float ma[LR_RING_COUNT])
{
    for (int i = 0; i < LR_RING_COUNT; i++) {
        ma[i] = channel_sum(frame + lr_rings[i].first, lr_rings[i].count) * (float)LR_LED_CHANNEL_MA / 255.0f;
    }
}

void lr_frame_limit(lr_rgb frame[LR_LED_COUNT], uint32_t budget_ma)
{
    if (budget_ma > LR_BUDGET_MAX_MA) {
        budget_ma = LR_BUDGET_MAX_MA;
    }
    uint32_t sum = channel_sum(frame, LR_LED_COUNT);
    uint32_t allowed = budget_ma * 255 / LR_LED_CHANNEL_MA;
    if (sum <= allowed) {
        return;
    }
    /* Truncation keeps the scaled total at or below the budget. */
    for (int i = 0; i < LR_LED_COUNT; i++) {
        frame[i].r = (uint8_t)((uint64_t)frame[i].r * allowed / sum);
        frame[i].g = (uint8_t)((uint64_t)frame[i].g * allowed / sum);
        frame[i].b = (uint8_t)((uint64_t)frame[i].b * allowed / sum);
    }
}

/* Credit only intervals bracketed by two good samples. */
static bool stable(lr_power_hold *hold, bool good, uint32_t dt_ms, uint32_t required_ms)
{
    if (!good || !hold->active || dt_ms > MAX_POWER_GAP_MS) {
        hold->ms = 0;
    } else if (hold->ms < required_ms) {
        hold->ms += dt_ms;
    }
    hold->active = good;
    return hold->ms >= required_ms;
}

static void thermal_trip(lr_power_state *s, const lr_power_input *in)
{
    float t = fmaxf(in->rt1_valid && isfinite(in->rt1_c) ? in->rt1_c : -INFINITY,
                    in->rt2_valid && isfinite(in->rt2_c) ? in->rt2_c : -INFINITY);
    if (t >= LR_BOOST_EXIT_C) s->warm = true;
    if (t >= LR_TEMP_HOT_C) s->hot = s->rilim_blocked = true;
    if (t >= LR_TEMP_DIM_C) s->dim = s->dim_trip = true;
    if (t >= LR_TEMP_OFF_C) s->overheat = true;
    if (t >= LR_TEMP_SHUTDOWN_C) s->thermal_shutdown = true;
    /* A hot plug or a conflicting source sample cannot bypass a trip that
     * started on battery. A mere thermistor fault does not create a session. */
    if (s->rilim_blocked && (in->external_power || in->usb_conflict)) {
        s->usb_heat_lock = true;
    }
}

void lr_power_startup_temperatures(lr_power_state *s, const lr_power_input *first, lr_power_input *second)
{
    /* Latch real heat before merging validity. A single failed conversion by
     * itself still takes the normal fault path, not a minute-long USB lock. */
    thermal_trip(s, first);
    thermal_trip(s, second);
    second->rt1_valid &= first->rt1_valid && isfinite(first->rt1_c) && isfinite(second->rt1_c);
    second->rt2_valid &= first->rt2_valid && isfinite(first->rt2_c) && isfinite(second->rt2_c);
    second->rt1_c = fmaxf(first->rt1_c, second->rt1_c);
    second->rt2_c = fmaxf(first->rt2_c, second->rt2_c);
}

lr_power_limit lr_power_update(lr_power_state *s, const lr_power_input *in)
{
    lr_power_limit out = {.cap_ma = LR_BUDGET_MAX_MA, .shutdown = false};
    bool first = !s->started;
    s->started = true;

    if (in->vbat_valid) {
        if (in->vbat_mv < LR_VBAT_LOW_MV) {
            s->low_voltage = true;
            s->low_exit_ms = 0;
        } else if (s->low_voltage && in->vbat_mv > LR_VBAT_LOW_EXIT_MV && in->dt_ms <= MAX_POWER_GAP_MS) {
            s->low_exit_ms += in->dt_ms;
            if (s->low_exit_ms >= LOW_EXIT_HOLD_MS) {
                s->low_voltage = false;
            }
        } else {
            s->low_exit_ms = 0;
        }
    } else {
        s->low_exit_ms = 0;
    }
    bool fault = !in->vbat_valid || in->vbat_mv < LR_VBAT_CRITICAL_MV;
    if (fault) {
        s->critical = true;
        s->battery_seen = false;
    }
    /* A small rebound after shedding the LEDs must not restart them. */
    if (stable(&s->recovery, in->vbat_valid && in->vbat_mv >= LR_VBAT_LOW_MV, in->dt_ms, POWER_STABLE_MS)) {
        s->critical = false;
    }

    /* A PGOOD dropout can leave an apparently healthy voltage on C19.
     * A cold start already has a settled, double-checked battery reading. */
    bool battery_only = !in->external_power && !in->usb_conflict && !fault;
    if (first && battery_only && !s->usb_heat_lock) {
        s->battery_only = (lr_power_hold){.active = true, .ms = POWER_STABLE_MS};
    }
    bool confirmed = stable(&s->battery_only, battery_only, in->dt_ms, POWER_STABLE_MS);
    if (confirmed && !s->critical) {
        s->battery_seen = true;
    }
    if (s->critical && !in->external_power) {
        s->critical_ms += in->dt_ms;
        if ((first && in->vbat_valid) || s->critical_ms >= CRITICAL_HOLD_MS) {
            out.shutdown = true;
        }
    } else {
        s->critical_ms = 0;
    }

    bool valid = in->rt1_valid && in->rt2_valid && isfinite(in->rt1_c) && isfinite(in->rt2_c);
    /* Charge the preceding interval, including scheduler stalls. A real dim
     * trip is required. Blanking pauses its allowance, never refills it. */
    if (s->dim_trip && !s->overheat) {
        if (in->dt_ms >= LR_THERMAL_DIM_MS - s->dim_ms) {
            s->dim_ms = LR_THERMAL_DIM_MS;
            s->dim_timeout = s->overheat = true;
        } else {
            s->dim_ms += in->dt_ms;
        }
    }
    thermal_trip(s, in);
    out.shutdown |= s->thermal_shutdown;
    if (!valid) {
        /* A missing probe could itself be the hottest point. Require a cool
         * recheck, but do not manufacture a minute-long thermal event. */
        s->sensor_fault = s->hot = s->dim = s->overheat = true;
    }
    if (stable(&s->sensors_good, valid, in->dt_ms, POWER_STABLE_MS)) {
        s->sensor_fault = false;
    }
    float hotter = fmaxf(in->rt1_c, in->rt2_c);
    /* A genuine trip survives unplugging. Each band must earn its own minute,
     * including after a missing sample or a gap in the ADC task. */
    bool cool = valid && hotter < LR_TEMP_HOT_EXIT_C;
    bool dim_ok = valid && hotter < LR_TEMP_DIM_EXIT_C;
    bool off_ok = valid && hotter < LR_TEMP_OFF_EXIT_C;
    if (s->rilim_blocked) {
        off_ok = stable(&s->off_cool, off_ok, in->dt_ms, LR_RILIM_COOL_MS);
        dim_ok = stable(&s->dim_cool, dim_ok, in->dt_ms, LR_RILIM_COOL_MS);
        /* Continue updating every band even if this cable has been locked
         * for hours. One complete cold minute before a new excursion cannot
         * pay for a later trip. No battery-only startup shortcut here. */
        bool cold = stable(&s->rilim_cool, cool, in->dt_ms, LR_RILIM_COOL_MS);
        bool clean_cell = battery_only && !s->critical && !s->low_voltage &&
                          in->vbat_mv >= LR_VBAT_LOW_MV && valid && !s->sensor_fault;
        bool unplugged = stable(&s->unplugged, s->usb_heat_lock && clean_cell,
                                in->dt_ms, POWER_STABLE_MS);
        if (cold && (!s->usb_heat_lock || unplugged)) {
            s->rilim_blocked = s->usb_heat_lock = false;
            s->off_cool = s->dim_cool = s->rilim_cool = s->unplugged = (lr_power_hold){0};
        }
    }
    out.rilim_blocked = s->rilim_blocked;
    if (!s->sensor_fault) {
        if (dim_ok) {
            s->dim = s->dim_trip = s->dim_timeout = false;
            s->dim_ms = 0;
        }
        /* A timed-out dim band cannot immediately relight at 38.5..39 C. */
        if (off_ok && !s->dim_timeout) s->overheat = false;
        if (cool && !s->rilim_blocked) s->hot = false;
        if (valid && hotter < LR_BOOST_START_C) s->warm = false;
    }
    if (s->warm) out.cap_ma = LR_BUDGET_DEFAULT_MA;
    if (s->low_voltage || s->hot) out.cap_ma = LR_BUDGET_LOW_MA;
    if (s->dim) out.cap_ma = LR_THERMAL_DIM_MA;
    out.boost_ready = valid && hotter < LR_BOOST_START_C;
    if (s->overheat || s->critical || (!in->external_power && !confirmed) || s->sensor_fault || out.shutdown) {
        out.cap_ma = 0;
    }
    out.boost_ready &= !in->external_power && out.cap_ma == LR_BUDGET_MAX_MA;
    return out;
}

lr_power_limit lr_source_limit(lr_power_limit power, bool external, bool high, bool battery_seen)
{
    power.rilim = external && high && lr_power_allows_rilim(power);
    if (external) {
        power.boost_ready = false;
        uint32_t battery_cap = power.rilim_blocked ? LR_USB100_HOT_MA : LR_USB100_LED_MA;
        uint32_t ceiling = power.rilim ? LR_USB_LED_MA : (battery_seen ? battery_cap : 0);
        if (power.cap_ma > ceiling) {
            power.cap_ma = ceiling;
        }
    }
    return power;
}

static lr_cc_level classify(int cc1_mv, int cc2_mv, int threshold)
{
    if (cc1_mv < 0 || cc2_mv < 0) {
        return LR_CC_INVALID;
    }
    int hi = cc1_mv > cc2_mv ? cc1_mv : cc2_mv;
    int lo = cc1_mv > cc2_mv ? cc2_mv : cc1_mv;
    /* 612 mV default maximum + divider tolerance + 2 x ADC error leaves
     * margin to both thresholds. Reject two active pins and excessive voltage. */
    if (lo > CC_QUIET_MV || hi > 2100) {
        return LR_CC_INVALID;
    }
    if (hi >= 1300) {
        return LR_CC_3A0;
    }
    return hi >= threshold ? LR_CC_1A5 : LR_CC_DEFAULT;
}

lr_cc_level lr_cc_classify(int cc1_mv, int cc2_mv)
{
    return classify(cc1_mv, cc2_mv, CC_ENTER_MV);
}

lr_charger_pins lr_usb_update(lr_usb_state *s, bool power_good, int cc1_mv, int cc2_mv, uint32_t dt_ms)
{
    lr_cc_level level = classify(cc1_mv, cc2_mv, s->high ? CC_RELEASE_MV : CC_ENTER_MV);
    bool cc2 = cc2_mv > cc1_mv;
    if (!power_good || level == LR_CC_DEFAULT || level == LR_CC_INVALID) {
        *s = (lr_usb_state){0};
    } else if (s->level != level || s->cc2 != cc2 || dt_ms > 100) {
        /* Never credit elapsed time before the first matching sample. */
        *s = (lr_usb_state){.cc2 = cc2, .level = level};
    } else if (!s->high) {
        s->stable_ms += dt_ms;
        s->high = s->stable_ms >= LR_CC_STABLE_MS;
    }
    return (lr_charger_pins){.en1 = false, .en2 = s->high};
}

bool lr_usb_present(bool pgood, bool charging, int cc1_mv, int cc2_mv)
{
    return pgood || charging || cc1_mv < 0 || cc2_mv < 0 ||
           cc1_mv > CC_QUIET_MV || cc2_mv > CC_QUIET_MV;
}

lr_power_limit lr_supply_update(lr_usb_state *usb, lr_charger_pins *charger, lr_power_limit raw,
                                bool pgood, bool charging, bool battery_seen, int cc1_mv, int cc2_mv,
                                uint32_t elapsed_ms)
{
    bool possible_usb = lr_usb_present(pgood, charging, cc1_mv, cc2_mv);
    *charger = lr_usb_update(usb, pgood && lr_power_allows_rilim(raw), cc1_mv, cc2_mv, elapsed_ms);
    lr_power_limit power = lr_source_limit(raw, possible_usb, usb->high, battery_seen);
    if ((!pgood && possible_usb) || cc1_mv < 0 || cc2_mv < 0) {
        power.cap_ma = 0;
    }
    return power;
}
