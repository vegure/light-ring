"""Re-run both reference seeds and all tolerance cases against a newly built scene."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "enclosure/product/v0.6.10/optics"
REFERENCE = SOURCE / "data"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(work):
    generated = work / "data"
    require({p.name for p in generated.iterdir()} == {p.name for p in REFERENCE.iterdir()}, "data files")
    arrays = 0
    for expected in sorted(REFERENCE.iterdir()):
        path = generated / expected.name
        if path.suffix == ".npz":
            with (
                np.load(path, allow_pickle=False) as candidate,
                np.load(expected, allow_pickle=False) as prior,
            ):
                require(sorted(prior.files) == sorted(candidate.files), path.name)
                for field in prior.files:
                    a, b = prior[field], candidate[field]
                    require(a.dtype == b.dtype and np.array_equal(a, b), f"{path.name} {field}")
                    arrays += 1
        elif expected.name == "inputs.json":
            # Container timestamps/compression do not change physical arrays.
            a, b = [json.loads(p.read_bytes()) for p in (path, expected)]
            for m, base in ((a, generated), (b, REFERENCE)):
                for name, value in m.pop("results_sha256").items():
                    require(sha(base / name) == value, name)
            require(a == b, "optical input identity")
        else:
            require(path.read_bytes() == expected.read_bytes(), expected.name)
    with (generated / "ledger.csv").open() as f:
        rows = list(csv.DictReader(f))
    with (generated / "summary.csv").open() as f:
        cases = list(csv.DictReader(f))
    emitters = {f"D{ref}" for ref in range(101, 177)}
    require(len(rows) == 2432 and len(cases) == 32 and len({r["case"] for r in cases}) == 32, "cases")
    for case in cases:
        lamps = [r for r in rows if r["case"] == case["case"]]
        require(len(lamps) == 76 and {r["reference"] for r in lamps} == emitters, case["case"])
        require(sum(int(r["emitted"]) for r in lamps) == int(case["paths"]), "case paths")
    for row in rows:
        require(
            sum(
                int(row[k])
                for k in (
                    "outer",
                    "middle",
                    "inner",
                    "centre",
                    "stray",
                    "polymer",
                    "baffle",
                    "other",
                    "limit",
                    "lost",
                )
            )
            == int(row["emitted"]),
            "ray accounting",
        )
    total = sum(int(row["emitted"]) for row in rows)
    require(total == 131328000 and arrays == 70, "full optical run required")
    require(sha(work / "bench.html") == sha(SOURCE / "bench.html"), "optical bench")
    same = []
    for before in (SOURCE / "images").glob("*.png"):
        with Image.open(before) as a, Image.open(work / "images" / before.name) as b:
            require(a.size == b.size, before.name)
            same.append(np.array_equal(np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))))
    require(len(same) == 4 and all(same), "four pixel-identical optical charts required")
    return {
        "cases": len(cases),
        "paths": total,
        "arrays": arrays,
        "ledger": len(rows),
        "unresolved": sum(int(row["unresolved"]) for row in cases),
        "same_chart_pixels": int(sum(same)),
        "nominal": cases[0],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=4)
    args = parser.parse_args()
    out, scene = args.out.resolve(), args.scene.resolve()
    require(__debug__ and not out.is_relative_to(ROOT), "keep asserts, build outside checkout")
    out.mkdir(parents=True)
    data = out / "data"
    for name, params in (
        ("simulate", ["--scene", scene, "--out", data, "--jobs", args.jobs]),
        ("verify", ["--data", data, "--scene", scene, "--jobs", args.jobs]),
        ("report", ["--data", data, "--out", out]),
    ):
        subprocess.run(
            [sys.executable, "-B", SOURCE / f"{name}.py", *map(str, params)], check=True, cwd=out
        )
    result = compare(out)
    shutil.copyfile(SOURCE / "check_bench.cjs", out / "check_bench.cjs")
    subprocess.run(["node", "check_bench.cjs"], cwd=out, check=True, timeout=480)
    result.update(status="PASS", version="v0.6.10")
    (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
