"""Audit every time step and release one reproducible archive; no hardware access."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
import zipfile

from bench import fingerprint, spec_for
from run import HERE, HOT
from catalogue import CASES, DETAIL, REGRESSION
from prepare import check_inputs
from geometry_check import check
import numpy as np

REF = HERE / "reference"
STAGES = (
    "warm",
    "hot",
    "dim",
    "overheat",
    "dim_timeout",
    "medium_timeout",
    "medium_thermal",
    "standby",
    "off",
    "gate_ce_hot",
    "gate_ce_cold",
)
STAMPS = (
    "first_warm_s",
    "first_hot_s",
    "first_dim_s",
    "first_extinguish_s",
    "first_dim_timeout_s",
    "first_timeout_s",
    "first_medium_thermal_s",
    "first_standby_s",
    "first_off_s",
    "first_ce_cut_s",
)
REFCOLS = """t_s ambient_C cell_C cell_mean_C skinA_C core_C skinB_C pcm_C surface_C pcb_C L1_C L2_C L3_C L4_C front_C rear_C rim_C RT1_C RT2_C TS_C CE_C U2_C led_C soc_pct vbat_V rgb_mA cap_mA level high awake medium_s medium_cool_s warm hot dim overheat rilim_blocked usb_heat_lock battery_seen sleep input_mode charge ce_gate ts_gate ibat_mA usb_mA rilim blank250_s at250_s below250_s dark_s charging_s led_W cell_W cell_from_pcb_W cell_to_rear_W cell_from_pcm_W cell_from_probes_W cell_stored_J u2_W system_W edge_W heat_W loss_front_W loss_rim_W loss_rear_W loss_desk_W to_desk_W desk_stored_J device_stored_J stored_J energy_error_J power_error_W""".split()
WORDS = set("level sleep input_mode charge ce_gate ts_gate".split())


def close(a, b, tol=2.0e-6):
    if not math.isclose(a, b, abs_tol=tol, rel_tol=1.0e-8):
        raise ValueError((a, b, tol))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def filedata(path):
    return json.loads(path.read_text())


def read_series(f):
    rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("empty trajectory")
    return {
        key: np.asarray(
            [row[key] for row in rows], dtype=str if key in WORDS else float
        )
        for key in REFCOLS
    }


def pack_json(v):
    return (
        json.dumps(
            v, indent=1, ensure_ascii=False, allow_nan=False, default=lambda a: a.item()
        )
        + "\n"
    ).encode()


def as_csv(records):
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=records[0], lineterminator="\n")
    w.writeheader()
    for r in records:
        w.writerow(
            {
                k: f"{v:.9f}".rstrip("0").rstrip(".")
                if isinstance(v, (float, np.floating))
                else v
                for k, v in r.items()
            }
        )
    return buf.getvalue().encode("utf-8-sig")


def checks(h, a, sig):
    name = h["id"]
    spec, n, dt = spec_for(name)
    assert h["signature"] == sig and spec == h["spec"] and h["dt_s"] == dt
    assert (
        h["mesh"]["n_xy"] == n
        and h["mesh"]["variant"] == "closed"
        and h["mesh"]["ventilation"] == "closed"
    )
    assert spec["ambient"] == a["ambient_C"].min() == a["ambient_C"].max()
    t = a["t_s"]
    end = h["duration_s"]
    assert end == sum(k["seconds"] for k in spec["stages"]) == t[-1]
    assert len(t) * dt == end and np.allclose(np.diff(t), dt)
    for k in set(a) - WORDS:
        assert np.isfinite(a[k]).all(), (name, k)
    for v in HOT:
        peak = h["peaks"][v]["C"]
        close(a[v + "_C"].max(), peak)
        close(a[v + "_C"][round(h["peaks"][v]["t_s"] / dt) - 1], peak)
    for v in ("cell", "core", "surface"):
        cross = t[a[v + "_C"] >= 40]
        assert (float(cross[0]) if len(cross) else None) == h["first_40C"].get(v), name
    assert np.array_equal(
        np.maximum.reduce([a[n + "_C"] for n in ("skinA", "skinB", "core")]),
        a["cell_C"],
    )
    assert np.array_equal(
        np.maximum.reduce([a[n + "_C"] for n in ("front", "rear", "rim")]),
        a["surface_C"],
    )
    assert np.array_equal(
        np.maximum.reduce([a[f"L{i}_C"] for i in range(1, 5)]), a["pcb_C"]
    )
    assert np.all((a["soc_pct"] >= 0) & (a["soc_pct"] <= 100))
    assert np.all((a["rgb_mA"] >= 0) & (a["rgb_mA"] < 500.0001))
    assert np.all((a["dark_s"] >= 0) & (a["dark_s"] <= dt + 1e-8))
    assert np.all((a["charging_s"] >= 0) & (a["charging_s"] <= dt + 1e-8))
    assert np.all(a["at250_s"] + a["below250_s"] <= dt + 1e-8)
    awake = a["sleep"] == "none"
    assert not (a["cap_mA"][a["dim"] == 1] > 30).any()
    assert not (a["cap_mA"][a["overheat"] == 1] > 0).any()
    assert not (a["cap_mA"][a["hot"] == 1] > 100).any()
    assert not (a["cap_mA"][~awake] > 0).any()
    assert not (a["cap_mA"][a["input_mode"] != "battery"] > 100).any()
    assert not ((a["input_mode"] == "rilim") & (a["rilim_blocked"] > 0)).any()
    assert not ((a["level"] == "high") & (a["cap_mA"] < 500)).any()
    assert np.max(a["medium_s"]) <= 900 and a["medium_s"].min() >= 0
    assert not ((a["level"] == "medium") & (a["medium_s"] <= 0)).any()
    # Budget changes in the final tick do not retroactively extinguish a held frame.
    steady = (np.r_[False, np.diff(a["cap_mA"]) == 0]) & (a["awake"] == 1)
    assert np.all(a["rgb_mA"][steady] <= a["cap_mA"][steady] + 1.0e-5), name
    usb_native = all(
        stage["usb"] == "rilim" or stage["usb"] == "usb100" for stage in spec["stages"]
    )
    if usb_native:
        assert np.max(a["rgb_mA"]) <= 100.00001
        close(
            a["below250_s"].sum(),
            dt * sum(a["awake"]) - 0.01 if a["awake"].max() else 0,
            0.02,
        )
    if name in (
        "desk",
        "under",
        "high",
        "low",
        "cell64",
        "thick",
        "thin",
        "desk75",
        "idle",
        "long",
    ):
        assert h["peaks"]["cell"]["C"] < 40, name
    if name in ("desk", "desk75", "long"):
        assert (
            h["first_timeout_s"] == 900
            and h["first_hot_s"] is None
            and h["first_off_s"] is None
        )
        assert (a["level"][t >= 900] == "low").all()
        assert (a["rgb_mA"][t > 900] <= 100.0001).all()
        assert (a["rgb_mA"][t < 900] > 230).all()
    if name in ("under", "high", "thick", "thin"):
        assert h["first_ended_s"] <= 900
        assert h["first_ended_s"] in (h["first_hot_s"], h["first_timeout_s"])
        assert not (a["level"][t >= 900] == "medium").any()
    if name == "high":
        close(h["total_high_s"], 60)
    if name == "idle":
        close(h["first_standby_s"], 300)
    if name == "t45":
        assert h["first_off_s"] == 0 and a["rgb_mA"].max() == 0
    if name == "t40":
        assert h["first_hot_s"] == 0
    if name == "low":
        assert not (a["level"] != "low").any()
    if name in ("t35under", "t35", "late35low", "uncal35", "t35repeat"):
        assert (
            h["first_hot_s"]
            < h["first_dim_s"]
            < h["first_extinguish_s"]
            < h["first_off_s"]
        )
        assert h["first_dim_timeout_s"] == h["first_extinguish_s"]
        close(h["first_dim_timeout_s"] - h["first_dim_s"], 180)
    close(dt * np.sum(a["high"]), h["total_high_s"])
    close(a["charging_s"].sum(), h["total_charge_s"])
    close(-dt * np.sum(a["ibat_mA"]) / 3600, h["discharge_mAh"])
    close(np.mean(a["rgb_mA"]), h["criteria"]["mean_rgb_mA"])
    close(a["dark_s"].sum(), h["criteria"]["led_off_s"])
    events = h["events"]
    assert events == sorted(events) and all(0 <= e[0] <= end for e in events)

    # A cable session cannot enable RILIM again once it experienced a true thermal trip.
    def count(tag):
        return sum(e == tag for _, e in events)

    assert count("rilim_off") == h["input_exits"]
    assert count("rilim_on") <= sum(z["usb"] == "rilim" for z in spec["stages"])
    if usb_native:
        assert not count("usb_lock_released")
    if name in ("usb", "usb35", "usb_under", "usb_hot", "uncal_usb"):
        assert count("rilim_on") == count("usb_heat_lock") == count("rilim_off") == 1, (
            name
        )
        first = next(v for v, e in events if e == "usb_heat_lock")
        assert a["rgb_mA"][t > math.ceil(first) + dt].max() == 0
    if name == "plug":
        assert count("rilim_on") == count("usb_heat_lock") == 1
    if name == "usb100":
        assert a["rgb_mA"].max() == count("rilim_on") == 0
    lock = False
    for moment, event in events:
        if event == "usb_lock_released":
            assert lock
            lock = False
        if event == "usb_heat_lock":
            assert not lock
            lock = True
        if event == "rilim_on":
            assert not lock
    stamps = {k: next((s for s, e in events if e == k), None) for k in STAGES}
    for k, v in zip(STAGES, STAMPS):
        assert stamps[k] == h[v], (k, v, name)
    vbo = spec["override"]
    feedback = np.maximum(
        a["RT1_C"] + vbo.get("drive.rt1_offset_K", 0.0),
        a["RT2_C"] + vbo.get("drive.rt2_offset_K", 0.0),
    )

    def residual(inflows, outflows, stored):
        flow = sum(a[x] for x in inflows) - sum(a[x] for x in outflows)
        return float(np.max(np.abs(np.cumsum(flow) * dt - a[stored])))

    residuals = dict(
        all_J=residual(
            ["heat_W"],
            ["loss_front_W", "loss_rear_W", "loss_rim_W", "loss_desk_W"],
            "stored_J",
        ),
        device_J=residual(
            ["heat_W"],
            ["loss_front_W", "loss_rear_W", "loss_rim_W", "to_desk_W"],
            "device_stored_J",
        ),
        desk_J=residual(["to_desk_W"], ["loss_desk_W"], "desk_stored_J"),
        cell_J=residual(
            ["cell_W", "cell_from_pcb_W", "cell_from_pcm_W", "cell_from_probes_W"],
            ["cell_to_rear_W"],
            "cell_stored_J",
        ),
        raw_J=float(np.abs(a["energy_error_J"]).max()),
        raw_W=float(np.abs(a["power_error_W"]).max()),
    )
    assert (
        max(residuals.values()) < 1e-5
        and h["max_power_error_W"] < 1e-7
        and h["max_energy_error_J"] < 1e-6
    ), (name, residuals)
    for v in (
        "heat",
        "cell",
        "cell_from_pcb",
        "cell_to_rear",
        "led",
        "u2",
        "edge",
        "to_desk",
    ):
        close(a[v + "_W"].sum() * dt, h["integrals"][v + "_J"], 1.0e-5)
    peak = h["peaks"]["cell"]
    return dict(
        case=name,
        title=spec["title"],
        ambient_C=spec["ambient"],
        soc0_pct=spec["soc"],
        duration_s=end,
        grid=n,
        dt_s=dt,
        gap_mm=h["mesh"]["front_air_mm"],
        cell_C=peak["C"],
        peak_s=peak["t_s"],
        peak_layer=peak["layer"],
        x_mm=peak["x_mm"],
        y_mm=peak["y_mm"],
        cell_end_C=a["cell_C"][-1],
        margin_C=40 - peak["C"],
        first40_s=h["first_40C"].get("cell"),
        surface_C=h["peaks"]["surface"]["C"],
        sensor_C=feedback.max(),
        **{
            k + "_C": h["peaks"][k]["C"]
            for k in (
                "core",
                "pcb",
                "pcm",
                "RT1",
                "RT2",
                "TS",
                "CE",
                "U2",
                "led",
                "rear",
                "front",
            )
        },
        **{k + "_s": v for k, v in stamps.items()},
        first_medium_s=next((s for s, e in events if e == "medium_ended"), None),
        cable_lock_s=next((s for s, e in events if e == "usb_heat_lock"), None),
        cable_release_s=next((s for s, e in events if e == "usb_lock_released"), None),
        rilim_entries=count("rilim_on"),
        cable_locks=count("usb_heat_lock"),
        high_s=h["total_high_s"],
        lit_s=round(end - a["dark_s"].sum(), 3),
        mean_rgb_mA=a["rgb_mA"].mean(),
        max_interval_rgb_mA=a["rgb_mA"].max(),
        min_cap_mA=int(a["cap_mA"].min()),
        at250_s=a["at250_s"].sum(),
        below250_s=a["below250_s"].sum(),
        charge_s=h["total_charge_s"],
        discharge_mAh=h["discharge_mAh"],
        end_soc_pct=a["soc_pct"][-1],
        last_level=a["level"][-1],
        **{
            k + "_W": np.mean(a[k + "_W"])
            for k in (
                "heat",
                "led",
                "u2",
                "cell",
                "cell_from_pcb",
                "cell_to_rear",
                "edge",
                "to_desk",
            )
        },
    ), residuals


def save_history(z, key, a):
    f = io.StringIO(newline="")
    out = csv.writer(f, lineterminator="\n")
    out.writerow(REFCOLS)
    for i in range(len(a["t_s"])):
        out.writerow(
            [a[k][i] if k in WORDS else format(a[k][i], ".10g") for k in REFCOLS]
        )
    z.writestr(key + ".csv", f.getvalue().encode())


def open_archive(path, mode):
    return zipfile.ZipFile(
        path, mode, compression=zipfile.ZIP_DEFLATED, compresslevel=6
    )


def frames(src, key, h, a):
    with np.load(src) as data:
        for k, arr in data.items():
            assert arr.shape == (84, 84)
            assert arr.dtype == np.int16
            i = int(h["peaks"]["cell"]["t_s"]) - 1
            assert abs(arr.max() / 100 - a[k + "_C"][i]) <= 0.005001
            assert arr.min() == -32768
        assert (
            abs(
                max(data[v].max() for v in ("skinA", "skinB", "core")) / 100
                - h["peaks"]["cell"]["C"]
            )
            <= 0.005001
        )


def norm(data):
    # Remove very similar per-case geometry rows from the compact report only.
    return {k: v for k, v in data.items() if k not in ("keyframes",)}


def reference_signature():
    """The published histories predate D. Newly recorded histories use D."""
    current = fingerprint()
    if filedata(REF / "audit.json")["signature"] == current:
        return current
    return fingerprint(archived=True)


def verify(root, record=False, subset=False):
    check_inputs()
    check()
    sig = fingerprint() if root else reference_signature()
    baseline = REF / "histories.zip"
    if record and not root:
        raise ValueError("A full study is required to record new values")
    if subset and not root:
        raise ValueError("Subset checking requires a local output path")
    stats = {}
    station = []
    fine = []
    all_rows = {}
    meta = {}
    raw = None if root else open_archive(baseline, "r")
    if raw:
        assert raw.testzip() is None
        from collections import Counter

        assert Counter(raw.namelist()) == Counter(
            [k + ".csv" for k in [*CASES, *REGRESSION]]
            + [k + ".npz" for k in DETAIL]
            + ["reports.json"]
        )
        meta = json.loads(raw.read("reports.json"))
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "histories.zip"
        new = open_archive(archive, "w") if record else None
        count = 0
        for key in [*CASES, *REGRESSION]:
            if root:
                path = Path(root) / key
                if subset and not (path / "run.json").exists():
                    continue
                h = norm(filedata(path / "run.json"))
                with gzip.open(path / "history.csv.gz", "rt", newline="") as f:
                    a = read_series(f)
            else:
                h = meta[key]
                with raw.open(key + ".csv") as f:
                    a = read_series(io.TextIOWrapper(f, newline=""))
            count += len(a["t_s"])
            row, err = checks(h, a, sig)
            all_rows[key] = row
            if new:
                save_history(new, key, a)
                meta[key] = h
            if key in DETAIL:
                buf = (
                    (path / "fields.npz").read_bytes()
                    if root
                    else raw.read(key + ".npz")
                )
                frames(io.BytesIO(buf), key, h, a)
                if new:
                    new.writestr(key + ".npz", buf)
            (station if key in CASES else fine).append(row)
            stats[key] = err
            print(
                key,
                round(row["cell_C"], 3),
                "°C •",
                round(row["lit_s"], 1),
                "s lit",
                flush=True,
            )
        if new:
            new.writestr("reports.json", pack_json(meta))
            new.close()
        if raw:
            raw.close()
        if subset:
            print("Partial audit, no reference updated", len(station), len(fine))
            return
        assert len(station) == len(CASES) and len(fine) == len(REGRESSION)
        for q in fine:
            ref = all_rows[REGRESSION[q["case"]][0]]
            for name in (
                "cable_lock_s",
                "cell_C",
                "surface_C",
                "pcb_C",
                "sensor_C",
                "lit_s",
                "hot_s",
                "dim_s",
                "overheat_s",
            ):
                q["delta_" + name] = (
                    q[name] - ref[name]
                    if q[name] is not None and ref[name] is not None
                    else None
                )
        audit = dict(
            signature=sig,
            scenarios=len(station),
            checks=len(fine),
            fields=len(DETAIL),
            steps=count,
            errors={e: max(stats[k][e] for k in stats) for e in stats["desk"]},
            max_cell_delta_C=max(abs(v["delta_cell_C"]) for v in fine),
            max_light_delta_s=max(abs(v["delta_lit_s"]) for v in fine),
        )
        outputs = {
            "summary.csv": as_csv(station),
            "resolution.csv": as_csv(fine),
            "audit.json": pack_json(audit),
        }
        if record:
            import shutil

            shutil.copyfile(archive, baseline)
            for k, v in outputs.items():
                (REF / k).write_bytes(v)
        elif not root:
            for k, v in outputs.items():
                assert (REF / k).read_bytes() == v, k
        else:
            for k, v in outputs.items():
                if not k.endswith(".csv"):
                    continue
                for t, b in zip(
                    csv.DictReader(io.StringIO(v.decode("utf-8-sig"))),
                    csv.DictReader((REF / k).open(encoding="utf-8-sig")),
                    strict=True,
                ):
                    for col, num in t.items():
                        if num == b[col]:
                            continue
                        close(float(num), float(b[col]), 0.0001)
        print(json.dumps(audit, indent=2))
    return audit


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="?")
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument("--record", action="store_true")
    opt.add_argument("--subset", action="store_true")
    x = parser.parse_args()
    verify(x.results, x.record, x.subset)
