"""Assemble the v0.6.2 board reference without editing KiCad, EDA or old parts."""
import csv
from dataclasses import asdict
from hashlib import sha256
import math
from pathlib import Path

import cadquery as cq
import rear
from rear import HERE, parts, speaker
import board
import build
from pcb_reference import reference_pcb

ROOT = HERE.parents[2]
CPL = ROOT / "hardware/lceda/verification/placements.csv"
PROBE_PATH = HERE / "rt2"
COLORS = (build.COLORS | {k: value[1] for k, value in speaker.ENVELOPES.items()}
          | {f"foot_{i}": "303537" for i in range(1, 5)}
          | {"rt2": "D36928", "rt2_j6": "E69D4B", "rt2_j7": "FFE9B8",
             "rt2_supports": "74A3A6", "rt2_bond": "ECE8DA"})
R_WIRE = .175


class U2(board.Footprint):
    def height(self, ref, depth):
        # Replace the generic 1.50 mm IC block with the U2-specific envelope.
        return 1.00


def load_board():
    b = board.board_from_bytes(reference_pcb())
    with CPL.open(encoding="utf-8-sig") as src:
        rows = list(csv.DictReader(src))
    placed = {ref for ref, fp in b.footprints.items()
              if "dnp" not in board._one(fp.data, "attr") and not ref.startswith(("TP", "H"))
              and (not ref.startswith("J") or ref == "J1")}
    build.require(len(rows) == len(placed) == 250 and {r["Reference"] for r in rows} == placed,
                  "贴片位号变化，需重新核实器件包络")
    corrections = {}
    for row in rows:
        name = row["Reference"]
        fp = b.footprints[name]
        side = "Top" if board._one(fp.data, "layer") == ["F.Cu"] else "Bottom"
        build.require(side == row["Side"], f"{name} 面别变化")
        x, y = round(float(row["X_mm"]) - 100, 6), round(float(row["Y_mm"]) + 100, 6)
        angle = float(row["Rotation_deg"])
        if math.dist((x, y), (fp.x, fp.y)) > .005 or abs(math.remainder(angle - fp.angle, 360)) > .01:
            corrections[name] = [x, y, angle]
        cls = U2 if name == "U2" else board.Footprint
        b.footprints[name] = cls(x, y, angle, fp.data)
    build.require(corrections == {"D127": [-2., -33.9411, 180.], "D128": [2., -33.9411, 180.]},
                  f"贴片与参考板差异超出已核对范围 {corrections}")
    b.leds = [(b.footprints[f"D{i}"].x, b.footprints[f"D{i}"].y) for i in board.LED_IDS]
    return b, dict(placements_sha256=sha256(CPL.read_bytes()).hexdigest(),
                   reference_kicad_sha256=b.sha256, top=153, bottom=97,
                   corrected_xy_angle=corrections, led_count=len(b.leds))


def points(ref, b):
    # Coordinates are x, y and outward distance from rear copper. See rt2/readme.
    with (PROBE_PATH / f"{ref}-reduced.csv").open() as src:
        return [(float(x), float(y), -b.thickness - float(d)) for x, y, d in csv.reader(src)]


def centreline(ref, b):
    return cq.Wire.makePolygon(points(ref, b), close=False)


def probe(b):
    top = -b.thickness - 1.
    centre = (b.footprints["U2"].x, b.footprints["U2"].y)
    site = (*centre, top - .7)
    # Nominal 2.5 x Ø1.25 glass, bond thickness .075, inclined 40 degrees in plan.
    head = (cq.Workplane("YZ", origin=(-1.25, 0, 0)).circle(.625).extrude(2.5)
            .edges("%Circle").fillet(.20))
    head = parts._turn(head, 40).translate(site)
    bond = parts._turn(parts._box(1.4, .8, top - .075, top), 40).translate((*centre, 0))
    result = {"rt2": head, "rt2_bond": bond}
    for ref in ("J6", "J7"):
        pts = points(ref, b)
        tangent = cq.Vector(pts[1]) - cq.Vector(pts[0])
        plane = cq.Plane(origin=pts[0], normal=tangent)
        tube = cq.Workplane(plane).circle(R_WIRE).sweep(centreline(ref, b), transition="right")
        # Trim the lead where it enters the glass and sits flush on its solder land.
        pad_plane = -b.thickness - .04
        xy = (b.footprints[ref].x, b.footprints[ref].y)
        tube = tube.cut(head).cut(parts._box(3, 3, pad_plane, 0, xy))
        result["rt2_" + ref.lower()] = tube
    pins = points("pins", b)
    posts = parts._group(parts._round(.5, end[2], start[2], start[:2])
                         for start, end in zip(pins[::2], pins[1::2], strict=True))
    result["rt2_supports"] = posts.cut(result["rt2_j6"]).cut(result["rt2_j7"])
    return result


def board_items(b):
    return {name: build.shape(wp) for name, wp in (b.parts() | probe(b)).items()}


def assemble(p, b, references, variant):
    mech = rear.mechanism(p, b, variant)
    return {k: build.shape(v) for k, v in mech.items()} | references, mech


def scene(folder, items, p, b):
    build.render_inputs(folder, items, p, b)
    build.write_json(folder / "scene.json", dict(
        params=asdict(p), leds=b.leds, mic=b.mic, holes=b.holes, thickness=b.thickness,
        front_h=p.front_h, rear_h=p.rear_h, chamber=p.chamber, radius=p.radius,
        vents=[asdict(v) for v in rear.VENTS], feet=rear.FEET,
        colors={name: COLORS[name] for name in items}))

