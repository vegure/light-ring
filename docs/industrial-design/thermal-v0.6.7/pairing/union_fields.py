"""Package synchronized v0.6.7 maps from ensemble + supplementary outputs. No interpolated maps."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np

import check
import pack
from union import POSES, VARIANTS, require, validate, saved

HERE = Path(__file__).resolve().parent


def match_extras(folder, row):
    # Compare rounded per-layer maxima with the unaltered one-second output.
    with (folder / "history.csv").open(newline="", encoding="utf-8") as f:
        history = list(csv.DictReader(f))
    with np.load(folder / "maps.npz") as z:
        frame = z["centi_C"][np.searchsorted(z["times_s"], row["added_s"])]
    start = 0
    err = 0.0
    with np.load(folder / "grid.npz") as masks:
        for layer in pack.LAYERS:
            end = start + np.count_nonzero(masks[layer])
            reference = np.array(
                [float(history[t - 1][layer + "_C"]) for t in row["added_s"]]
            )
            err = max(
                err, float(np.abs(frame[:, start:end].max(1) * 0.01 - reference).max())
            )
            start = end
    require(start == frame.shape[1] and err <= 0.00501, "extra snapshot precision")
    return err


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("solver", type=Path)
    p.add_argument("ensemble", type=Path)
    p.add_argument("supplement", type=Path)
    p.add_argument("out", type=Path, help="new directory for page assets")
    p.add_argument("--node", default="node")
    p.add_argument(
        "--reference", type=Path, help="optional, check original unpaired files"
    )
    p.add_argument(
        "--report", type=Path, help="optional, new JSON file outside page assets"
    )
    args = p.parse_args()
    require(
        not any(
            args.out.resolve().is_relative_to(x.resolve())
            for x in (args.ensemble, args.supplement, HERE / "public")
        ),
        "choose a new output path",
    )
    cases = json.loads((args.solver / "cases.json").read_text())
    require(len({c["id"] for c in cases}) == 16, "expected 16 cases")
    summaries = json.loads((args.supplement / "checks.json").read_text())
    args.out.mkdir(exist_ok=False, parents=True)
    shutil.copyfile(HERE / "public" / "field.js", args.out / "field.js")
    stats = {
        "method": "run.simulate dt=1 custom_times=union, no interpolation",
        "files": {},
    }
    pairs = []
    changed = frames = extra = old = rows = 0
    err = 0.0
    for pose in POSES:
        for case in cases:
            name = case["id"]
            require(name.isidentifier() and name.isascii(), "case ID")
            paths = {v: args.ensemble / pose / v / name for v in VARIANTS}
            times = {v: saved(src) for v, src in paths.items()}
            target = sorted(set.union(*times.values()))
            added = {}
            for v, src in paths.items():
                if times[v] == set(target):
                    continue
                fresh = args.supplement / pose / v / name
                row = validate(src, fresh, target)
                require(
                    json.loads(json.dumps(row)) in summaries,
                    "unverified supplementary file",
                )
                err = max(err, match_extras(fresh, row))
                added[v] = row["added_s"]
                old += row["original"]
                rows += row["history_rows"]
                extra += len(row["added_s"])
                paths[v] = fresh
            changed += int(bool(added))
            blob, meta = pack.pair(case, pose, paths)
            require(meta["times"] == [target, target], "paired timestamps")
            frames += 2 * len(target)
            asset = Path("fields") / pose / (name + ".bin")
            if not added and args.reference:
                require(
                    (args.reference / asset).read_bytes() == blob,
                    "unrelated payload changed",
                )
            path = args.out / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            stats["files"][asset.as_posix()] = {
                "count_each": len(target),
                "extra_s": added,
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
            }
            d = dict(id=name, pose=pose)
            for v, src in paths.items():
                d[v] = check.original(src, case)
            pairs.append(d)
    require(len(pairs) == 32, "expected 32 pairs")
    data = json.dumps(dict(layers=check.LAYERS, pairs=pairs))
    subprocess.run(
        [args.node, HERE / "check.cjs", args.out], text=True, input=data, check=True
    )
    stats["summary"] = dict(
        pairs=len(pairs),
        changed_pairs=changed,
        recomputed=len(summaries),
        extra_frames=extra,
        original_frames_compared=old,
        history_rows_compared=rows,
        extra_layer_peak_error_C=err,
        frames=frames,
        layer_frames=14 * frames,
        total_bytes=sum(p.stat().st_size for p in args.out.rglob("*") if p.is_file()),
    )
    if args.report:
        with args.report.open("x", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
            f.write("\n")
    print(stats["summary"])


if __name__ == "__main__":
    main()
