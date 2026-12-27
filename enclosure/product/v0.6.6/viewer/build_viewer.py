#!/usr/bin/env python3
"""Make a standalone, offline Light Ring viewer from the ventilated assembly STL scene.

Run with Python 3.10+ (standard library only):
    python3 build_viewer.py scene preview.html --fixtures fixtures

Use untransformed assembly coordinates, not the STL files rotated for the printer.
The output contains the original float32 vertex coordinates and triangle order.
"""

import argparse
import base64
import json
import math
from pathlib import Path
import re
import struct
from array import array
from collections import defaultdict
import sys
import zlib


# Split precisely where parts move separately in the physical assembly.
GROUPS = {
    "lid": ("front",),
    "key": ("button",),
    "nuts": ("nuts",),
    "guide": ("baffle",),
    "tube": ("tube",),
    "upper": ("upper",),
    "tape": ("retainers",),
    "spacer": ("spacers",),
    "cushion": ("cushions",),
    "board": (
        "pcb",
        "leds",
        "lenses",
        "capacitors",
        "switch",
        "usb",
        "usb_tongue",
        "electronics",
        "pads",
        "module",
        "power_amp",
        "cell_terminations",
    ),
    "pack": ("battery", "ntc_10k", "ntc_100k"),
    "back": ("rear",),
    "fix": ("screws",),
    "pads": tuple(f"foot_{i}" for i in range(1, 5)),
    "probe": ("rt2", "rt2_j6", "rt2_j7", "rt2_supports", "rt2_bond"),
}
GROUP = {key: g for g, names in GROUPS.items() for key in names}
# Illustrated distances only. Z=0 on the LED face. Keep the key with the lid. The sound tube fits the lower baffle.
TRAVEL = {
    "lid": 47,
    "key": 47,
    "tube": 38,
    "cushion": 25,
    "upper": 30,
    "fix": 20,
    "guide": 10,
    "spacer": 5,
    "board": 0,
    "probe": 0,
    "pack": -12,
    "back": -25,
    "nuts": -32,
    "tape": -38,
    "pads": -38,
}
SHINY = {"screws", "nuts", "battery", "module", "usb", "pads", "cell_terminations"}


# The three-dimensional coordinates are retained as binary32 values.
def mesh(path, compress, angle=0):
    raw = path.read_bytes()
    n = struct.unpack_from("<I", raw, 80)[0]
    if n < 1 or len(raw) != 84 + n * 50:
        raise ValueError(f"{path.name} must be a binary STL")
    vertices, normals, indices, same = [], [], [], {}
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    def rotate(x, y, z):
        return (x*cos - y*sin, x*sin + y*cos, z)

    for data in struct.iter_unpack("<12f2x", memoryview(raw)[84:]):
        if angle:
            data = tuple(x for j in range(0, 12, 3) for x in rotate(*data[j:j+3]))
        normal = data[:3]
        length = math.hypot(*normal)
        if not 0.98 < length < 1.02:
            a, b, c, d, e, f = [data[j] - data[(j - 6) % 3 + 3] for j in range(6, 12)]
            normal = (b * f - c * e, c * d - a * f, a * e - b * d)
            length = math.hypot(*normal) or 1.0
        nx, ny, nz = (v / length for v in normal)
        for j in (3, 6, 9):
            xyz = data[j : j + 3]
            # Keep creases and sharp edges; average normals only on gently
            # curving surfaces. No coordinate rounding or triangle reduction.
            ids = same.setdefault(xyz, [])
            for i in ids:
                ax, ay, az = normals[i]
                if nx * ax + ny * ay + nz * az > 0.928 * math.hypot(ax, ay, az):
                    normals[i] = (ax + nx, ay + ny, az + nz)
                    break
            else:
                i = len(vertices)
                ids.append(i)
                vertices.append(xyz)
                normals.append((nx, ny, nz))
            indices.append(i)
    packed = bytearray(len(vertices) * 16)
    for i, (v, normal) in enumerate(zip(vertices, normals)):
        scale = 127 / (math.hypot(*normal) or 1)
        struct.pack_into("<3f3bx", packed, 16 * i, *v, *(round(a * scale) for a in normal))
    idx = array("H" if len(vertices) <= 65535 else "I", indices)
    if sys.byteorder != "little":
        idx.byteswap()
    packed += idx.tobytes()
    if compress:
        packed = zlib.compress(packed, level=7)
    bounds = [[min(c), max(c)] for c in zip(*vertices)]
    return dict(
        triangles=n,
        vertices=len(vertices),
        stride=idx.itemsize,
        bounds=bounds,
        data=base64.b64encode(packed).decode("ascii"),
    )


