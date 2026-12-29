#ifdef NDEBUG
#error "Run the host checks with assertions enabled"
#endif

#include "lr/app.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
static lr_power_input sample(int rt2, float temp, unsigned dt, bool usb)
{
    return (lr_power_input){.vbat_mv = 3900,
                            .vbat_valid = 1,
                            .rt1_valid = 1,
                            .rt2_valid = 1,
                            .rt1_c = rt2 ? 28 : temp,
                            .rt2_c = rt2 ? temp : 28,
                            .external_power = usb,
                            .dt_ms = dt};
}
static void check_edges(int rt2)
{
    const float thresholds[] = {39, 39.5f, 40, 40.5f, 41, 45};
    const unsigned caps[] = {500, 250, 100, 30, 0, 0};
    for (unsigned i = 0; i < 6; i++) {
        for (int j = -1; j <= 1; j++) {
            float t = thresholds[i];
            if (j != 0)
                t = nextafterf(t, j > 0 ? INFINITY : -INFINITY);
            lr_power_input in = sample(rt2, t, 0, 0);
            lr_power_state s = {0};
            lr_power_limit p = lr_power_update(&s, &in);
            assert(p.boost_ready == (t < 39));
            assert(p.cap_ma == (j < 0 && i > 0 ? caps[i - 1] : caps[i]));
            assert(p.rilim_blocked == (t >= 40));
            assert(s.dim_trip == (t >= 40.5f));
            assert(s.overheat == (t >= 41));
            assert(p.shutdown == (t >= 45));
        }
    }
}
static void cc_recheck(lr_usb_state *usb, lr_power_state *s, int flipped)
{
    const int t[] = {0, 99, 100, 1};
    for (int i = 0; i < 4; i++) {
        lr_power_input in = sample(0, 35, t[i], 1);
        lr_power_limit raw = lr_power_update(s, &in);
        lr_charger_pins pins;
        lr_power_limit p = lr_supply_update(usb, &pins, raw, 1, 0, s->battery_seen,
                                            flipped ? 0 : 970, flipped ? 970 : 0, t[i]);
        assert(!pins.en1 && pins.en2 == (i == 3) && p.rilim == (i == 3));
    }
}
static void check_usb(int rt2, int flipped, int cell)
{
    lr_power_state s = {0};
    lr_usb_state usb = {0};
    lr_power_input in = sample(rt2, 35, 0, 0);
    if (cell)
        assert(lr_power_update(&s, &in).boost_ready);
    cc_recheck(&usb, &s, flipped);
    for (int i = 0; i < 10000; i++) {
        unsigned dt = 1 + (i * 31) % 100;
        in = sample(rt2, i == 0 ? 40 : 35, dt, 1);
        if (i == 0) {
            if (rt2)
                in.rt1_valid = false;
            else
                in.rt2_valid = false;
        }
        if (i == 3500) {
            lr_thermal_memory saved = lr_power_suspend(&s);
            s = (lr_power_state){0};
            usb = (lr_usb_state){0};
            lr_power_resume(&s, saved);
            assert(!s.battery_seen && !s.rilim_cool.ms);
        }
        lr_power_limit raw = lr_power_update(&s, &in);
        lr_charger_pins pins;
        lr_power_limit p = lr_supply_update(&usb, &pins, raw, 1, 0, s.battery_seen,
                                            flipped ? 0 : 970, flipped ? 970 : 0, dt);
        assert(s.usb_heat_lock && raw.rilim_blocked && !pins.en2 && !p.rilim &&
               !lr_power_allows_audio(p));
        assert(p.cap_ma == (cell && i < 3500 && !s.overheat ? 15u : 0u));
    }
    assert(s.rilim_cool.ms >= 60000);
    const int dt[] = {0, 125, 125, 125, 124, 1};
    for (int i = 0; i < 6; i++) {
        in = sample(rt2, 35, dt[i], 0);
        lr_power_limit p = lr_power_update(&s, &in);
        assert(p.rilim_blocked == (i < 5));
    }
    assert(!s.usb_heat_lock);
    cc_recheck(&usb, &s, !flipped);
}
static void check_dim(int rt2)
{
    lr_power_state s = {0};
    lr_power_input in = sample(rt2, 40.5f, 0, 0);
    assert(lr_power_update(&s, &in).cap_ma == 30);
    lr_power_state gap = s;
    in = sample(rt2, 39.8f, 179999, 0);
    assert(!lr_power_update(&gap, &in).cap_ma && gap.dim_ms == 179999 &&
           gap.battery_only.ms == 0 && !gap.dim_timeout);
    in.dt_ms = 1;
    assert(!lr_power_update(&gap, &in).cap_ma && gap.dim_timeout && gap.dim_ms == 180000);
    in.dt_ms = 100;
    for (int j = 0; j < 1799; j++)
        assert(lr_power_update(&s, &in).cap_ma == 30);
    in.dt_ms = 99;
    assert(lr_power_update(&s, &in).cap_ma == 30 && s.dim_ms == 179999);
    in.dt_ms = 1;
    assert(!lr_power_update(&s, &in).cap_ma && s.dim_ms == 180000 && s.dim_timeout);
    in = sample(rt2, 38.49f, 0, 0);
    assert(!lr_power_update(&s, &in).cap_ma);
    in.dt_ms = 150;
    for (int i = 0; i < 399; i++)
        assert(!lr_power_update(&s, &in).cap_ma);
    in.dt_ms = 149;
    assert(!lr_power_update(&s, &in).cap_ma && s.dim_timeout);
    in.dt_ms = 1;
    assert(lr_power_update(&s, &in).cap_ma == 100 && !s.dim_timeout && s.rilim_blocked);
}
int main(void)
{
    for (int p = 0; p < 2; p++) {
        check_edges(p);
        check_dim(p);
        for (int f = 0; f < 2; f++)
            for (int b = 0; b < 2; b++)
                check_usb(p, f, b);
    }
    puts("PASS: 36 exact and adjacent float temperature cases, 2 dim timeout/recovery sequences, "
         "8 USB lock/wake/replug sequences (10,000 samples each)");
}
