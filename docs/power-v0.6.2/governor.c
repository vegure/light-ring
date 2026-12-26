/* Host bridge for thermal screening only. Samples are assumed valid; USB is
 * a known high-current source. Power/current sensor faults are tested in
 * firmware/test/test_core.c. One policy object per sequential simulation. */
#include "lr/app.h"
#include "lr/power.h"

static lr_power_state state;
static lr_usb_state usb;

void reset_model(void)
{
    state = (lr_power_state){0};
    usb = (lr_usb_state){0};
}

int limit_state(float rt1, float rt2, int external, int mv, int duration_ms)
{
    lr_power_limit out = {0};
    lr_charger_pins pins;
    const lr_power_input input = {
        .vbat_valid = true, .vbat_mv = mv, .rt1_valid = true, .rt2_valid = true,
        .rt1_c = rt1, .rt2_c = rt2, .external_power = external, .dt_ms = 100
    };
    for (int t = 0; t < duration_ms; t += 100) {
        lr_power_limit raw = lr_power_update(&state, &input);
        out = lr_supply_update(&usb, &pins, raw, external, false, state.battery_seen,
                               external ? 970 : 0, 0, 100);
    }
    return (int)out.cap_ma + 1000 * out.rilim + 2000 * out.boost_ready;
}

int boost_s(void) { return LR_BOOST_MS / 1000; }
int cooldown_s(void) { return LR_COOLDOWN_MS / 1000; }
int timeout_s(void) { return LR_IDLE_TIMEOUT_MS / 1000; }
