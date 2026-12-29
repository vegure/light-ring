"""Light Ring assembled transient thermal model. Run python3 run.py --help."""

from __future__ import annotations

# ruff: noqa: E402
import os

for name in (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "OMP_NUM_THREADS",
):
    os.environ[name] = "1"

import argparse
import csv
from copy import deepcopy
import json
import re
from pathlib import Path
import time

import numpy as np
from config import HERE, parameters
from loadcase import Driver
from network import Mesh, FIELDS, SCALARS, LED


from catalogue import CASES

# surface_C refers to the polymer shell and its rim.
HOT = (
    "pcb",
    "surface",
    "cell",
    "core",
    "cell_mean",
    "RT1",
    "RT2",
    "TS",
    "CE",
    "U2",
    "led",
    "pcm",
    "front",
    "rear",
)
MAPS = FIELDS
MAP_SAMPLE = (
    0,
    5,
    10,
    15,
    20,
    30,
    40,
    50,
    60,
    65,
    75,
    90,
    105,
    120,
    135,
    150,
    165,
    180,
    210,
    240,
    270,
    300,
    315,
    330,
    360,
    390,
    420,
    450,
    480,
    510,
    540,
    570,
    600,
    615,
    630,
    660,
    690,
    720,
    750,
    780,
    810,
    840,
    870,
    900,
    960,
    1020,
    1080,
    1140,
    1200,
    1260,
    1320,
    1380,
    1440,
    1500,
    1560,
    1620,
    1680,
    1740,
    1800,
)


def write_json(path, obj):
    Path(path).write_text(
        json.dumps(
            obj,
            ensure_ascii=False,
            indent=1,
            default=lambda k: k.item(),
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


def points(mesh, T, amb):
    # T is rise. U2 is a lumped package proxy. No junction temperatures.
    d = {k + "_C": float(T[mesh.idx[k]].max() + amb) for k in FIELDS}
    d.update(
        {k + "_C": float(T[mesh.idx[k][0]] + amb) for k in SCALARS if k in mesh.idx}
    )
    if not mesh.speaker:
        d["speaker_C"] = None
    u, w = mesh.pcb_u2
    d.update(
        pcb_C=max(d[k + "_C"] for k in ("L1", "L2", "L3", "L4")),
        surface_C=max(d["front_C"], d["rear_C"], float(T[mesh.rim_ids].max() + amb)),
        cell_C=max(d["core_C"], d["skinA_C"], d["skinB_C"]),
        cell_mean_C=float(mesh.cweights @ T[mesh.cells] + amb),
        board_mean_C=float(mesh.bw @ T[mesh.boards] + amb),
        led_C=float(T[mesh.leds].max() + amb),
        U2_pad_C=float(w @ T[u] + amb),
        rim_C=float(T[mesh.rim_ids].max() + amb),
    )
    return d


def coordinate(mesh, T, k):
    z = {
        "pcb": ["L1", "L2", "L3", "L4"],
        "surface": ["front", "rear", "front_in", "rear_in"],
        "cell": ["skinA", "core", "skinB"],
        "core": ["core"],
        "front": ["front"],
        "rear": ["rear"],
    }
    if k not in z:
        return {}
    best = -1e9
    location = {}
    for field in z[k]:
        v = T[mesh.idx[field]]
        if k == "surface" and field.endswith("_in"):
            v = np.where(mesh.area_face[2, mesh.idx[field]] > 0, v, -np.inf)
        i = v.argmax()
        if v[i] > best:
            best = v[i]
            x, y = mesh.coord[field][i]
            location = {"layer": field, "x_mm": round(x, 3), "y_mm": round(y, 3)}
    return location


def save_grid(m, path):
    top = {}
    for k in MAPS:
        top[k] = m.grids[k] >= 0
    top["rim"] = (m.grids["front_in"] >= 0) & (m.r > 40.6)
    top.update(
        {k + "_mm": v * 1000 for k, v in m.desk_grid.items() if k not in m.desk_h}
    )
    np.savez_compressed(path, **top)


def write_table(rows, path):
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: (f"{v:.10g}" if isinstance(v, (np.floating, float)) else v)
                    for k, v in row.items()
                }
            )


