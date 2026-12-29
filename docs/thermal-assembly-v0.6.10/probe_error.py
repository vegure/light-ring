"""Reproduce integer firmware thresholds and static probe sensitivity. Stdlib + C11."""
import argparse
import csv
import io
import math
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from itertools import product

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "reference" / "probe_error.csv"
# SEMITEC 104NT-4-R025H42G, 2013-05-24 DATA FOR REFERENCE. First row 32 C.
# Rmin, Rst, Rmax in ohms. See probe_error.md. No additional R25/B spread.
RT2 = (
    (69800, 72420, 75090), (66660, 69230, 71840), (63680, 66200, 68750),
    (60850, 63320, 65820), (58170, 60580, 63030), (55620, 57970, 60370),
    (53200, 55500, 57840), (50890, 53140, 55440), (48710, 50900, 53150),
    (46610, 48750, 50940), (44610, 46700, 48850), (42710, 44750, 46850),
    (40900, 42890, 44940), (39180, 41130, 43120), (37550, 39440, 41390),
    (35990, 37830, 39740), (34500, 36300, 38160), (33090, 34840, 36660),
    (31740, 33450, 35220),
)
# Request thresholds and the actual float conversions from the same source tree.
DRIVER = r"""
#include <stdio.h>
#include "lr/sense.h"
#include "lr/power.h"
#define EMIT(m) printf("limit %s %.6f\n", #m, (double)(m))
int main(void) {
    EMIT(LR_TEMP_HOT_EXIT_C);
    EMIT(LR_TEMP_DIM_EXIT_C);
    EMIT(LR_TEMP_OFF_EXIT_C);
    EMIT(LR_BOOST_START_C);
    EMIT(LR_BOOST_EXIT_C);
    EMIT(LR_TEMP_HOT_C);
    EMIT(LR_TEMP_DIM_C);
    EMIT(LR_TEMP_OFF_C);
    EMIT(LR_TEMP_SHUTDOWN_C);
    for (int mv = 0; mv <= 1600; ++mv) {
        float t;
        if (lr_ntc_from_adc_mv(mv, &t)) printf("RT1 %d %.9g\n", mv, (double)t);
        if (lr_rt2_from_adc_mv(mv, &t)) printf("RT2 %d %.9g\n", mv, (double)t);
    }
    return 0;
}
"""


def firmware_codes():
    from prepare import LOCAL, check_inputs
    check_inputs()
    core = LOCAL / "firmware/components/core"
    with tempfile.TemporaryDirectory(prefix="lr-probe-") as tmp:
        exe = Path(tmp) / "read"
        args = shlex.split(os.environ.get("CC", "cc"))
        args += ["-std=c11", "-I", str(core / "include"), "-x", "c", "-",
                 str(core / "src/sense.c"), "-o", str(exe), "-lm"]
        subprocess.run(args, input=DRIVER, text=True, check=True, cwd=tmp,
                       env=dict(os.environ, TMPDIR=tmp, CLANG_MODULE_CACHE_PATH=tmp))
        lines = subprocess.check_output([str(exe)], text=True).splitlines()
    limits = {}
    curves = {"RT1": {}, "RT2": {}}
    for line in lines:
        name, key, val = line.split()
        if name == "limit":
            limits[key] = float(val)
        else:
            curves[name][int(key)] = float(val)
    for sensor, table in curves.items():
        direction = -1 if sensor == "RT1" else 1
        if not table or any(direction * (table[mv] - table[mv - 1]) <= 0
                            for mv in range(min(table) + 1, max(table) + 1)):
            raise ValueError("Non-monotone firmware curve: " + sensor)
    return limits, curves


def rt2_c(ohm, col):
    for i, (a, b) in enumerate(zip(RT2, RT2[1:])):
        if a[col] >= ohm >= b[col]:
            return 32 + i + math.log(ohm / a[col]) / math.log(b[col] / a[col])
    raise ValueError("RT2 reference range exceeded")


