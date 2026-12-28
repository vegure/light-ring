"""Load the exact 1 mm thermal quadrature. Does not parse manufacturing files."""

import csv
import json
from functools import lru_cache

import numpy as np
from prepare import HERE, LOCAL


@lru_cache(maxsize=1)
def artwork(n):
    if n != 80:
        raise ValueError("This archive only supplies the 80 × 80 grid")
    with (LOCAL / "hardware/lceda/verification/placements.csv").open(
        encoding="utf-8-sig"
    ) as f:
        parts = {
            p["Reference"]: [
                round(float(p["X_mm"]) - 100, 5),
                round(float(p["Y_mm"]) + 100, 5),
                p["Side"],
                float(p["Rotation_deg"]),
            ]
            for p in csv.DictReader(f)
        }
    if len(parts) != 250:
        raise ValueError("Expected 250 component coordinates")
    spots = json.loads(
        (LOCAL / "docs/power-v0.6.2/spots.json").read_text(encoding="utf-8")
    )
    for k, xy in spots.items():
        if k in parts:
            assert np.linalg.norm(np.array(xy) - parts[k][:2]) < 0.001
        else:
            parts[k] = xy + ["Manual", 0]
    with np.load(HERE / "inputs/grid.npz", allow_pickle=False) as a:
        frac = a["frac"]
        cross = [a["cross_y"], a["cross_x"]]
        holes = np.column_stack((a["via_cells"], a["perimeter_mm"]))
        lands = a["lands"]
    assert frac.shape == (5, 80, 80)
    assert holes.shape == (647, 3)
    assert lands.sum(0).tolist() == [398, 291, 320, 480]
    return {"parts": parts}, frac, cross, holes, lands


@lru_cache(maxsize=2)
def shell(n, speaker):
    if n != 80:
        raise ValueError("This archive only supplies the 80 × 80 grid")
    design = "speaker" if speaker else "ordinary"
    with np.load(HERE / "inputs" / (design + ".npz"), allow_pickle=False) as a:
        return {k: a[k] for k in a.files}