def desk_report(m, T, ambient):
    d = {}
    if "desk" in m.idx:
        i = m.idx["desk"]
        d["desk_C"] = float(ambient + T[i].max())
        d["desk_stored_J"] = float(m.C[i] @ T[i])
    else:
        d.update(desk_C=None, desk_stored_J=0.0)
    f = dict(gas=0.0, rad=0.0, foot=0.0)
    for label, (i, j, G) in m.desk_links.items():
        f[label] = float(np.sum((T[i] - T[j]) * G))
    d.update({k + "_W": v for k, v in f.items()})
    d["to_desk_W"] = sum(f.values())
    return d


def simulate(m, spec, dt=1.0, folder=None, save_maps=True, custom_times=None):
    t0 = time.monotonic()
    if not (0.01 <= dt <= 5 and abs(dt * 100 - round(dt * 100)) < 1e-7):
        raise ValueError("Time step must be in [0.01,5] s in 10 ms increments.")
    if not re.fullmatch("[a-zA-Z0-9_-]+", spec["id"]):
        raise ValueError("Use simple ASCII ids.")
    if folder and (Path(folder) / spec["id"] / "run.json").exists():
        raise FileExistsError(
            "Select a fresh output directory to keep prior runs intact"
        )
    if not spec["stages"] or not all(
        t["seconds"] > 0 and abs(t["seconds"] / dt - round(t["seconds"] / dt)) < 1.0e-7
        for t in spec["stages"]
    ):
        raise ValueError("Duration of each phase must be a positive multiple of dt")
    ambient = float(spec["ambient"])
    if not 0.0 <= ambient <= 45.0:
        raise ValueError("Outside ambient screening range")
    m.prepare(dt)
    m.rim_ids = np.flatnonzero(m.area_face[2])
    m.bw = m.C[m.boards] / m.C[m.boards].sum()
    driver = Driver(m, spec["soc"])
    T = np.zeros(m.size)
    end = sum(t["seconds"] for t in spec["stages"])
    peaks = {k: {"C": -1e4} for k in HOT}
    if m.speaker:
        peaks["speaker"] = {"C": -1e4}
    rows = []
    maps = {}
    hardware = np.r_[
        m.leds, [m.idx["screw" + str(i)][0] for i in range(1, 5)], m.idx["USB-C"]
    ]
    max_err = 0.0
    balance = 0.0
    device_balance = 0.0
    desk_balance = 0.0
    cell_balance = 0.0
    capacity = m.C[m.cells].sum()
    crossing = {}
    times = set(
        round(t / dt)
        for t in (
            list(MAP_SAMPLE) + list(range(0, int(end) + 1, 30))
            if custom_times is None
            else custom_times
        )
    )
    times.update([0, round(end / dt)])

    def store(n, T):
        if save_maps:
            vals = np.concatenate([T[m.idx[k]] for k in MAPS])
            maps[n] = (
                np.round((vals + ambient) * 100).astype(np.int16),
                np.round((T[hardware] + ambient) * 100).astype(np.int16),
                {
                    k: np.round((T[m.desk_grid[k]] + ambient) * 100).astype(np.int16)
                    for k in m.desk_h
                },
            )

    sources = []
    store(0, T)
    num = 0
    for phase in spec["stages"]:
        if set(phase) - {"seconds", "request", "active", "usb", "audio", "repeat_high"}:
            raise KeyError(("Unknown field", phase))
        for _ in range(round(phase["seconds"] / dt)):
            num += 1
            t = round(num * dt, 6)
            P, d = driver.step(T, ambient, dt, phase)
            if folder and save_maps:
                sources.append(P.copy())
            T, flux, resid = m.step(T, P, ambient)
            max_err = max(max_err, abs(resid))
            r = points(m, T, ambient)
            flow = m.cell_flows(T)
            cell_balance += dt * (
                d["cell_W"]
                + flow["cell_from_pcb_W"]
                - flow["cell_to_rear_W"]
                + flow["cell_from_pcm_W"]
                + flow["cell_from_probes_W"]
            )
            cell_stored = capacity * (r["cell_mean_C"] - ambient)
            if abs(cell_stored - cell_balance) > 1.0e-6:
                raise ArithmeticError("Cell-only heat balance error")
            if not np.isfinite(r["surface_C"] + r["cell_C"] + r["pcb_C"]):
                raise ArithmeticError("nonfinite solution")
            heat = m.C @ T
            ext = desk_report(m, T, ambient)
            desk_balance += dt * (ext["to_desk_W"] - flux[3])
            device_balance += dt * (P.sum() - float(flux[:3].sum()) - ext["to_desk_W"])
            device_stored = heat - ext["desk_stored_J"]
            if (
                max(
                    abs(device_balance - device_stored),
                    abs(desk_balance - ext["desk_stored_J"]),
                )
                > 1.0e-5
            ):
                raise ArithmeticError("Base or desk heat balance error")

            balance += dt * (P.sum() - float(flux.sum()))
            rows.append(
                dict(
                    t_s=t,
                    ambient_C=ambient,
                    **r,
                    **d,
                    **flow,
                    cell_stored_J=cell_stored,
                    loss_front_W=flux[0],
                    loss_rear_W=flux[1],
                    loss_rim_W=flux[2],
                    loss_desk_W=flux[3],
                    edge_W=m.edge_flow(T),
                    device_stored_J=device_stored,
                    device_error_J=device_balance - device_stored,
                    desk_error_J=desk_balance - ext["desk_stored_J"],
                    **ext,
                    stored_J=heat,
                    energy_error_J=balance - heat,
                )
            )
            for k, info in peaks.items():
                if r[k + "_C"] > info["C"]:
                    if k in ("cell", "surface", "pcb"):
                        old = info.get("n")
                        # Keep a snapshot for each final peak, even if off-schedule.
                        if (
                            save_maps
                            and old is not None
                            and old not in times
                            and not any(
                                p != k and peaks[p].get("n") == old
                                for p in ("cell", "surface", "pcb")
                            )
                        ):
                            maps.pop(old, None)
                    info.update(C=r[k + "_C"], t_s=t, n=num)
                    if k in ("cell", "surface", "pcb", "front", "rear", "core"):
                        info.update(coordinate(m, T, k))
                    if k == "led":
                        info["ref"] = LED[T[m.leds].argmax()]
            if num in times or any(
                peaks[k]["n"] == num for k in ("cell", "surface", "pcb")
            ):
                store(num, T)
            for k in ("cell", "surface", "core"):
                if r[k + "_C"] >= 40.0 and k not in crossing:
                    crossing[k] = t
    if max_err > 1e-7 or abs(balance - heat) > 1e-5:
        raise ArithmeticError("Thermal energy balance error")
    events = sorted(driver.events)
    for val in peaks.values():
        val.pop("n")

    def at(sec):
        return rows[min(len(rows) - 1, max(0, round(sec / dt) - 1))]

    def first(name):
        return next((round(t, 3) for t, tag in events if tag == name), None)

    integrals = {
        k[:-2] + "_J": sum(q[k] for q in rows) * dt
        for k in rows[0]
        if k.endswith("_W") and k != "power_error_W"
    }
    summary = dict(
        id=spec["id"],
        title=spec["title"],
        spec=spec,
        dt_s=dt,
        duration_s=end,
        mesh=m.audit,
        peaks=peaks,
        first_40C=crossing,
        first_warm_s=first("warm"),
        first_hot_s=first("hot"),
        first_dim_s=first("dim"),
        first_dim_timeout_s=first("dim_timeout"),
        first_extinguish_s=first("overheat"),
        first_timeout_s=first("medium_timeout"),
        first_medium_thermal_s=first("medium_thermal"),
        first_ended_s=first("medium_ended"),
        first_standby_s=first("standby"),
        first_off_s=first("off"),
        first_ce_cut_s=first("gate_ce_hot"),
        input_exits=sum(e == "rilim_off" for t, e in events),
        input_derates=sum(
            e == "rilim_off" and any(t == s and k == "rilim_blocked" for s, k in events)
            for t, e in events
        ),
        total_high_s=sum(r["high"] for r in rows) * dt,
        total_charge_s=round(sum(r["charging_s"] for r in rows), 4),
        discharge_mAh=-sum(r["ibat_mA"] for r in rows) * dt / 3.6e3,
        integrals=integrals,
        final_stored_J=heat,
        thermal_error_W=max_err,
        max_energy_error_J=max(abs(q["energy_error_J"]) for q in rows),
        max_power_error_W=max(abs(q["power_error_W"]) for q in rows),
        keyframes={
            str(t): at(t)
            for t in sorted(
                set([5, 30, 60, 90, 120, 180, 300, 600, 900, 1200, 1800, 3600, end])
            )
            if t <= end
        },
        events=events,
    )
    summary["criteria"] = criteria(summary, rows)
    if folder is not None:
        folder = Path(folder) / spec["id"]
        folder.mkdir(exist_ok=True, parents=True)
        write_json(folder / "run.json", summary)
        write_json(folder / "params.json", m.p)
        write_table(rows, folder / "history.csv")
        if save_maps:
            save_grid(m, folder / "grid.npz")
            np.savez_compressed(
                folder / "sources.npz", keys=np.array(m.keys), W=np.stack(sources)
            )
            np.savez_compressed(
                folder / "maps.npz",
                **{
                    k + "_centi_C": np.stack([maps[i][2][k] for i in sorted(maps)])
                    for k in m.desk_h
                },
                times_s=np.array(sorted(maps)) * dt,
                centi_C=np.stack([maps[i][0] for i in sorted(maps)]),
                led_centi_C=np.stack([maps[i][1][:76] for i in sorted(maps)]),
                screw_centi_C=np.stack([maps[i][1][76:80] for i in sorted(maps)]),
                usb_centi_C=np.stack([maps[i][1][80:] for i in sorted(maps)]),
            )
    print(
        f"{spec['id']:<18} {m.n:>3} {dt:g}s  "
        + " ".join(
            f"{k} {peaks[k]['C']:.2f}"
            for k in ("pcb", "cell", "core", "surface", "U2", "RT2")
        )
        + f" hot {first('hot')} CE {first('gate_ce_hot')}  {time.monotonic() - t0:.1f}s",
        flush=True,
    )
    return summary, rows


