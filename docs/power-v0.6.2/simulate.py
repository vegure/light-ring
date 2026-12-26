"""v0.6.2 in-enclosure screening. Celsius, seconds, volts, watts. Python 3.10+."""

import argparse
import csv
import ctypes as ct
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import splu

from budget import ROOT, frame_values, ntc_ma
from thermal import build, pars

# One-shot, idle and repeated-request cases. USB starts on external power with
# no previous battery confirmation. "warm" and "slow" perturb only RT2 contact.
MODES = (
    "low",
    "medium",
    "boost",
    "repeat",
    "idle",
    "boost_idle",
    "full",
    "usb",
    "usb_idle",
    "usb_full",
    "usb_warm",
    "usb_slow",
    "usb_corner",
)
FIELDS = (
    "RT1",
    "RT2_proxy",
    "U2_area",
    "board_peak",
    "cell_mean",
    "skin_peak",
    "skin_mean",
)


def compile_policy(root, path):
    core = root / "components/core"
    lib = path / ("model.dylib" if sys.platform == "darwin" else "model.so")
    flags = ["-dynamiclib" if sys.platform == "darwin" else "-shared", "-fPIC"]
    subprocess.run(
        shlex.split(os.getenv("CC", "cc"))
        + [
            "-std=c11",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            *flags,
            "-I",
            str(core / "include"),
            str(ROOT / "governor.c"),
            str(core / "src/power.c"),
            str(core / "src/ring.c"),
            "-lm",
            "-o",
            str(lib),
        ],
        check=True,
        env=dict(os.environ, TMPDIR=str(path)),
    )
    model = ct.CDLL(str(lib))
    model.limit_state.argtypes = [ct.c_float, ct.c_float, ct.c_int, ct.c_int, ct.c_int]
    model.limit_state.restype = ct.c_int
    model.reset_model.restype = None
    assert (model.boost_s(), model.cooldown_s(), model.timeout_s()) == (60, 60, 300)
    return model


def power(mode, cap, sleeping, rilim, charging, sensor_c, light):
    """Return W at each node. LED optical loss fraction applies only to RGB."""
    plugged = mode.startswith("usb")
    limit = 0 if sleeping else cap
    if not limit:
        rgb, duty = np.zeros(3), 0.0
    else:
        if plugged:
            assert limit == 100 and rilim
            key = "rilim", 1, 100
        else:
            level = 0 if mode == "low" else 2 if cap == 500 else 1
            key = "rainbow", level, (100 if cap == 100 and level else 500)
        rings, duty = frame_values(*key)
        rgb = np.array(rings) * 0.001
    assert rgb.sum() * 1000 <= limit + 1e-6
    system = ((0.120 if sleeping else 55.0) + ntc_ma(sensor_c)) / 1000
    logic = np.array([36, 24, 16]) * (0.0002 * duty)
    led = (rgb + logic).sum()
    load = led + system
    charge = 0.0
    if plugged:
        vbus, vcell, iset = (
            (5.25, 3.65, 0.2228) if mode == "usb_corner" else (5.0, 3.8, 0.2014)
        )
        if charging:
            charge = 0.090 if sleeping else iset if rilim else 0.035
        rail = 4.4
        q1 = 0.050 * charge**2
        u2 = (vbus - rail) * load + (vbus - vcell) * charge - q1
        source = vbus * (load + charge) - vcell * charge
        cell = 0.060 * charge**2
    else:
        vcell = 4.2 if mode == "full" else 3.7
        rail = vcell - 0.10 * load
        u2 = q1 = 0.050 * load**2
        source = load * vcell
        cell = 0.060 * load**2
    led_v = rail - 0.075 * led
    region = (rgb * (1 - light) + logic) * led_v
    vec = np.r_[
        region, u2, (rail - 3.3) * system, 3.3 * system, 0.0, q1, 0.075 * led**2, cell
    ]
    assert (
        min(vec) >= 0
        and abs(vec.sum() + rgb.sum() * light * led_v - source - cell) < 1e-9
    )
    return vec, round(1000 * charge, 3)


