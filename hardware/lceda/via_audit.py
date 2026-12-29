#!/usr/bin/env python3
"""Offline Light Ring v0.6.10 via-to-solder-mask audit.

Place next to check_v0610.py and run python3 -B via_audit.py --output vias.csv.
Coordinates are in millimetres, with the Gerber coordinate origin. The script
accepts only this version's drill/mask shapes. This is a layout screen, not a
CAM check or guarantee that each hole can be ink-plugged. Positive *_drill_mm
and *_outer_mm mean nominal clearance to the nearest mask opening. The 0.35 mm
screen uses the drill edge and may differ from the factory's interpretation.
"""

import argparse
from pathlib import Path

import os, sys, math, csv, re, zipfile

if not __debug__:
    raise RuntimeError("Run with assertions enabled, without -O.")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--hardware",
    type=Path,
    default=Path(os.environ.get("HW", Path(__file__).resolve().parent)),
)
parser.add_argument(
    "--release", type=Path, help="Directory containing LightRing-v0.6.10-Gerber.zip"
)
parser.add_argument("--output", type=Path, default=Path("vias.csv"))
args = parser.parse_args()
hw = args.hardware.resolve()
release = args.release or Path(os.environ.get("OUT", hw)) / "release"
sys.path.insert(0, str(hw))
import check_v0610 as qc

d = qc.load(hw / qc.PROJECT / "pcb/light-ring.epcb2")
(b,) = d["PCB"].values()
z = zipfile.ZipFile(release / "LightRing-v0.6.10-Gerber.zip")


def layer(ext):
    return z.read(next(n for n in z.namelist() if n.endswith("." + ext))).decode()


dr = z.read("Drill_PTH_Through.DRL").decode()
nh = z.read("Drill_NPTH_Through.DRL").decode()
assert "T01C0.30000" in dr and "T02C0.60000" in dr and dr.count("G85") == 4
drill = [
    (float(x), float(y)) for x, y in re.findall(r"^X(-?[.\d]+)Y(-?[.\d]+)$", dr, re.M)
]
assert len(drill) == 643
vmap = {
    (round(x["centerX"] * 0.0254, 5), round(x["centerY"] * 0.0254, 5)): x["netName"]
    for x in b["VIA"].values()
}
assert set(vmap) == set(drill)
assert all(
    abs(v["holeDiameter"] * 0.0254 - 0.3) < 1e-6
    and abs(v["viaDiameter"] * 0.0254 - 0.5) < 1e-6
    and v["topSolderExpansion"] == v["bottomSolderExpansion"] == -1000
    for v in b["VIA"].values()
)


def mask(ext):
    txt = layer(ext)
    ap = {}
    ops = []
    assert "%FSLAX45Y45*%" in txt and "%MOMM*%" in txt
    for s in txt.splitlines():
        m = re.fullmatch(r"%ADD(\d+)([A-Za-z0-9]+)(?:,(.*))?\*%", s)
        if m:
            ap[m[1]] = (m[2], [float(k) for k in m[3].split("X")] if m[3] else [])
        m = re.fullmatch(r"(?:G54)?D(\d+)\*", s)
        if m:
            shape = ap[m[1]]
        m = re.fullmatch(r"(?:G01)?X(-?\d+)Y(-?\d+)D03\*", s)
        if m:
            ops.append((int(m[1]) / 1e5, int(m[2]) / 1e5, *shape))
    assert txt.count("D03*") == len(ops)
    if ext == "GBS":
        assert (
            txt.count("D01*") == 2
            and txt.count("D02*") == 1
            and "G03X9091490Y-12678120I66250J0D01*" in txt
        )
        ops.append((90.2524, -126.7812, "ring", [0.6625, 0.15]))
    if ext == "GTS":
        assert "D01*" not in txt
    return ops


def polygon(x, y, pts):
    lo = 1e6
    side = []
    for (xx, yy), (xxx, yyy) in zip(pts, pts[1:] + pts[:1]):
        dx = xxx - xx
        dy = yyy - yy
        if dx == dy == 0:
            continue
        t = max(0, min(1, ((x - xx) * dx + (y - yy) * dy) / (dx * dx + dy * dy)))
        lo = min(lo, math.hypot(x - xx - t * dx, y - yy - t * dy))
        side.append(dx * (y - yy) - dy * (x - xx))
    return -lo if min(side) >= 0 or max(side) <= 0 else lo


