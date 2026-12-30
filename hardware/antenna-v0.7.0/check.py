"""Offline checks for the stock add-on and a fresh RF1 output. Python 3.10+."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from math import dist, isfinite, sqrt
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUTS = {"RF1.step", "RF1.svg"}
for suffix in ("", "-98", "-102"):
    OUTPUTS.update((f"RF1{suffix}.dxf", f"fit{suffix}.json", f"route{suffix}.csv"))


def check(ok, what):
    if not ok:
        raise ValueError(what)


def checksums(out):
    # A single digest covers the complete versioned STL scene, including its membership.
    manifest = {}
    scene = sorted((ROOT / "assembly-mesh/scene").glob("*.stl"))
    check(len(scene) == 47, "assembly-mesh count")
    digest = sha256()
    for f in scene:
        digest.update(f.name.encode() + b"\0" + sha256(f.read_bytes()).digest())
    manifest["scene_stl"] = digest.hexdigest()
    files = [
        "enclosure/product/v0.6.10/output/step/light-ring-closed.step",
        "hardware/lceda/verification/placements.csv",
        "hardware/lceda/verification/independent-d/pads.csv",
    ]
    for rel in files:
        manifest[rel] = sha256((ROOT / rel).read_bytes()).hexdigest()
    for rel in ("design.py", "drawing.py", "poles.csv", "bom.csv"):
        manifest[rel] = sha256((HERE / rel).read_bytes()).hexdigest()
    for rel in sorted(OUTPUTS):
        manifest["output/" + rel] = sha256((out / rel).read_bytes()).hexdigest()
    return manifest


def min_radius(a, b, c):
    x, y, z = dist(a, b), dist(b, c), dist(a, c)
    s = (x + y + z) / 2
    area_sq = s * (s - x) * (s - y) * (s - z)
    return x * y * z / (4 * sqrt(area_sq)) if area_sq > 0 else float("inf")


def route(out, length):
    suffix = "" if length == 100 else f"-{length}"
    report = json.loads((out / f"fit{suffix}.json").read_text())
    with (out / f"route{suffix}.csv").open() as f:
        rows = list(csv.DictReader(f))
    check(
        len(rows) == 307 and [r["station"] for r in rows[-4:]] == ["T1", "T2", "T3", "T4"], "stations"
    )
    xyz = [tuple(float(r[d + "_mm"]) for d in "xyz") for r in rows]
    check(all(isfinite(v) for p in xyz for v in p), "route values")
    pts = xyz[:-4]
    check(
        pts[0] == (-4.5, 20.9, -3.45) and dist(pts[-1], (27.3097, 5.5, -3.7763)) < 0.0001, "endpoints"
    )
    check(all(any(dist(p, g) < 0.0001 for p in pts) for g in xyz[-4:]), "unseated tape")
    check(min(y for x, y, z in pts) > 4, "lower harness zone")
    # Discrete radii and chord lengths from output CSV, independent of the spline evaluator.
    radius = min(min_radius(*triplet) for triplet in zip(pts, pts[1:], pts[2:]))
    chord = sum(dist(a, b) for a, b in zip(pts, pts[1:]))
    check(radius > 4.25 and abs(radius - report["min_sampled_radius_mm"]) < 0.08, "coax bend")
    check(abs(chord - length) < 0.03 and abs(report["length_mm"] - length) < 0.01, "length")
    check(
        report["nominal_pairs"] == 47 * 14
        and report["internal_pairs"] == 91
        and report["old_solids"] == 879
        and report["contact_booleans"] == 24,
        "fit scope",
    )
    check(
        min(report["capacitor_clearance_mm"].values()) > 0.35
        and report["shim_path_min_mm"] > 0.3
        and report["oversize_battery_min_mm"] > 0.35
        and report["radiator_gauge_min_mm"] > 0.15,
        "clearance",
    )
    dxf = (out / f"RF1{suffix}.dxf").read_text().splitlines()
    check(len(dxf) % 2 == 0, "incomplete DXF")
    pairs = list(zip(dxf[::2], dxf[1::2]))
    check(
        pairs.count(("8", "TIE_4941")) == 16
        and pairs.count(("8", "COAX_XY")) == 302
        and pairs.count(("8", "PE_PROFILE_XZ")) == 4
        and pairs[-1] == ("0", "EOF"),
        "placement layers",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=HERE / "output", help="Published output or fresh rebuild"
    )
    out = parser.parse_args().out
    check(
        {p.name for p in out.iterdir() if not p.name.startswith(".")} == OUTPUTS,
        "expected 11 RF1 outputs",
    )
    actual = checksums(out)
    expected = json.loads((HERE / "checksums.json").read_text())
    drift = [key for key in actual.keys() | expected.keys() if actual.get(key) != expected.get(key)]
    check(not drift, "RF1 drift " + ", ".join(sorted(drift)))
    for length in (98, 100, 102):
        route(out, length)
    step = (out / "RF1.step").read_text()
    check(step.count("STYLED_ITEM(") == 14 and step.rstrip().endswith("END-ISO-10303-21;"), "STEP")
    check(ET.parse(out / "RF1.svg").getroot().tag == "{http://www.w3.org/2000/svg}svg", "drawing")
    print("RF1 v0.7.0   11 files, 47 STL + reference STEP, 98/100/102 mm paths OK")


if __name__ == "__main__":
    main()
