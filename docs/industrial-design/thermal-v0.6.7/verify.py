"""Verify supplied mesh, source and numerical results against the archived runs."""

import argparse
import csv
import json
from pathlib import Path
from report import audit, HOT
from run import CASES
from suite import POSES, VARIANTS
from prepare import HERE, check_inputs
from network import supplied
import numpy as np


def check_mesh():
    check_inputs()
    g = json.loads((HERE / "inputs/geometry.json").read_text())
    assert g["version"] == "0.6.7" and g["envelope"]["diameter"] == 84
    assert g["geometry"]["slot_mm"] == [6, 1.2]
    assert g["envelope"]["battery_limit_xyz"] == [53, 34, 6]
    assert g["assembly_sha256"]["rear-vent"] != g["assembly_sha256"]["rear-closed"]
    for n in [70, 84, 112]:
        q = supplied(n)
        dx = 84 / n
        for name, v in g["volume_mm3"].items():
            assert abs(q[name + "_mm"].sum() * dx**2 - v) < 1e-6
        assert q["frac"].shape == (5, n, n)
        assert q["lands"].shape == (647, 4)
        assert q["lands"].sum(0).tolist() == [398, 291, 320, 480]
        assert np.allclose(q["pcb_washer_gap"], 0.50, atol=0.0001)
        assert np.allclose(q["lower_foam_gap"], 1.65, atol=0.0001)
        assert np.isclose(q["lower_front_gap"].min(), 0.32, atol=0.0001)
        assert np.isclose(q["lower_upper_gap"].min(), 0.60, atol=0.0001)
    print("Three meshes, volume, gaps, taps and tagged inputs verified.")


def compare(tab, ref):
    for key in ("case", "pose", "variant"):
        assert tab[key] == ref[key]
    for k in [
        "nodes",
        "seconds",
        "ambient_C",
        "first_hot_s",
        "first_standby_s",
        "first_off_s",
        "first_ce_cut_s",
        "input_derates",
    ]:
        value = tab[k]
        assert (not ref[k] and value is None) or (
            value is not None and abs(float(ref[k]) - value) < 1e-6
        ), (k, ref[k], value)
    for k in HOT:
        assert abs(tab[k + "_C"] - float(ref[k + "_C"])) < 0.01, k
        assert abs(tab[k + "_s"] - float(ref[k + "_s"])) <= 1, k
    for k in ("heat_J", "stored_J", "vent_J"):
        assert abs(tab[k] - float(ref[k])) < 0.01, k
    print("Verified", tab["pose"], tab["variant"], tab["case"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HERE / "results")
    parser.add_argument(
        "--case", nargs="+", default=["medium"], choices=[*CASES, "all"]
    )
    parser.add_argument(
        "--all", action="store_true", help="all 64 runs and 39 open-loop screens"
    )
    parser.add_argument("--mesh-only", action="store_true")
    parser.add_argument("--pose", choices=POSES, default="flat")
    parser.add_argument("--variant", choices=VARIANTS, default="vent")
    args = parser.parse_args()
    check_mesh()
    if args.mesh_only:
        return
    rows = list(
        csv.DictReader((HERE / "reference" / "summary.csv").open(encoding="utf-8"))
    )
    for k in rows:
        folder = args.root / k["pose"] / k["variant"]
        if not args.all:
            if (
                k["pose"] != args.pose
                or k["variant"] != args.variant
                or (args.case != ["all"] and k["case"] not in args.case)
            ):
                continue
            folder = args.root
        tab, _ = audit(folder / k["case"])
        compare(tab, k)
    if args.all:
        assert len(rows) == 64
        ref = list(
            csv.DictReader(
                (HERE / "reference" / "sensitivity.csv").open(encoding="utf-8")
            )
        )
        data = list(
            csv.DictReader((args.root / "sensitivity.csv").open(encoding="utf-8"))
        )
        assert len(ref) == len(data) == 39
        for a, b in zip(ref, data):
            for k in a:
                if k.endswith(("_C", "_J", "_min")):
                    assert abs(float(a[k]) - float(b[k])) < 0.01, k
                else:
                    assert a[k] == b[k], k
            assert abs(float(b["error_J"])) < 1e-5
        print("39 fixed source checks passed")


if __name__ == "__main__":
    main()