def criteria(summary, rows):
    t = summary["duration_s"]
    blank, limited, below, dark = (
        round(sum(x[k] for x in rows), 4)
        for k in ("blank250_s", "at250_s", "below250_s", "dark_s")
    )
    peak = summary["peaks"]["cell"]["C"]
    return dict(
        peak_C=peak,
        margin_C=40.0 - peak,
        within_target=peak <= 40.0,
        led_off_s=dark,
        blank250_s=blank,
        at250_s=limited,
        below250_s=below,
        mean_rgb_mA=float(np.mean([x["rgb_mA"] for x in rows])),
        min_cap_mA=min(x["cap_mA"] for x in rows),
        mean_heat_W=summary["integrals"]["heat_J"] / t,
        final_level=rows[-1]["level"],
    )


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--grid", type=int, default=84, choices=[70, 84, 112])
    a.add_argument("--dt", type=float, default=1.0)
    a.add_argument("--case", nargs="+", default=["desk"], help="case ids or all")
    a.add_argument(
        "--config", type=Path, help="custom array of cases instead of catalogue.py"
    )
    a.add_argument("--set", nargs="*", default=[], metavar="SECTION.NAME=VALUE")
    a.add_argument("--output", type=Path, default=HERE / "results")
    a.add_argument(
        "--ambient", type=float, help="Uniform initial/ambient temperature, degrees C"
    )
    a.add_argument("--soc", type=float, help="Initial state of charge, percent")
    a.add_argument("--seconds", type=float, help="Duration of a single-stage case")
    a.add_argument("--list", action="store_true")
    a.add_argument("--no-maps", action="store_true")
    args = a.parse_args()
    cases = (
        CASES
        if not args.config
        else {s["id"]: s for s in json.loads(args.config.read_text())}
    )
    if args.list:
        for k, v in cases.items():
            print(f"{k:16} {v['title']}  {v['ambient']} °C")
        return
    opts = {k: json.loads(v) for k, v in (s.split("=", 1) for s in args.set)}
    chosen = list(cases) if args.case == ["all"] else args.case
    old = m = None
    for name in chosen:
        spec = deepcopy(cases[name])
        if args.ambient is not None:
            spec["ambient"] = args.ambient
        if args.soc is not None:
            spec["soc"] = args.soc
        if args.seconds is not None:
            if len(spec["stages"]) != 1:
                raise ValueError(
                    "--seconds is for single-stage cases. Use --config for multi-stage schedules."
                )
            spec["stages"][0]["seconds"] = args.seconds
        spec.setdefault("override", {}).update(opts)
        p = parameters(spec["override"])
        # Key by the entire parameter tree, including material properties and emissivity.
        # A new section must not silently inherit a previous case's conductances.
        key = (spec.get("speaker", False), p)
        if old != key:
            m = None
            m = Mesh(p, args.grid, key[0])
            old = key
        if args.no_maps and (args.output / name / "maps.npz").exists():
            raise FileExistsError(
                "Choose a new --output directory to avoid stale temperature maps"
            )
        m.p = p
        simulate(m, spec, args.dt, args.output, not args.no_maps)


if __name__ == "__main__":
    main()
