"""Shared paths, equality checks and strict subprocess execution for v0.6.10."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
THERMAL = Path("docs/thermal-assembly-v0.6.10")
POWER = Path("docs/power-v0.6.10")
HW = Path("hardware/lceda")
PRODUCT = Path("enclosure/product/v0.6.10")
SCENE = Path("assembly-mesh/scene")
GERBER = HW / "release/LightRing-v0.6.10-Gerber.zip"
PLACEMENTS = HW / "verification/placements.csv"
REF = ROOT / THERMAL
GRIDS = (70, 84, 112)
LAYERS = ("L1", "L4", "core", "skinA", "skinB", "pcm", "rear", "front")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def invoke(directory, program, *args):
    print(f"[thermal] {Path(program).name}", flush=True)
    start = time.monotonic()
    subprocess.run(
        [sys.executable, "-B", "-W", "error::RuntimeWarning", program, *args],
        cwd=directory,
        check=True,
    )
    print(f"[thermal] {Path(program).name} finished in {time.monotonic() - start:.1f}s", flush=True)


def arrays_equal(left, right, label, fields=None):
    """Compare unpacked NPZ arrays including all sentinels and NaN locations."""
    import numpy as np

    with np.load(left, allow_pickle=False) as a, np.load(right, allow_pickle=False) as b:
        names = set(a.files)
        require(
            len(names) == len(a.files) == len(b.files) and names == set(b.files), f"{label} keys"
        )
        if fields:
            require(names == set(fields), f"{label} sections")
        for key in sorted(names):
            x, y = a[key], b[key]
            if fields:
                require(x.shape == (84, 84) and x.dtype == np.int16, f"{label} image {key}")
            require(
                x.dtype == y.dtype and np.array_equal(x, y, equal_nan=x.dtype.kind == "f"),
                f"{label} array mismatch in {key}",
            )
    return len(names)
