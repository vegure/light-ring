"""Battery and plug estimates for v0.6.2 (mA, V, mAh, h). No measured cells."""

import csv
import json
from math import exp, log
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CURVES = json.loads((ROOT / "curves.json").read_text())
with (ROOT / "frames.csv").open() as f:
    FRAMES = {
        (r["scenario"], int(r["level"]), int(r["source_cap_mA"])): r
        for r in csv.DictReader(f)
    }
NOMINAL = 1000.0
USABLE = NOMINAL * 0.85
# Rst kOhm for the chosen 104NT-4-R025H42G. Same table as sense.c in this range.
RT2 = {
    15: 162.1,
    20: 126.9,
    25: 100.0,
    30: 79.33,
    35: 63.32,
    40: 50.90,
    45: 41.13,
    50: 33.45,
    55: 27.34,
    60: 22.48,
    65: 18.57,
    70: 15.43,
    75: 12.88,
    80: 10.8,
}


def ntc_ma(temp):
    t = min(80.0, max(15.0, temp))
    k = min(75, int(t // 5) * 5)
    r = RT2[k] * exp(log(RT2[k + 5] / RT2[k]) * (t - k) / 5)
    return 3.3 / (18 + 10 + r)


def frame_values(name, level, cap):
    row = FRAMES[name, level, cap]
    rgb = [float(row[k + "_mean_mA"]) for k in ("outer", "middle", "inner")]
    return rgb, float(row["VLED_duty"])


def current(name="rainbow", level=1, cap=500, system=55.0, ic=0.20, temp=25.0):
    rgb, duty = frame_values(name, level, cap)
    logic = 76 * duty * ic
    return sum(rgb), logic, sum(rgb) + logic + system + ntc_ma(temp)


def loaded_voltage(depth, amps_ma, capacity, extra_ohm):
    """Approx. mV, under load. Digitized 0.2/0.5/1C DNK reference curves only."""
    c = min(1.0, max(0.2, amps_ma / capacity))
    k = int(c > 0.5)
    f = (c - (0.2, 0.5)[k]) / (0.3, 0.5)[k]
    z = min(100.0, max(0.0, depth * 100))
    i = min(99, int(z))

    def value(row):
        return row[i] + (z - i) * (row[i + 1] - row[i])

    return value(CURVES[k]) * (1 - f) + value(CURVES[k + 1]) * f - extra_ohm * amps_ma


def endurance(name, level, system=55.0, bias_mv=0, r=0.060, capacity=NOMINAL):
    """Independent estimate. End at first 3.55 V crossing. Never restart boost."""
    normal = current(name, min(level, 1), system=system)[2]
    limited = current(name, min(level, 1), 100, system)[2]
    boost = current(name, level, system=system)[2] if level == 2 else 0
    low = False
    depth = 0.0
    first = None
    held = switches = 0
    for sec in range(86400):
        if depth >= 1.0:
            break
        i = limited if low else (boost if sec < 60 and boost else normal)
        voltage = loaded_voltage(depth, i, capacity, r) + bias_mv
        if voltage < 3550:
            break
        if voltage < 3650 and not low:
            if first is None:
                first = sec
            low = True
            boost = held = 0
            switches += 1
            i = limited
        elif low:
            held = held + 1 if voltage > 3750 else 0
            if held >= 5:
                low = False
                switches += 1
        depth += i / 3600.0 / capacity
    return dict(
        first_low_h=None if first is None else round(first / 3600, 3),
        end_h=round(sec / 3600, 3),
        used_pct=round(depth * 100, 2),
        switches=switches,
    )


def main():
    sleep = 0.120 + ntc_ma(25.0)
    estimates = {}
    for label, effect, level, sys in (
        ("low", "rainbow", 0, 55),
        ("medium", "rainbow", 1, 55),
        ("boost", "rainbow", 2, 55),
        ("breath", "breath", 1, 55),
        ("beat", "beat120", 1, 65),
        ("sound", "sound100", 1, 65),
        ("level", "level", 1, 55),
        ("tilt", "tilt30", 1, 55),
        ("spin", "spin360", 1, 55),
        ("compass", "compass_north", 1, 55),
    ):
        rgb, logic, it = current(effect, level, system=sys)
        mid = current(effect, min(level, 1), system=sys)[2]
        five = (it + 4 * mid) / 60

        def days(minutes):
            used = ((it - mid) + minutes * mid) / 60 + (24 - minutes / 60) * sleep
            return round(USABLE / used, 3)

        def session(v):
            return round((v - (it - mid) / 60.0) / mid, 4)

        estimates[label] = dict(
            rgb_ma=round(rgb, 4),
            logic_ma=round(logic, 4),
            total_ma=round(it, 4),
            watts_3v7=round(3.7 * it / 1000, 4),
            first_min_mah=round(it / 60.0, 4),
            five_min_mah=round(five, 4),
            equivalent_h=session(USABLE),
            days_15min=days(15),
            days_30min=days(30),
            curve=endurance(effect, level, sys),
            curve_bias_minus50_h=endurance(effect, level, sys, -50)["end_h"],
            curve_bias_plus50_h=endurance(effect, level, sys, 50)["end_h"],
        )
        print(
            label,
            round(it, 2),
            estimates[label]["equivalent_h"],
            estimates[label]["curve"],
        )
    rgb, ctrl, board = current("rilim", 1, 100)
    charge = 201.4
    usb = dict(
        rgb_ma=rgb,
        control_ma=ctrl,
        board_ma=board,
        charging_ma=charge,
        input_ma=board + charge,
        source_w=(board + charge) * 0.005,
        into_battery_w=3.8 * charge / 1000,
        system_and_loss_w=(board + charge) * 0.005 - 3.8 * charge / 1000,
        u2_w=(5 - 4.4) * board / 1000
        + (5 - 3.8) * charge / 1000
        - 0.050 * (charge / 1000) ** 2,
    )
    # Stable continuous workloads only. 5/15/30 min include timeout and transitions.
    data = dict(
        capacity_mah=USABLE,
        sleep_ua=sleep * 1000,
        ntc_ua=ntc_ma(25) * 1000,
        battery=estimates,
        usb=usb,
    )
    print("USB", usb)
    (ROOT / "budget.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