def gap(x, y, typ, p):
    if typ == "C":
        return math.hypot(x, y) - p[0] / 2
    if typ == "ring":
        return abs(math.hypot(x, y) - p[0]) - p[1]
    if typ == "RoundRect":
        dia, x1, y1, x2, y2 = p
        pts = sorted(
            [(x1, y1), (x2, y2), (-x1, -y1), (-x2, -y2)],
            key=lambda q: math.atan2(q[1], q[0]),
        )
        return polygon(x, y, pts) - dia / 2
    if typ == "PolygonMacro1":
        return polygon(
            x, y, [(0.6, 0.6), (0.6, -0.6), (-0.204, -0.6), (-0.6, -0.204), (-0.6, 0.6)]
        )
    if typ in ("R", "O", "Rect"):
        if typ == "Rect":
            co, si = math.cos(math.radians(p[2])), math.sin(math.radians(p[2]))
            x, y = x * co + y * si, -x * si + y * co
        r = min(p[:2]) / 2 if typ == "O" else 0
        return (
            math.hypot(max(abs(x) - p[0] / 2 + r, 0), max(abs(y) - p[1] / 2 + r, 0)) - r
        )
    raise ValueError(typ)


ops = {e: mask(e) for e in ("GTS", "GBS", "GTL", "GBL", "G1", "G2")}
for e in ("GTL", "GBL", "G1", "G2"):
    pads = {(x, y) for x, y, typ, p in ops[e] if typ == "C" and p == [0.5]}
    assert set(drill) <= pads, e
print("643 holes matched all four copper layers")
parts = []
for cid, c in b["COMPONENT"].items():
    a = b["attrs"][cid]
    r = a["Designator"]
    t = math.radians(c["angle"])
    co, si = math.cos(t), math.sin(t)
    for p in d["FOOTPRINT"][a["Footprint"]]["PAD"].values():
        x = p["centerX"]
        y = p["centerY"] * (-1 if c["layerId"] == 2 else 1)
        parts.append(
            (
                0.0254 * (c["x"] + co * x - si * y),
                0.0254 * (c["y"] + si * x + co * y),
                r + "." + p["num"],
                c["layerId"],
                p["layerId"],
            )
        )


def near(x, y, e):
    face = 1 if e == "GTS" else 2
    dist, r = min(
        (math.hypot(x - px, y - py), ref)
        for px, py, ref, fc, ly in parts
        if fc == face or ly == 12
    )
    return r if dist < 0.001 else "outline"


outrows = []
for x, y in drill:
    row = dict(X=x, Y=y, Net=vmap[x, y])
    for e in ("GTS", "GBS"):
        vals = [(gap(x - px, y - py, t, pr), px, py, t) for px, py, t, pr in ops[e]]
        dist, px, py, typ = min(vals)
        row.update(
            {
                e + "_drill_mm": round(dist - 0.15, 7),
                e + "_outer_mm": round(dist - 0.25, 7),
                e + "_window_X": px,
                e + "_window_Y": py,
                e + "_ref": near(px, py, e),
            }
        )
    row["min_drill_mm"] = min(row[e + "_drill_mm"] for e in ("GTS", "GBS"))
    row["min_outer_mm"] = min(row[e + "_outer_mm"] for e in ("GTS", "GBS"))
    outrows.append(row)
for e in ("GTS", "GBS", "min"):
    print(e, min(outrows, key=lambda r: r[e + "_drill_mm"]))
    print(
        e,
        {
            th: sum(r[e + "_drill_mm"] < th - 1e-6 for r in outrows)
            for th in [0, 0.1, 0.11, 0.12, 0.127, 0.15, 0.2, 0.25, 0.3, 0.35]
        },
    )
print(
    "min hole-hole mm",
    min(math.dist(a, b) for j, a in enumerate(drill) for b in drill[j + 1 :]) - 0.30,
)
with open(args.output, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(outrows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(sorted(outrows, key=lambda r: r["min_drill_mm"]))

for ref in ("U9", "U6", "U7", "J1", "U2", "U15", "R24", "R25"):
    candidates = []
    for px, py, t, pr in ops["GBS"]:
        f = near(px, py, "GBS")
        if f.startswith(ref + "."):
            candidates.extend(
                (gap(x - px, y - py, t, pr) - 0.15, x, y, f) for x, y in drill
            )
    print(ref, min(candidates))
