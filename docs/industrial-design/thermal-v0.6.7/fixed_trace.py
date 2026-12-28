"""Record the paired 25 °C medium-power replay, holding all sources fixed."""

import argparse
import csv
from pathlib import Path

from run import write_table
from sensitivity import PEAKS, solve


def trace(root, pose):
    with (root / pose / "closed/medium/history.csv").open(encoding="utf-8") as f:
        base = list(csv.DictReader(f))
    with (root / "sensitivity.csv").open(encoding="utf-8") as f:
        ref = next(
            row for row in csv.DictReader(f)
            if row["pose"] == pose and row["case"] == "medium"
            and row["variant"] == "vent" and row["flow"] == "duct"
            and float(row["grid"]) == 84 and float(row["dt_s"]) == 1
            and float(row["seconds"]) == 1800 and row["label"] == "base"
        )
    columns = [key + "_C" for key in PEAKS]
    rows = []

    def record(mesh, values):
        i = len(rows)
        previous = base[i]
        row = dict(
            t_s=i + 1,
            heat_W=previous["heat_W"],
            vent_W=mesh.duct.power,
            flow_mL_min=mesh.duct.flow * 6e7,
        )
        for k in columns:
            row["closed_" + k] = float(previous[k])
            row["vent_" + k] = values[k]
            row["delta_" + k] = values[k] - row["closed_" + k]
        rows.append(row)

    spec = (pose, "medium", "vent", "duct", 84, 1, 1800, {})
    summary = solve(root, spec, observe=record)
    for k in columns:
        assert abs(float(ref[k]) - summary[k]) < 1e-7, k
    assert len(base) == len(rows) == 1800
    first = {
        k: (25 if k.endswith("_C") and not k.startswith("delta_") else 0)
        for k in rows[0]
    }
    name = "fixed-medium.csv" if pose == "flat" else "fixed-standing-medium.csv"
    write_table([first, *rows], root / name)
    print(root / name, rows[-1]["vent_pcb_C"], rows[-1]["closed_pcb_C"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pose", choices=("flat", "standing"))
    parser.add_argument("root", type=Path, nargs="?", default=Path("ensemble"))
    args = parser.parse_args()
    trace(args.root, args.pose)
