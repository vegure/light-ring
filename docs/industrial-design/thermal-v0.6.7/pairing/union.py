"""v0.6.7 paired snapshot union. Recompute only sides missing a requested time."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy

for name in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[name] = "1"

import numpy as np  # noqa: E402 (set BLAS limits before importing NumPy)

POSES = ("flat", "standing")
VARIANTS = ("closed", "vent")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def saved(path):
    with np.load(path / "maps.npz", allow_pickle=False) as z:
        ts = z["times_s"]
    require(np.array_equal(ts, ts.astype(int)) and (np.diff(ts) > 0).all(), "time grid")
    return set(ts.astype(int).tolist())


def plan(solver, original):
    cases = json.loads((solver / "cases.json").read_text())
    rows = []
    for c in cases:
        name = c["id"]
        require(name.isidentifier() and name.isascii(), "unexpected case ID")
        for pose in POSES:
            axes = {v: saved(original / pose / v / name) for v in VARIANTS}
            targets = set.union(*axes.values())
            for variant, times in axes.items():
                if times != targets:
                    rows.append((pose, variant, name, sorted(targets)))
    return sorted(rows, key=lambda v: (v[2] != "corner", -v[3][-1], v[2], v[0], v[1]))


def same(a, b, label):
    require(
        a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes(), label
    )


def validate(src, dst, target):
    for k in ("history.csv", "params.json"):
        require((src / k).read_bytes() == (dst / k).read_bytes(), k)
    x, y = (json.loads((path / "run.json").read_text()) for path in (src, dst))
    require(x == y, "run.json")
    for k in ("grid.npz", "sources.npz"):
        with np.load(src / k) as a, np.load(dst / k) as b:
            require(a.files == b.files, k)
            for key in a.files:
                same(a[key], b[key], k + "." + key)
    added = sorted(set(target) - saved(src))
    with np.load(src / "maps.npz") as a, np.load(dst / "maps.npz") as b:
        require(
            a.files == b.files and b["times_s"].tolist() == target, "snapshot union"
        )
        old_indices = np.searchsorted(b["times_s"], a["times_s"])
        for key in a.files:
            same(a[key], b[key][old_indices], "maps.npz." + key)
        require(
            b["centi_C"].dtype == np.int16 and b["centi_C"].shape[1] == 47330, "centi_C"
        )
        original_frames = len(old_indices)
        hashes = {}
        for sec in added:
            frame = b["centi_C"][target.index(sec)].astype("<i2")
            hashes[sec] = hashlib.sha256(frame).hexdigest()
    return {
        "case": x["id"],
        "pose": x["mesh"]["pose"],
        "variant": x["mesh"]["variant"],
        "original": original_frames,
        "added_s": added,
        "history_rows": x["duration_s"],
        "history_sha256": hashlib.sha256(
            (src / "history.csv").read_bytes()
        ).hexdigest(),
        "added_centi_C_sha256": hashes,
    }


def solve(job):
    solver, original, out, args = job
    pose, variant, name, times = args
    folder = Path(pose) / variant / name
    print("Replay", folder, sorted(set(times) - saved(original / folder)), flush=True)
    sys.path.insert(0, str(solver))
    from run import CASES, Mesh, parameters, simulate

    spec = deepcopy(CASES[name])
    spec.setdefault("override", {}).update({"case.pose": pose, "case.variant": variant})
    simulate(
        Mesh(parameters(spec["override"])),
        spec,
        dt=1.0,
        folder=(out / folder).parent,
        save_maps=True,
        custom_times=times,
    )
    row = validate(original / folder, out / folder, times)
    print("Exact match", folder, flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solver", type=Path)
    parser.add_argument("ensemble", type=Path)
    parser.add_argument(
        "supplement", type=Path, help="new directory for supplementary results"
    )
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    solver, original, out = (
        p.resolve() for p in (args.solver, args.ensemble, args.supplement)
    )
    require(
        not out.is_relative_to(original), "Use an independent supplementary directory"
    )
    jobs = plan(solver, original)
    print(len(jobs), "sides need extra frames", flush=True)
    if args.verify_only:
        records = []
        for pose, variant, name, times in jobs:
            folder = Path(pose) / variant / name
            records.append(validate(original / folder, out / folder, times))
        cached = json.loads((out / "checks.json").read_text())
        require(json.loads(json.dumps(records)) == cached, "summary mismatch")
    else:
        out.mkdir(parents=True, exist_ok=False)
        with ProcessPoolExecutor(args.jobs) as pool:
            records = list(pool.map(solve, [(solver, original, out, j) for j in jobs]))
        (out / "checks.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n"
        )
    print(
        "old",
        sum(r["original"] for r in records),
        "added",
        sum(len(r["added_s"]) for r in records),
        "history rows",
        sum(r["history_rows"] for r in records),
        flush=True,
    )


if __name__ == "__main__":
    main()
