"""Estimate static RT2 switching spread with log-R interpolation. No error guarantee."""

from pathlib import Path
import csv
import math

# SEMITEC 104NT-4-R025H42G R-T table, 2013-05-24, kOhm (min, typical, max).
RANGE = {
    35: (60.85, 63.32, 65.82),
    40: (48.71, 50.90, 53.15),
    43: (42.71, 44.75, 46.85),
    45: (39.18, 41.13, 43.12),
    50: (31.74, 33.45, 35.22),
    55: (25.84, 27.34, 28.91),
}
THRESHOLD = {
    40: 419,
    43: 454,
    45: 478,
    50: 538,
}  # first accepted integer mV in firmware


def crossing(mv, corner):
    # High ADC+rail+R28 and low R43+RT2 give an early trip (corner = +1).
    rail = 3300 * (1 + corner * 0.015)
    load = 10 * (1 + corner * 0.01)
    target = rail * load / (mv - 0.5 - corner * 10) - 18 * (1 - corner * 0.01) - load
    i = 1 - corner
    for a, b in zip(RANGE, list(RANGE)[1:]):
        lo, hi = RANGE[a][i], RANGE[b][i]
        if lo >= target >= hi:
            return a + (b - a) * math.log(target / lo) / math.log(hi / lo)
    raise ValueError(target)


if __name__ == "__main__":
    with Path(__file__).with_name("rt2.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "setting_C",
                "adc_mV",
                "early_C",
                "nominal_C",
                "late_C",
                "branch_uA",
                "head_uW",
            ]
        )
        for temp, mv in THRESHOLD.items():
            r = RANGE[temp][1]
            ua = 3300 / (28 + r)
            trip = [round(crossing(mv, k), 2) for k in (1, 0, -1)]
            assert trip[0] < temp < trip[-1] and abs(trip[1] - temp) < 0.1
            writer.writerow(
                [temp, mv, *trip, round(ua, 2), round(ua * ua * r / 1000, 2)]
            )
