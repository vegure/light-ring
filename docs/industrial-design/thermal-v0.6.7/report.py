"""Read completed runs and audit maps, sources and energy before comparison."""

import argparse
import csv
import json
from pathlib import Path
from run import MAPS, HOT, write_table
from suite import POSES, VARIANTS, ORDER
import numpy as np


def audit(folder):
    result = json.loads((folder / "run.json").read_text())
    params = json.loads((folder / "params.json").read_text())
    case = params["case"]
    m = result["mesh"]
    pose, variant = case["pose"], case["variant"]
    key = result["id"]
    rows = list(csv.DictReader((folder / "history.csv").open()))

    def series(k):
        return np.array([float(r[k]) for r in rows])

    assert len(rows) == result["duration_s"] and np.array_equal(
        series("t_s"), np.arange(1, len(rows) + 1)
    )
    assert (
        np.max(
            np.abs(
                series("heat_W")
                - (series("usb_W") - series("chemical_W") - series("escape_W"))
            )
        )
        < 1e-7
    )
    assert (
        np.max(
            np.abs(
                series("heat_W")
                - sum(
                    series(k + "_W")
                    for k in [
                        "led",
                        "absorbed",
                        "u2",
                        "u4",
                        "u6",
                        "path",
                        "pcm",
                        "cell",
                        "u15",
                    ]
                )
            )
        )
        < 1e-7
    )
    out = sum(series("loss_" + k + "_W") for k in ["front", "rear", "rim"]) + series(
        "vent_W"
    )
    error = np.cumsum(series("heat_W") - out) - series("stored_J")
    assert np.max(np.abs(error)) < 1e-5
    assert np.max(np.abs(series("energy_error_J"))) < 1e-5
    assert result["max_power_error_W"] < 1e-7
    assert np.max(series("flow_L_min")) >= 0
    if variant == "closed" or key == "blocked":
        assert not series("flow_L_min").any() and not series("vent_W").any()
    with np.load(folder / "sources.npz") as s:
        assert s["keys"].size == s["W"].shape[1] and s["W"].shape[0] == len(rows)
        assert np.max(np.abs(s["W"].sum(1) - series("heat_W"))) < 1e-7
    with np.load(folder / "grid.npz") as g, np.load(folder / "maps.npz") as mps:
        t = mps["times_s"].astype(int)
        maps = mps["centi_C"]
        assert maps.shape == (t.size, sum(g[k].sum() for k in MAPS))
        assert set(range(0, len(rows) + 1, 30)) <= set(t)
        assert np.all(maps[0] == result["spec"]["ambient"] * 100)
        assert (
            np.max(
                np.abs(mps["led_centi_C"][1:].max(1) / 100 - series("led_C")[t[1:] - 1])
            )
            < 0.005001
        )
        j = 0
        for k in MAPS:
            count = g[k].sum()
            maxT = maps[1:, j : j + count].max(1) / 100
            assert np.max(np.abs(maxT - series(k + "_C")[t[1:] - 1])) < 0.005001
            j += count
    tab = dict(
        case=key,
        title=result["title"],
        pose=pose,
        variant=variant,
        ambient_C=result["spec"]["ambient"],
        seconds=len(rows),
    )
    for k in HOT:
        p = result["peaks"][k]
        assert abs(series(k + "_C").max() - p["C"]) < 1e-7
        tab[k + "_C"] = p["C"]
        tab[k + "_s"] = p["t_s"]
    for k in [
        "first_hot_s",
        "first_standby_s",
        "first_off_s",
        "first_ce_cut_s",
        "input_derates",
        "total_high_s",
        "total_charge_s",
        "discharge_mAh",
    ]:
        tab[k] = result[k]
    for k in ["cell", "surface", "core"]:
        tab[k + "_40_s"] = result["first_40C"].get(k)
    for k in [
        "heat",
        "usb",
        "chemical",
        "escape",
        "led",
        "absorbed",
        "u2",
        "u4",
        "u6",
        "pcm",
        "cell",
        "path",
        "loss_front",
        "loss_rear",
        "loss_rim",
        "vent",
    ]:
        tab[k + "_J"] = result["integrals"][k + "_J"]
    tab.update(
        stored_J=result["final_stored_J"],
        max_flow_mL_min=series("flow_L_min").max() * 1000,
        max_vent_mW=series("vent_W").max() * 1000,
        nodes=m["nodes"],
        capacity_J_K=m["capacity_J_K"],
        soc_end_pct=series("soc_pct")[-1],
        max_error_J=result["max_energy_error_J"],
        max_error_W=result["max_power_error_W"],
    )
    return tab, result


