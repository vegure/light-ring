# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25"]
# ///
"""Rebuild the firmware inputs and replay two batches per LED across all cases."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import numpy as np

from report import load, require
from simulate import FULL, SCANS, TEST_B, parameters, perturb
from transport import (BLOCK, CHECKS, CORE, HERE, ROOT, SEED, sha, sources, surfaces, trace)


def replay(scene, data, jobs):
    d = load(data)
    meta = json.loads((data/"inputs.json").read_text())
    xy, hashes = sources(scene)
    require(meta["scene_sha256"] == hashes and sha(CHECKS) == meta["checks_sha256"], "CAD manifest")
    require(meta["reflectance"] == surfaces(hashes), "Assembly materials")
    expected_core = meta["core_sha256"]
    actual = {p.relative_to(CORE).as_posix(): sha(p)
              for pattern in ("src/*.c", "include/**/*.h") for p in CORE.glob(pattern)}
    require(actual == expected_core, "Firmware source manifest")
    require(meta["cpl_sha256"] == sha(ROOT/"hardware/lceda/verification/placements.csv"),
            "Placement manifest")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        exe, fw = folder/"trace", folder/"frames"
        subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-O2", "-I", CORE/"include",
                        HERE/"frames.c", *sorted((CORE/"src").glob("*.c")), "-lm", "-o", fw], check=True)
        require(subprocess.check_output([fw]).splitlines() == (data/"frames.csv").read_bytes().splitlines(),
                "Firmware stimuli")
        subprocess.run([os.getenv("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                        HERE/"trace.cpp", "-o", exe], check=True)
        for name in (*FULL, *SCANS):
            print(name, end="  ", flush=True)
            files = perturb(scene, folder, TEST_B.get(name, name))
            for part, path in files.items():
                require(sha(path) == meta["modified_stl_sha256"][name][part], "Perturbed STL")
            c, _ = trace(exe, scene, xy, surfaces(hashes), BLOCK*2, jobs, opt=parameters(name),
                         overrides=files, seed=FULL[name][0] if name in FULL else SEED)
            require(np.array_equal(c, d["batch"][name][:, :2]), "Counter mismatch in "+name)
    print(f"Exact match for {len(d['batch'])} cases × 76 lamps × {BLOCK*2} paths")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=ROOT/"assembly-mesh/scene")
    parser.add_argument("--data", type=Path, default=HERE/"data")
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=2)
    args = parser.parse_args()
    replay(args.scene.resolve(), args.data.resolve(), args.jobs)
