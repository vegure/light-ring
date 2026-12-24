#include "lr/power.h"

#include "lr/ring.h"

#define LOW_EXIT_HOLD_MS 5000
#define CRITICAL_HOLD_MS 2000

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

lr_power_limit lr_power_update(lr_power_state *s, const lr_power_input *in)
{
    lr_power_limit out = {.cap_ma = LR_BUDGET_MAX_MA, .shutdown = false};
    bool first = !s->started;
    s->started = true;

    if (in->vbat_valid) {
        if (in->vbat_mv < LR_VBAT_LOW_MV) {
            s->low_voltage = true;
            s->low_exit_ms = 0;
        } else if (s->low_voltage && in->vbat_mv > LR_VBAT_LOW_EXIT_MV) {
            s->low_exit_ms += in->dt_ms;
            if (s->low_exit_ms >= LOW_EXIT_HOLD_MS) {
                s->low_voltage = false;
            }
        } else {
            s->low_exit_ms = 0;
        }

        if (in->vbat_mv < LR_VBAT_CRITICAL_MV && !in->external_power) {
            s->critical_ms += in->dt_ms;
            /* A flat battery at boot must not light the ring at all. */
            if (first || s->critical_ms >= CRITICAL_HOLD_MS) {
                out.shutdown = true;
            }
        } else {
            s->critical_ms = 0;
        }
    }

    if (in->temp_valid) {
        if (in->temp_c > LR_TEMP_HOT_C) {
            s->hot = true;
        } else if (in->temp_c < LR_TEMP_HOT_EXIT_C) {
            s->hot = false;
        }
        if (in->temp_c > LR_TEMP_OFF_C) {
            s->overheat = true;
        } else if (in->temp_c < LR_TEMP_OFF_EXIT_C) {
            s->overheat = false;
        }
    }

    if (s->low_voltage || s->hot || !in->vbat_valid || !in->temp_valid) {
        out.cap_ma = LR_BUDGET_LOW_MA;
    }
    if (s->overheat || out.shutdown) {
        out.cap_ma = 0;
    }
    return out;
}

lr_cc_level lr_cc_classify(int cc1_mv, int cc2_mv)
{
    int hi = cc1_mv > cc2_mv ? cc1_mv : cc2_mv;
    int lo = cc1_mv > cc2_mv ? cc2_mv : cc1_mv;
    /* A normal source drives one CC pin only, and never above about 2.04 V. */
    if (lo > 200 || hi > 2180) {
        return LR_CC_DEFAULT;
    }
    if (hi > 1230) {
        return LR_CC_3A0;
    }
    return hi > 660 ? LR_CC_1A5 : LR_CC_DEFAULT;
}

lr_charger_pins lr_usb_update(lr_usb_state *s, bool power_good, int cc1_mv, int cc2_mv, uint32_t dt_ms)
{
    if (!power_good || lr_cc_classify(cc1_mv, cc2_mv) == LR_CC_DEFAULT) {
        s->high = false;
        s->stable_ms = 0;
    } else if (!s->high) {
        s->stable_ms += dt_ms;
        s->high = s->stable_ms >= LR_CC_STABLE_MS;
    }
    return s->high ? (lr_charger_pins){.en1 = false, .en2 = true}
                   : (lr_charger_pins){.en1 = true, .en2 = false};
}