def simulate(label, policy, dt=2, n=40, modes=MODES, temps=(25, 35)):
    a, c, air, sources, keys, measure = build(label, n)
    assert keys == [
        "outer",
        "mid",
        "inner",
        "U2",
        "U4",
        "U6",
        "U15",
        "Q1",
        "Q2",
        "cell",
    ]
    solve = splu((a + diags(c / dt)).tocsc()).solve
    get = policy.limit_state
    result = {}
    for mode in modes:
        for ambient in temps:
            plugged = mode.startswith("usb")
            t = np.zeros_like(c)
            policy.reset_model()
            probe = float(ambient)
            boost_end = cooldown_end = idle = 0
            events, samples = [], []
            peaks = np.zeros(len(FIELDS))
            sleep_at = prev = None
            # Simplified independent battery comparator; USB_FULL has no charge.
            charge_ok = plugged and mode != "usb_full"
            download = plugged
            for sec in range(0, 1801, dt):
                q = measure(t)
                if mode not in ("usb_warm", "usb_slow"):
                    probe = ambient + q["u2"]
                rt1, cell, u2 = [q[k] + ambient for k in ("rt", "cell", "u2")]
                readings = np.array(
                    [
                        rt1,
                        probe,
                        u2,
                        ambient + q["pcb_peak"],
                        cell,
                        ambient + max(q["front"], q["back"]),
                        ambient + q["skinavg"],
                    ]
                )
                peaks = np.maximum(peaks, readings)
                if cell > 36.84:
                    charge_ok = False
                elif cell < 36.34 and plugged and mode != "usb_full":
                    charge_ok = True
                if sleep_at is None and idle >= policy.timeout_s():
                    sleep_at = sec
                if sleep_at is None:
                    # Integrate 100 ms policy updates with each step's sampled temperatures.
                    vbat_mv = (
                        3650
                        if mode == "usb_corner"
                        else (4200 if mode == "full" else 3800 if plugged else 3700)
                    )
                    out = get(rt1, probe, plugged, vbat_mv, dt * 1000)
                    raw = out % 1000
                    ready, rilim = bool(out // 2000), bool(out // 1000 % 2)
                    if boost_end and (sec >= boost_end or raw < 500):
                        cooldown_end = sec + policy.cooldown_s()
                        boost_end = 0
                    request = mode in ("boost", "boost_idle", "full", "repeat") and (
                        sec == 0 or mode == "repeat"
                    )
                    if request and ready and not boost_end and sec >= cooldown_end:
                        boost_end = sec + policy.boost_s()
                    cap = min(raw, 500 if boost_end else 100 if mode == "low" else 250)
                    # Once lighting is allowed, thermal blanking no longer
                    # grants the cold-start USB download exemption.
                    download = download and not cap and max(rt1, probe) < 45
                    # Activity prevents sleep while usable. With no light allowance
                    # the app counts down even in active stress scenarios.
                    activity = cap > 0 and not mode.endswith("idle")
                    idle = 0 if download or activity else idle + dt
                else:
                    cap, rilim = 0, False
                vec, current = power(
                    mode,
                    cap,
                    sleep_at is not None,
                    rilim,
                    charge_ok,
                    probe,
                    pars[label]["light"],
                )
                status = (cap, current, int(rilim), int(sleep_at is not None))
                if status != prev:
                    events.append([sec, *status])
                    prev = status
                if sec % 60 == 0:
                    samples.append(
                        [
                            sec,
                            *status,
                            *[round(float(v), 3) for v in readings],
                            round(float(vec.sum()), 4),
                            round(float(vec[3]), 4),
                        ]
                    )
                if sec == 1800:
                    break
                before = t
                t = solve(c / dt * t + sources @ vec)
                # Implicit Euler: sum of stored power plus loss to ambient equals input.
                error = abs(c @ (t - before) / dt + air @ t - vec.sum())
                assert error < 1e-8

                # RT2 is on the package. Nominal proxy uses the local board, no
                # guessed junction. Separate sensitivity tests, no fit to hardware.
                if mode in ("usb_warm", "usb_slow"):
                    target = u2 + (15 * vec[3] if mode == "usb_warm" else -2.0)
                    probe += (target - probe) * (
                        1.0 - math.exp(-dt / (15 if mode == "usb_warm" else 30))
                    )

            value = dict(
                peaks=dict(zip(FIELDS, map(lambda x: round(float(x), 3), peaks))),
                events=events,
                seconds_to_sleep=sleep_at,
                minutes=samples,
            )
            result[mode + "_" + str(ambient)] = value
            print(
                label,
                mode,
                ambient,
                "5min",
                samples[5][5:11],
                "events",
                events[:3],
                flush=True,
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=ROOT.parents[1] / "firmware")
    parser.add_argument("--labels", nargs="+", default=list(pars), choices=list(pars))
    parser.add_argument("--dt", type=int, default=2, choices=(1, 2, 5))
    parser.add_argument("--grid", type=int, default=40, choices=(40, 80))
    parser.add_argument(
        "--check", action="store_true", help="shorter study, no files overwritten"
    )
    args = parser.parse_args()
    args.firmware = args.firmware.resolve()
    os.chdir(ROOT)
    rows = []
    with TemporaryDirectory() as folder:
        gov = compile_policy(args.firmware.resolve(), Path(folder))
        for label in args.labels:
            modes = ("medium", "boost", "usb") if args.check else MODES
            run = simulate(
                label, gov, args.dt, args.grid, modes, (25,) if args.check else (25, 35)
            )
            if args.check:
                baseline = json.loads(
                    (ROOT / ("thermal-" + label + ".json")).read_text()
                )
                for key in run:
                    delta = [
                        abs(a - b)
                        for a, b in zip(
                            run[key]["minutes"][5][5:12],
                            baseline[key]["minutes"][5][5:12],
                        )
                    ]
                    print("max 5min temperature difference", key, round(max(delta), 3))
                continue
            (ROOT / ("thermal-" + label + ".json")).write_text(
                json.dumps(run, separators=(",", ":")) + "\n"
            )
            for key, value in run.items():
                name, ambient = key.rsplit("_", 1)
                rows.append(
                    [
                        label,
                        name,
                        ambient,
                        *value["minutes"][5][5:12],
                        *value["peaks"].values(),
                        value["seconds_to_sleep"]
                        if value["seconds_to_sleep"] is not None
                        else "",
                    ]
                )
    if not args.check and set(args.labels) == set(pars):
        with (ROOT / "thermal.csv").open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(
                ["case", "mode", "ambient_C"]
                + [
                    k + "_" + period + "_C"
                    for period in ("5min", "30min_max")
                    for k in FIELDS
                ]
                + ["sleep_s"]
            )
            writer.writerows(rows)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run Python without -O")
    main()