def pair(a, b):
    assert (
        a["case"] == b["case"]
        and a["pose"] == b["pose"]
        and a["variant"] == "closed"
        and b["variant"] == "vent"
    )
    tab = dict(case=a["case"], title=a["title"], pose=a["pose"])
    for key in [
        "pcb_C",
        "cell_C",
        "core_C",
        "surface_C",
        "front_C",
        "rear_C",
        "led_C",
        "U2_C",
        "RT1_C",
        "RT2_C",
        "CE_C",
        "TS_C",
        "heat_J",
        "vent_J",
        "total_high_s",
        "input_derates",
        "first_hot_s",
        "first_ce_cut_s",
    ]:
        x, y = a[key], b[key]
        tab["closed_" + key] = x
        tab["vent_" + key] = y
        tab["delta_" + key] = y - x if x is not None and y is not None else None
    return tab


def phase_gap(name, pose, folders):
    """Peak-of-difference and difference-of-peaks answer different questions."""
    row = dict(case=name, pose=pose)
    records = [list(csv.DictReader((d / "history.csv").open())) for d in folders]
    for key in ("pcb_C", "U2_C", "cell_C", "surface_C", "heat_W"):
        a, b = (np.array([float(v[key]) for v in rows]) for rows in records)
        change = b - a
        row["min_" + key] = change.min()
        row["min_" + key + "_at_s"] = change.argmin().item() + 1
        row["max_" + key] = change.max()
        row["max_" + key + "_at_s"] = change.argmax().item() + 1
    row["seconds_different_RILIM"] = sum(
        abs(float(a["rilim"]) - float(b["rilim"])) > 1e-8 for a, b in zip(*records)
    )
    return row


def report(root, partial=False):
    rows, pairs, hits, events = [], [], [], []
    timing = []
    for name in ORDER:
        for pose in POSES:
            folders = [root / pose / v / name for v in VARIANTS]
            if partial and not all(
                (f / "sources.npz").exists() and (f / "maps.npz").exists()
                for f in folders
            ):
                continue
            records = [audit(f) for f in folders]
            timing.append(phase_gap(name, pose, folders))
            a, b = records
            assert a[1]["spec"]["stages"] == b[1]["spec"]["stages"]
            assert (
                a[1]["spec"]["soc"] == b[1]["spec"]["soc"]
                and a[0]["ambient_C"] == b[0]["ambient_C"]
            )
            for tab, record in records:
                rows.append(tab)
                hits.append(
                    dict(
                        case=name,
                        pose=pose,
                        variant=tab["variant"],
                        peaks=record["peaks"],
                    )
                )
                events.append(
                    dict(
                        case=name,
                        pose=pose,
                        variant=tab["variant"],
                        events=record["events"],
                    )
                )
            pairs.append(pair(a[0], b[0]))
    write_table(timing, root / "timing.csv")
    write_table(rows, root / "summary.csv")
    write_table(pairs, root / "pairs.csv")
    for k, d in (("hotspots", hits), ("events", events)):
        (root / (k + ".json")).write_text(
            json.dumps(d, ensure_ascii=False, indent=1) + "\n"
        )
    print(
        len(rows),
        "runs,",
        len(pairs),
        "pairs, balance max J",
        max(x["max_error_J"] for x in rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    report(args.root, args.partial)
