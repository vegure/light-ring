"""Read the tagged solder and instrument positions, without manufacturing artwork."""

import csv
import json
from functools import lru_cache

import numpy as np
from prepare import LOCAL, check_inputs


@lru_cache(maxsize=1)
def positions():
    check_inputs()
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
        (LOCAL / "docs/power-v0.6.10/spots.json").read_text(encoding="utf-8")
    )
    for k, xy in spots.items():
        if k in parts:
            assert np.linalg.norm(np.array(xy) - parts[k][:2]) < 0.001
        else:
            parts[k] = xy + ["Manual", 0]
    return parts
