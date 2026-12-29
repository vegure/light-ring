#ifdef NDEBUG
#error "Run the host checks with assertions enabled"
#endif

#include "lr/power.h"
#include "lr/sense.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

static int derive(int calibrated_adc_mv)
{
    /* Use the BOM values in ohms and round half up without floating-point error. */
    const int upper_ohms = 249000, lower_ohms = 100000;
    if (calibrated_adc_mv < 0 || calibrated_adc_mv > 1600)
        return -1;
    const int64_t product = (int64_t)(upper_ohms + lower_ohms) * calibrated_adc_mv;
    return (int)((product + lower_ohms / 2) / lower_ohms);
}

static lr_power_limit sample(lr_power_state *s, int calibrated_adc_mv, int pgood, unsigned dt)
{
    const int mv = lr_vbat_from_adc_mv(calibrated_adc_mv);
    lr_power_input in = {.vbat_valid = lr_vbat_plausible(mv),
                         .vbat_mv = mv,
                         .rt1_valid = 1,
                         .rt2_valid = 1,
                         .rt1_c = 25,
                         .rt2_c = 25,
                         .dt_ms = dt,
                         .external_power = pgood};
    return lr_power_update(s, &in);
}
int main(void)
{
    int valid_low = -1, valid_high = -1, crit = -1, low = -1, exit_low = -1;
    unsigned checks = 0;
    for (int a = -1; a <= 1601; a++) {
        int mv = derive(a);
        bool ok = mv > 2000 && mv < 4600;
        assert(lr_vbat_from_adc_mv(a) == mv);
        assert(lr_vbat_plausible(mv) == ok);
        if (ok) {
            valid_high = a;
            if (valid_low < 0)
                valid_low = a;
            if (mv >= 3550 && crit < 0)
                crit = a;
            if (mv >= 3650 && low < 0)
                low = a;
            if (mv > 3750 && exit_low < 0)
                exit_low = a;
        }
        for (int usb = 0; usb < 2; usb++) {
            lr_power_state st = {0};
            lr_power_limit power = sample(&st, a, usb, 0);
            assert(st.critical == (!ok || mv < 3550));
            assert(st.low_voltage == (ok && mv < 3650));
            assert(power.shutdown == (!usb && ok && mv < 3550));
            assert(power.cap_ma == (!ok || mv < 3550 ? 0u : mv < 3650 ? 100u : 500u));
            assert(lr_power_allows_rilim(power) == (ok && mv >= 3650));
            if (usb) {
                lr_usb_state src = {0};
                lr_charger_pins pins = {0};
                for (int i = 0; i <= 2; i++) {
                    lr_power_limit ext =
                        lr_supply_update(&src, &pins, power, 1, 1, 0, 850, 0, i ? 100 : 0);
                    bool high = (ok && mv >= 3650 && i == 2);
                    assert(!pins.en1 && pins.en2 == high && ext.rilim == high);
                    assert(ext.cap_ma == (high ? 100u : 0u));
                }
            }
            checks++;
        }
    }
    printf("ADC inputs -1..1601 mV validated, including 1601 calibrated in-range values, %u "
           "power states correct.\n",
           checks);
    printf("VBAT plausible at pin %d..%d mV, reconstructed %d..%d mV.\n", valid_low, valid_high,
           derive(valid_low), derive(valid_high));
    printf("First pin mV at >=3550 = %d -> %d (previous %d). >=3650 = %d -> %d (previous %d). "
           ">3750 = %d -> %d (previous %d).\n",
           crit, derive(crit), derive(crit - 1), low, derive(low), derive(low - 1), exit_low,
           derive(exit_low), derive(exit_low - 1));
    lr_power_state s = {0};
    assert(sample(&s, 1100, 0, 0).cap_ma == 500);
    assert(sample(&s, crit - 1, 0, 100).cap_ma == 0 && s.critical && s.low_voltage);
    for (int i = 0; i < 5; i++)
        assert(sample(&s, low, 0, 100).cap_ma == 0);
    assert(sample(&s, low, 0, 100).cap_ma == 100 && !s.critical);
    for (int i = 0; i < 51; i++)
        assert(sample(&s, exit_low - 1, 0, 100).cap_ma == 100);
    for (int i = 0; i < 49; i++)
        assert(sample(&s, exit_low, 0, 100).cap_ma == 100);
    assert(sample(&s, exit_low, 0, 100).cap_ma == 500);
    s = (lr_power_state){0};
    assert(sample(&s, 1100, 0, 0).cap_ma == 500);
    for (int i = 0; i < 19; i++)
        assert(!sample(&s, crit - 1, 0, 100).shutdown);
    assert(sample(&s, crit - 1, 0, 100).shutdown);
    s = (lr_power_state){0};
    assert(sample(&s, 1100, 0, 0).boost_ready);
    assert(sample(&s, crit - 1, 0, 100).cap_ma == 0);
    for (int i = 0; i < 7; i++)
        assert(sample(&s, low, 0, 151).cap_ma == 0);
    assert(sample(&s, low, 0, 100).cap_ma == 0);
    puts("PASS battery 500 ms recovery, 5 s hysteresis exit, 2 s critical shutdown, >150 ms "
         "sampling-gap reset, USB default vs RILIM.");
}