SLICE_PLANE = 0.00012


def section(path, angles):
    """Intersect triangular shells with radial planes at the requested angles.

    Use a tiny tangential offset to avoid coincident model edges. Projecting
    only the positive-radius half would leave an open contour at the axis.
    """
    result = []
    raw = memoryview(path.read_bytes())[84:]
    for angle in angles:
        u, v = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        edges = defaultdict(list)
        for tr in struct.iter_unpack("<12f2x", raw):
            ys = [u * tr[i + 1] - v * tr[i] - SLICE_PLANE for i in (3, 6, 9)]
            if min(ys) > 0 or max(ys) <= 0:
                continue
            pts = []
            for i in range(3):
                if (ys[i] > 0) == (ys[i - 1] > 0):
                    continue
                f = ys[i] / (ys[i] - ys[i - 1])
                a, b = (i + 1) * 3, (i or 3) * 3
                x = u * tr[a] + v * tr[a + 1]
                r = x + f * (u * tr[b] + v * tr[b + 1] - x)
                z = tr[a + 2] + f * (tr[b + 2] - tr[a + 2])
                pts.append((round(r, 6), round(z, 6)))
            a, b = pts
            if a != b:
                edges[a].append(b)
                edges[b].append(a)
        if any(len(adjacent) % 2 for adjacent in edges.values()):
            raise ValueError(f"{path.stem} section at {angle}° has an open contour")
        contours = []
        for start in edges:
            while edges[start]:
                p = start
                loop = []
                while True:
                    loop.append(p)
                    q = edges[p].pop()
                    edges[q].remove(p)
                    p = q
                    if p == start:
                        break
                if len(loop) >= 3:
                    contours.append(loop)
        if not contours:
            raise ValueError(f"{path.stem} section at {angle}° is empty")
        result.append(contours)
    return result


def feature_positions(meta):
    """Reject a reused earlier export or marks aimed at a different variant."""
    if meta["mechanical_version"] != "0.6.6" or meta["pcb_version"] != "0.6.2":
        raise ValueError("Unexpected scene version")
    if meta.get("variant", "vent") != "vent":
        raise ValueError("Expected the ventilated base")
    if meta["radius"] != 40 or meta["thickness"] != 1.6 or len(meta["leds"]) != 76:
        raise ValueError("Expected the 80 mm housing and v0.6.2 mainboard")
    if [(v["angle"], v["z"]) for v in meta["vents"]] != [(60, -3.8), (195, -6.9)]:
        raise ValueError("Vent positions have changed")
    if {tuple(p) for p in meta["feet"]} != {(x, y) for x in (-28, 28) for y in (-16, 16)}:
        raise ValueError("Check the rear foot pattern")
    lock = meta["lock"]
    if len(lock["angles_deg"]) != 3 or len(lock["heads_xyz_mm"]) != 3:
        raise ValueError("Recheck lock positions")
    for angle, point in zip(lock["angles_deg"], lock["heads_xyz_mm"]):
        x, y, z = point
        if (
            abs(math.hypot(x, y) - 38.70) > 0.0001
            or abs(z + 4.8) > 0.0001
            or abs(math.remainder(math.degrees(math.atan2(y, x)) - angle, 360)) > 0.1
        ):
            raise ValueError("Unexpected lock location")
    if len(meta["holes"]) != 4 or len(lock["foam_centers_mm"]) != 4:
        raise ValueError("Check the four mounting holes and four separate pad seats")
    params = (
        "angles_deg",
        "heads_xyz_mm",
        "clip_set_mm",
        "clip_peak_mm",
        "arm_thickness_mm",
        "clip_width_mm",
        "arm_root_z_mm",
        "arm_neck_z_mm",
        "clip_clear_lift_mm",
        "pry_angles_deg",
        "guide_angles_deg",
        "screw_length_mm",
        "foam_thickness_mm",
        "foam_compressed_mm",
        "foam_centers_mm",
        "foam_land_z_mm",
        "foam_land_d_mm",
        "foam_d_mm",
        "screw_head_d_mm",
        "screw_head_h_mm",
        "screw_d_h_limits_mm",
        "screw_tip_z_mm",
        "screw_af_mm",
        "screw_pitch_mm",
        "washer_od_id_t_mm",
        "shell_floor_z_mm",
        "film_face_z_mm",
        "cradle_projection_mm",
        "upper_ledge_top_mm",
        "nut_z_mm",
        "lower_top_mm",
        "ear_top_mm",
        "upper_base_mm",
        "tube_guide_id_mm",
    )
    required = {
        "angles_deg": [100, 242, 343],
        "clip_set_mm": 0.26,
        "clip_peak_mm": 0.43,
        "clip_clear_lift_mm": 1.28,
        "nut_z_mm": -7.90,
        "ear_top_mm": 1.30,
        "screw_length_mm": 12,
        "washer_od_id_t_mm": [5, 2.5, 0.5],
    }
    if any(lock[k] != v for k, v in required.items()) or not (
        0 <= lock["clip_set_mm"] < lock["clip_peak_mm"] < lock["clip_clear_lift_mm"]
        and lock["arm_root_z_mm"] > lock["arm_neck_z_mm"]
        and lock["pry_angles_deg"] == [a - 9 for a in lock["angles_deg"]]
        and 0 < lock["foam_compressed_mm"] < lock["foam_thickness_mm"]
        and lock["tube_guide_id_mm"] > 3
        and math.isclose(meta["rear_h"], 12.0)
        and math.isclose(lock["foam_land_z_mm"]+lock["foam_compressed_mm"], lock["upper_base_mm"])
        and lock["upper_base_mm"] > lock["lower_top_mm"]
    ):
        raise ValueError("Recheck latch geometry and motion")
    return dict(
        lock={key: lock[key] for key in params},
        nutHeight=meta["params"]["nut_h"],
        baseDepth=meta["rear_h"],
        mic=meta["mic"],
        holes=meta["holes"],
        vents=meta["vents"],
    )