def span(sensor, edge, residual=0, divider=False, ntc=False, rail=False):
    # Edge anywhere between the last cold and first hot integer mV.
    volts = (min(edge) - residual, max(edge) + residual)
    supply = (3267, 3333) if rail else (3300,)
    resistors = (0.99, 1.01) if divider else (1.0,)
    temps = []
    for mv, vdd, top, lower in product(volts, supply, resistors, resistors):
        if sensor == "RT1":
            # R27 on top, R42 in parallel with RT1 on bottom.
            rp = 249000 * top * mv / (vdd - mv)
            ohm = 1 / (1 / rp - 1 / (150000 * lower))
            factor = (0.995, 1.005) if ntc else (1.0,)
            for fr, fb in product(factor, repeat=2):
                inv_k = 1 / 298.15 + math.log(ohm / (100000 * fr)) / (4250 * fb)
                temps.append(1 / inv_k - 273.15)
        else:
            # R43 + RT2 on top, R28 on bottom.
            ohm = 10000 * lower * (vdd / mv - 1) - 18000 * top
            for col in ((0, 2) if ntc else (1,)):
                temps.append(rt2_c(ohm, col))
    return min(temps), max(temps)


def generate():
    limits, curves = firmware_codes()
    rows = []
    cases = {
        "ideal": {}, "adc5": dict(residual=5), "adc10": dict(residual=10),
        "divider": dict(divider=True), "ntc": dict(ntc=True), "rail1": dict(rail=True),
        "parts": dict(divider=True, ntc=True),
        "parts5": dict(divider=True, ntc=True, residual=5),
        "parts10": dict(divider=True, ntc=True, residual=10),
    }
    # The 39 C point appears twice because it has two independent functions.
    if limits["LR_BOOST_START_C"] != limits["LR_TEMP_OFF_EXIT_C"] or len(set(limits.values())) != 8:
        raise ValueError("Review the documented v0.6.10 threshold roles")
    for sensor, table in curves.items():
        prev = None
        for symbol, limit in sorted(limits.items(), key=lambda pair: pair[1]):
            # Independently check both sides of a strict '<' vs '>=' comparison.
            ge = min((mv for mv, t in table.items() if t >= limit), key=table.get)
            lt = max((mv for mv, t in table.items() if t < limit), key=table.get)
            if ge - lt != (-1 if sensor == "RT1" else 1):
                raise ValueError("Missing adjacent millivolt at " + symbol)
            row = dict(sensor=sensor, limit=symbol, threshold_C=limit,
                       ge_mV=ge, lt_mV=lt, ge_read_C=f"{table[ge]:.5f}",
                       lt_read_C=f"{table[lt]:.5f}", step_C=f"{table[ge] - table[lt]:.5f}",
                       gap_previous_mV="" if prev is None else abs(ge - prev))
            prev = ge
            for case, kwargs in cases.items():
                lo, hi = span(sensor, (ge, lt), **kwargs)
                row[case + "_min_C"] = f"{lo:.3f}"
                row[case + "_max_C"] = f"{hi:.3f}"
            rows.append(row)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare only, never replace the reference")
    args = parser.parse_args()
    data = generate()
    if args.check:
        old = list(csv.DictReader(io.StringIO(REFERENCE.read_text(encoding="utf-8"))))
        new = list(csv.DictReader(io.StringIO(data)))
        if len(new) != len(old) or len(new) != 18:
            raise SystemExit("Probe row count changed")
        for n, (a, b) in enumerate(zip(old, new), start=2):
            if a.keys() != b.keys():
                raise SystemExit("Probe columns changed")
            for col, value in b.items():
                # Allow small host libm rounding differences in printed C floats.
                # Code boundaries, threshold constants and envelopes must match.
                if col in {"ge_read_C", "lt_read_C", "step_C"} and abs(float(a[col]) - float(value)) <= 0.00015:
                    continue
                if a[col] != value:
                    raise SystemExit(f"Probe mismatch at row {n}, {col}: {a[col]} vs {value}")
        print(f"OK: {len(new)} probe/role combinations at 8 distinct temperatures per probe")
    else:
        REFERENCE.write_text(data, encoding="utf-8")
        print("Wrote reference/probe_error.csv")
