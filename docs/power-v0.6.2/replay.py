"""Compile the actual Light Ring core and compare or refresh the v0.6.2 RGB replay.

Run from any directory. In docs/power-v0.6.2/, python3 replay.py finds firmware/
in the same repository. Else pass --firmware /path/to/firmware. Default mode
checks the reference CSV and hashes without modifying them. Use --write only
to regenerate these two files after reviewing changes to the firmware.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CSV = HERE / "frames.csv"
MANIFEST = HERE / "firmware.json"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inputs(root):
    files = [root / name for name in ("CMakeLists.txt", "sdkconfig.defaults",
             "main/CMakeLists.txt", "main/Kconfig.projbuild", "components/core/CMakeLists.txt")]
    for subdir in ("main", "components/core"):
        files.extend(p for p in (root / subdir).rglob("*") if p.suffix in {".c", ".h"})
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(files)}


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == 169 and len(rows[0]) == 28, "unexpected replay schema")
    index = {}
    for row in rows:
        name = row["scenario"]
        request, cap = int(row["level"]), int(row["source_cap_mA"])
        key = name, request, cap
        require(key not in index, f"duplicate key {key}")
        index[key] = row
        low, mean, high = [float(row[c + "_mA"]) for c in ("min", "mean", "max")]
        rings = sum(float(row[x + "_mean_mA"]) for x in ("outer", "middle", "inner"))
        require(0 <= low <= mean <= high <= cap and abs(rings - mean) < 0.000003, key)
        require(0 <= float(row["VLED_duty"]) <= 1, key)
        frames, boost = int(row["frames20ms"]), int(row["boost_frames20ms"])
        require(0 <= boost <= min(frames, 3000), key)
        if row["external"] == "1":
            require(cap <= 100 and boost == 0, key)
        if row["profile"] == "double_tap_60s":
            require(request == 2 and frames == boost == 3000 and cap == 500, key)
        elif name != "high_idle":
            require(not boost, key)
        if name.startswith("compass"):
            require(high <= 100 and not boost, key)
        if request == 2 and not boost:
            require(row["actual_level_start"] == row["actual_level_end"] == "1", key)
    first = index["rainbow", 2, 500]
    second = index["rainbow_after_boost", 1, 500]
    require(first["boost_frames20ms"] == second["frames20ms"] == "3000", "incorrect windows")
    require(float(first["mean_mA"]) > 490 and float(second["max_mA"]) <= 250,
            "double tap did not time out into medium")
    require(index["high_idle", 2, 500]["boost_frames20ms"] == "3000", "boost duration changed")
    for name, level, cap in [("high_idle", 2, 500), ("mid_idle", 1, 500), ("usb_idle", 1, 100),
                             ("wake_motion", 1, 500)]:
        require(index[name, level, cap]["sleep_request"] == "1", f"{name} never slept")
    require(index["usb100_none", 1, 0]["sleep_request"] == "0", "USB-only idle slept")
    require(float(index["usb100_battery", 1, 30]["mean_mA"]) > 0, "USB100 battery branch absent")
    require(float(index["rilim", 1, 100]["mean_mA"]) > 90, "RILIM branch absent")
    return index


def compare(reference, actual):
    require(reference.keys() == actual.keys(), "scenario keys changed")
    for key, ref in reference.items():
        row = actual[key]
        require(list(ref) == list(row), "CSV columns changed")
        for field, value in ref.items():
            found = row[field]
            if found == value:
                continue
            # Small libm differences are possible between host CPU families.
            require(field not in ("profile", "scenario") and
                    math.isclose(float(value), float(found), abs_tol=2e-4, rel_tol=0),
                    f"{key} {field}: expected {value}, found {found}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=HERE.parents[1] / "firmware")
    parser.add_argument("--write", action="store_true", help="refresh CSV and input hashes")
    args = parser.parse_args()
    root = args.firmware.resolve()
    sources = inputs(root)
    if not args.write:
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
        changed = [key for key in sorted(expected.keys() | sources.keys())
                   if expected.get(key) != sources.get(key)]
        require(not changed, f"firmware differs from baseline: {', '.join(changed)}")
    with tempfile.TemporaryDirectory(prefix="lr-frames-") as work:
        tmp = Path(work)
        core = root / "components/core"
        executable = tmp / "sim"
        output = tmp / CSV.name
        compile_args = shlex.split(os.environ.get("CC", "cc")) + [
            "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-UNDEBUG",
            "-I", str(core / "include"), str(HERE / "sim.c"),
            *map(str, sorted((core / "src").glob("*.c"))), "-lm", "-o", str(executable)]
        env = dict(os.environ, TMPDIR=work, LC_ALL="C")
        subprocess.run(compile_args, cwd=tmp, env=env, check=True)
        with output.open("wb") as stream:
            subprocess.run([str(executable)], stdout=stream, cwd=tmp, env=env, check=True)
        actual = read(output)
        require(inputs(root) == sources, "firmware modified during replay")
        if args.write:
            CSV.write_bytes(output.read_bytes())
            MANIFEST.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
        compare(read(CSV), actual)
        print(f"PASS: {len(actual)} scenarios, {sum(int(r['frames20ms']) for r in actual.values())}"
              f" display samples (including overlapping experiments), {len(sources)} firmware inputs")


if __name__ == "__main__":
    main()