def make_cuts(folder, marks):
    # The pads and screws have separate centres. Slice by actual XY locations.
    common = ("front", "upper", "baffle", "pcb", "rear")
    planes = {}
    sets = (
        ("bolt", marks["holes"], (*common, "screws", "spacers", "nuts", "retainers")),
        ("pad", marks["lock"]["foam_centers_mm"], (*common, "cushions")),
    )
    for key, centers, names in sets:
        angles = [math.degrees(math.atan2(c[1], c[0])) % 360 for c in centers]
        planes[key] = dict(
            angles=angles,
            profiles={name: section(folder / f"{name}.stl", angles) for name in names},
        )
    return planes


def build(folder, output, fixtures, compress=True):
    meta = json.loads((folder / "scene.json").read_text(encoding="utf8"))
    colors = meta["colors"]
    marks = feature_positions(meta)
    names = sorted(p.stem for p in folder.glob("*.stl"))
    if set(names) != set(GROUP):
        raise ValueError(f"Check scene parts: {set(names) ^ set(GROUP)}")
    marks["slicePlane"] = SLICE_PLANE
    marks["sections"] = {
        name: section(folder / f"{name}.stl", marks["lock"]["angles_deg"]) for name in ("front", "rear")
    }
    marks["planes"] = make_cuts(folder, marks)
    # The tray and three wedges are assembly aids, never part of the product.
    marks["fixtures"] = []
    for name, angle in [("cradle", 0)] + [("lift", a) for a in marks["lock"]["pry_angles_deg"]]:
        marks["fixtures"].append(dict(
            name=name, group=name, angle=angle, color="AB7AD1", gloss=0,
            **mesh(fixtures / (name + ".stl"), compress, angle),
        ))
    shapes = []
    for name in names:
        if not re.fullmatch("[0-9A-Fa-f]{6}", colors.get(name, "")):
            raise ValueError(f"Unexpected or missing colour for {name!r}")
        obj = mesh(folder / f"{name}.stl", compress)
        group = GROUP[name]
        shapes.append(
            dict(
                name=name,
                color=colors[name],
                gloss=int(name in SHINY),
                group=group,
                lift=TRAVEL[group],
                **obj,
            )
        )
    data = json.dumps(
        dict(compressed=compress, parts=shapes, **marks), allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    here = Path(__file__).resolve().parent
    html = (here / "index.html.in").read_text(encoding="utf8")
    for tag, part in [
        ("STYLE", "viewer.css"),
        ("RENDER", "render.js"),
        ("LOGIC", "scene.js"),
        ("SCENE", None),
    ]:
        token = f"@@{tag}@@"
        if html.count(token) != 1:
            raise ValueError(f"Invalid placeholder {token}")
        html = html.replace(token, (here / part).read_text(encoding="utf8") if part else data)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf8")
    print(
        f"{len(shapes)} mesh groups, {sum(m['triangles'] for m in shapes):,} triangles, "
        f"{output.stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixtures", type=Path, required=True, help="Assembly-space cradle and lift STL directory")
    parser.add_argument(
        "--plain", action="store_true", help="Skip compression for browsers without DecompressionStream"
    )
    options = parser.parse_args()
    build(options.scene, options.output, options.fixtures, not options.plain)
