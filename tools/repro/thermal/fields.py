"""Replay the new transient heat loads on a fresh mesh, following v0.6.8 fields.py.

Each source vector is exactly the post-control, time-averaged power used in
the transient step. No second controller or interpolation is used here.
"""

from __future__ import annotations

import argparse
import csv
import gzip
from pathlib import Path
import sys

import numpy as np

from common import LAYERS, REF, THERMAL, read_json, require, sha


def reconstruct(source, summary, seconds):
    from run import Mesh, parameters

    spec = summary["spec"]
    dt = summary["dt_s"]
    steps = round(seconds / dt)
    require(0 < seconds <= summary["duration_s"] and seconds == steps * dt, "Invalid replay time")
    mesh = Mesh(parameters(spec["override"]), summary["mesh"]["n_xy"])
    mesh.prepare(dt)
    with np.load(source, allow_pickle=False) as data:
        require(data["keys"].tolist() == mesh.keys, "Heat-source names or order changed")
        powers = data["W"]
    require(
        powers.shape == (round(summary["duration_s"] / dt), len(mesh.keys))
        and np.isfinite(powers).all(),
        "Source matrix",
    )
    energy = float(powers.sum()) * dt
    require(abs(energy - summary["integrals"]["heat_J"]) < 1e-7, "Heat-source energy")
    ambient = float(spec["ambient"])
    temp = np.zeros(mesh.size)
    err = 0.0
    for vector in powers[:steps]:
        temp, _, residual = mesh.step(temp, vector, ambient)
        require(abs(residual) < 1e-7, "Replay heat balance")
        err = max(err, abs(float(residual)))
    temp += ambient
    require(np.isfinite(temp).all(), "Nonfinite replay temperatures")
    audit = dict(
        source_channels=len(mesh.keys),
        source_frames=len(powers),
        replayed_steps=steps,
        replay_time_s=seconds,
        total_heat_J=energy,
        max_residual_W=err,
        ambient_C=ambient,
    )
    return mesh, temp, audit


def field(mesh, temp, name, expected_peak):
    idx = mesh.idx[name]
    mask = mesh.grids[name] >= 0
    require(np.array_equal(mesh.grids[name][mask], idx), f"{name} node indexing")
    values = temp[idx]
    require(abs(float(values.max()) - expected_peak) < 1e-6, f"{name} peak")
    return mask, values


def validate(folder, summary, rows, destination):
    """Verify all 14 layer masks and centidegrees at the cell peak, publish eight."""
    from run import MAPS

    peak = summary["peaks"]["cell"]
    source = folder / "sources.npz"
    mesh, temp, audit = reconstruct(source, summary, peak["t_s"])
    require(mesh.p == read_json(folder / "params.json"), "Replay parameters")
    row = rows[audit["replayed_steps"] - 1]
    require(row["t_s"] == peak["t_s"], "Replay row")
    fields = {}
    active = 0
    with np.load(folder / "maps.npz") as maps, np.load(folder / "grid.npz") as grid:
        (frame,) = np.flatnonzero(maps["times_s"] == peak["t_s"])
        snapshot = maps["centi_C"][frame]
        for name in MAPS:
            mask, values = field(mesh, temp, name, row[name + "_C"])
            require(np.array_equal(mask, grid[name]), f"{name} replay mask")
            quantized = np.rint(values * 100).astype(np.int16)
            require(
                np.array_equal(quantized, snapshot[active : active + len(values)]),
                f"{name} replay field changed",
            )
            active += len(values)
            if name in LAYERS:
                image = np.full(mask.shape, -32768, dtype=np.int16)
                image[mask] = quantized
                fields[name] = image
        require(active == len(snapshot) and fields.keys() == set(LAYERS), "Replay extent")
    require(abs(float(temp[mesh.cells].max()) - peak["C"]) < 1e-6, "Replayed cell peak")
    np.savez_compressed(destination / "fields.npz", **fields)
    source.rename(destination / "sources.npz")
    audit.update(
        source_sha256=sha(destination / "sources.npz"),
        cell_peak_C=peak["C"],
        layer_nodes_checked=active,
        layer_masks_checked=len(MAPS),
        archived_layers=len(fields),
    )
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--seconds", type=float, help="Defaults to the cell peak")
    parser.add_argument("--out", required=True, type=Path, help="New unrounded Celsius NPZ")
    args = parser.parse_args()
    require(__debug__, "Do not use Python -O")
    model = args.study / "model" / THERMAL
    for path in (*REF.glob("*.py"), REF / "control_bridge.c"):
        require(sha(path) == sha(model / path.name), f"Staged source changed {path.name}")
    sys.path.insert(0, str(model.resolve()))
    from bench import DETAIL, fingerprint, spec_for, check_inputs
    from run import MAPS

    check_inputs()
    require(args.case in DETAIL, "Choose one of the detailed cases")
    folder = args.study / "runs" / args.case
    summary = read_json(folder / "run.json")
    source = folder / "sources.npz"
    record = read_json(folder / "replay.json")
    spec, n, dt = spec_for(args.case)
    require(
        summary["signature"] == fingerprint()
        and summary["spec"] == spec
        and summary["dt_s"] == dt
        and summary["mesh"]["n_xy"] == n
        and sha(source) == record["source_sha256"],
        "Replay input changed",
    )
    seconds = args.seconds if args.seconds is not None else summary["peaks"]["cell"]["t_s"]
    mesh, temp, audit = reconstruct(source, summary, seconds)
    with gzip.open(folder / "history.csv.gz", "rt", encoding="utf-8", newline="") as f:
        row = next(r for r in csv.DictReader(f) if float(r["t_s"]) == seconds)
    images = {}
    for name in MAPS:
        mask, values = field(mesh, temp, name, float(row[name + "_C"]))
        images[name] = np.full(mask.shape, np.nan)
        images[name][mask] = values
    with args.out.open("xb") as f:
        np.savez_compressed(f, time_s=seconds, **images)
    print(
        f"{args.case} at {seconds:g} s, {audit['source_channels']} channels, {len(images)} layers"
    )


if __name__ == "__main__":
    main()
