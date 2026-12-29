#!/usr/bin/env python3
"""Make a standalone, offline Light Ring viewer from the single closed assembly STL scene.

Run with Python 3.10+ (standard library only):
    python3 build_viewer.py scene preview.html --fixtures fixtures --plain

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
    "pack": ("battery",),
    "thermistors": ("ntc_10k", "ntc_100k"),
    "bond": ("cell_bond",),
    "film": ("insulator",),
    "leads": tuple(f"lead_j{i}" for i in (2, 3, 4, 5, 13, 14)),
    **{f"edge{i}": (f"edge_{i}",) for i in range(1, 5)},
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
    # Keep the connected assembly together, even in the exploded illustration.
    **{f"edge{i}": 0 for i in range(1, 5)},
    "leads": 0,
    "film": 0,
    "thermistors": 0,
    "pack": 0,
    "bond": 0,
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


def section(path, angles, offset=0.0, optional=False):
    """Intersect triangular shells with radial planes at the requested angles.

    Offset the plane for the longitudinal battery cut, then bias by 0.12 µm to avoid coincident edges. Projecting
    only the positive-radius half would leave an open contour at the axis.
    """
    result = []
    raw = memoryview(path.read_bytes())[84:]
    for angle in angles:
        u, v = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        edges = defaultdict(list)
        for tr in struct.iter_unpack("<12f2x", raw):
            ys = [u * tr[i + 1] - v * tr[i] - SLICE_PLANE - offset for i in (3, 6, 9)]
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
        if not contours and not optional:
            raise ValueError(f"{path.stem} section at {angle}° is empty")
        result.append(contours)
    return result


def feature_positions(meta):
    """Reject a reused earlier export or marks aimed at a different variant."""
    if meta["mechanical_version"] != "0.6.10" or meta["pcb_version"] != "0.6.10" or meta.get("viewer_mock"):
        raise ValueError("Unexpected scene version")
    if meta.get("variant") != "closed" or meta.get("vents"):
        raise ValueError("Expected the v0.6.10 closed base")
    if meta["radius"] != 42 or meta["thickness"] != 1.6 or len(meta["leds"]) != 76:
        raise ValueError("Expected the 84 mm housing and v0.6.10 mainboard")
    if {tuple(p) for p in meta["feet"]} != {(x, y) for x in (-28, 28) for y in (-16, 16)}:
        raise ValueError("Check the rear foot pattern")
    lock = meta["lock"]
    if len(lock["angles_deg"]) != 3 or len(lock["heads_xyz_mm"]) != 3:
        raise ValueError("Recheck lock positions")
    ramp = lock["clip_peak_mm"] - lock["clip_set_mm"]
    for angle, point in zip(lock["angles_deg"], lock["heads_xyz_mm"]):
        x, y, z = point
        if (
            abs(math.hypot(x, y) - (lock["heel_r_mm"] + ramp)) > 0.0001
            or abs(z - (lock["shoulder_z_mm"] - ramp)) > 0.0001
            or abs(math.remainder(math.degrees(math.atan2(y, x)) - angle, 360)) > 0.1
        ):
            raise ValueError("Unexpected lock location")
    if len(meta["holes"]) != 4 or len(lock["foam_centers_mm"]) != 4:
        raise ValueError("Check the four mounting holes and four separate pad seats")
    params = (
        "nominal_radii_mm",
        "angles_deg",
        "heads_xyz_mm",
        "clip_set_mm",
        "clip_peak_mm",
        "arm_thickness_mm",
        "arm_stem_r_mm",
        "toe_r_mm",
        "window_r_mm",
        "tip_z_mm",
        "arm_fillet_outer_mm",
        "arm_half_width_mm",
        "button_air_mm",
        "arm_root_clearance_mm",
        "arm_side_clearance_mm",
        "heel_r_mm",
        "shoulder_z_mm",
        "counterbore_d_depth_mm",
        "collar_od_id_mm",
        "groove_width_mm",
        "groove_depth_mm",
        "wall_mm",
        "seat_z_mm",
        "inner_top_mm",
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
        "clip_set_mm": 0.23,
        "groove_depth_mm": 0.70,
        "seat_z_mm": 6.54,
        "inner_top_mm": 6.22,
        "clip_width_mm": 3.40,
        "groove_width_mm": 2.20,
        "button_air_mm": 0.10,
        "clip_peak_mm": 0.40,
        "clip_clear_lift_mm": 1.30,
        "nut_z_mm": -7.70,
        "arm_thickness_mm": 1.50,
        "arm_stem_r_mm": 38.00,
        "window_r_mm": 40.50,
        "foam_land_z_mm": 2.39,
        "foam_thickness_mm": 2.0,
        "foam_compressed_mm": 1.65,
        "upper_base_mm": 4.04,
        "cradle_projection_mm": 2.00,
        "ear_top_mm": 1.50,
        "screw_length_mm": 12,
        "washer_od_id_t_mm": [5, 2.5, 0.5],
    }
    if any(lock[k] != v for k, v in required.items()) or not (
        0 <= lock["clip_set_mm"] < lock["clip_peak_mm"] < lock["clip_clear_lift_mm"]
        and lock["arm_root_z_mm"] > lock["arm_neck_z_mm"] > lock["tip_z_mm"]
        and math.isclose(lock["window_r_mm"] - lock["arm_stem_r_mm"] -
                         lock["arm_thickness_mm"] - lock["arm_fillet_outer_mm"], lock["arm_root_clearance_mm"])
        and lock["arm_root_clearance_mm"] > 0
        and lock["pry_angles_deg"] == [a - 9 for a in lock["angles_deg"]]
        and math.isclose(2*lock["arm_half_width_mm"], lock["clip_width_mm"])
        and 0 < lock["foam_compressed_mm"] < lock["foam_thickness_mm"]
        and lock["tube_guide_id_mm"] > 3
        and math.isclose(meta["rear_h"], 12.0)
        and math.isclose(-meta["params"]["cap_delta"], lock["button_air_mm"])
        and lock["collar_od_id_mm"][0] < lock["counterbore_d_depth_mm"][0]
        and lock["cradle_projection_mm"] < lock["counterbore_d_depth_mm"][1]
        and math.isclose(lock["foam_land_z_mm"]+lock["foam_compressed_mm"], lock["upper_base_mm"])
        and lock["upper_base_mm"] > lock["lower_top_mm"]
    ):
        raise ValueError("Recheck latch geometry and motion")
    return dict(
        version=meta["mechanical_version"],
        pcbVersion=meta["pcb_version"],
        lock={key: lock[key] for key in params},
        radius=meta["radius"],
        nutAF=meta["params"]["nut_af"],
        nutHeight=meta["params"]["nut_h"],
        baseDepth=meta["rear_h"],
        mic=meta["mic"],
        holes=meta["holes"],
        variant=meta["variant"],
        feet=meta["feet"], tableZ=meta["table_z_mm"],
        wires=meta["cell_leads"],
    )


def inspect_fit(folder):
    """Recover the fitted battery stack and sector limits from the release meshes.

    All distances use assembly coordinates in mm. Round float32 conversion
    noise only in the readouts, not in the embedded mesh.
    """
    def coords(name):
        data = (folder / f"{name}.stl").read_bytes()
        return {tri[j:j+3] for tri in struct.iter_unpack("<12f2x", data[84:]) for j in (3, 6, 9)}

    def bounds(name):
        return [(round(min(a), 5), round(max(a), 5)) for a in zip(*coords(name))]

    def size(ab):
        return round(ab[1] - ab[0], 5)

    def mid(ab):
        return round(sum(ab) / 2, 5)

    def near(a, b):
        return abs(a - b) < 0.0001

    pack = bounds("battery")
    tape, film, pcb = bounds("cell_bond"), bounds("insulator"), bounds("pcb")
    if not (near(tape[2][1], pack[2][0]) and near(pack[2][1], film[2][0])
            and film[2][1] < pcb[2][0]):
        raise ValueError("Check cell/bond/film assembly coordinates")
    cell = dict(
        size=[size(a) for a in pack], center=[mid(a) for a in pack],
        sectionX=mid(tape[0]), sheetY=mid(tape[1]),
        length=size(tape[0]), width=size(tape[1]),
        floor=tape[2][0], underside=pcb[2][0], top=film[2][1],
        chamber=round(pcb[2][0]-tape[2][0], 5), tape=size(tape[2]),
        film=size(film[2]), air=round(pcb[2][0]-film[2][1], 5),
        # Mechanical screening assumptions, not cell performance guarantees.
        allowance=.4, residual=.15, minChamber=6.90, limitThickness=[5.80, 6.00],
    )
    if not (cell["size"] == [53, 34, 6] and near(cell["chamber"], 7)
            and near(cell["air"], .65) and near(cell["film"], .10)
            and near(cell["tape"], .25) and near(cell["length"], 34) and near(cell["width"], 26)):
        raise ValueError("Unexpected battery stack; check the section readouts")
    bridges = []
    radius = max(math.hypot(x, y) for x, y, _ in coords("pcb"))
    for i in range(1, 5):
        name = f"edge_{i}"
        pts = coords(name)
        angles = [math.degrees(math.atan2(y, x)) % 360 for x, y, _ in pts]
        start, end = round(min(angles), 4), round(max(angles), 4)
        radii = sorted(set(round(math.hypot(x, y), 4) for x, y, _ in pts))
        levels = sorted(set(round(z, 4) for _, _, z in pts))
        if (len(radii) != 3 or len(levels) != 3 or not near(radii[1], radius)
                or not near(levels[1], pcb[2][0]) or levels[-1] >= pcb[2][1]):
            raise ValueError(f"Unexpected L section in {name}")
        a, r, b = radii
        z, underside, top = levels
        bridges.append(dict(
            name=name, start=start, end=end, angle=(start+end)/2, radius=r,
            wall=b, bottom=z, underside=underside, top=top, reveal=round(pcb[2][1]-top, 4),
            gap=round(b-r, 4), lap=round(r-a, 4), heel=round(underside-z, 4),
            arc=round(r*math.radians(end-start), 4),
        ))
    # Check all feet and the bearing surface of the insulating retainers.
    roof = bounds("rear")[2][0]
    film = bounds("retainers")[2]
    feet = [bounds(f"foot_{i}") for i in range(1,5)]
    centers = [[mid(x), mid(y)] for x,y,_ in feet]
    floor = dict(
        bottom=roof, inside=cell["floor"], thickness=round(cell["floor"]-roof,5),
        foot=size(feet[0][2]), footD=size(feet[0][0]), table=feet[0][2][0],
        film=size(film), clearance=round(film[0]-feet[0][2][0],5),
        stand=round(roof-feet[0][2][0],5), recess=round(feet[0][2][1]-roof,5),
        centers=centers,
    )
    if not (near(floor["thickness"],3.40) and near(floor["stand"],.50)
            and near(floor["recess"],.50) and near(floor["clearance"],.35)
            and near(floor["film"],.15) and near(floor["footD"],8)
            and all(z==feet[0][2] and near(size(x),8) for x,y,z in feet)):
        raise ValueError("Recheck continuous floor, retainers, support plane and foot thickness")
    return dict(cell=cell, bridges=bridges, base=floor)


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
    planes["button"] = dict(
        angles=[0],
        profiles={name: section(folder / f"{name}.stl", [0]) for name in ("front", "button", "switch", "pcb")},
    )
    # Section through the adhesive centre. Two separate radial profiles check
    # the uninterrupted floor under the battery and the four foot contacts.
    axis = marks["cell"]["sectionX"]
    planes["cell"] = dict(
        angles=[90], offset=-axis,
        profiles={name: section(folder / f"{name}.stl", [90], offset=-axis)
                  for name in ("rear", "pcb", "battery", "cell_bond", "insulator")},
    )
    angles = [0, 45, 90, 135]
    planes["floor"] = dict(angles=angles, profiles={
        name: section(folder / f"{name}.stl", angles)
        for name in ("rear", "cell_bond", "battery", "insulator", "pcb")
    })
    angles = [math.degrees(math.atan2(y,x)) % 360 for x,y in marks["base"]["centers"]]
    planes["foot"] = dict(angles=angles, profiles={
        name: section(folder / f"{name}.stl", angles, optional=name.startswith("foot_"))
        for name in ("rear", *GROUPS["pads"])
    })
    angles = [item["angle"] for item in marks["bridges"]]
    planes["bridge"] = dict(
        angles=angles,
        profiles={name: section(folder / f"{name}.stl", angles, optional=name.startswith("edge_"))
                  for name in ("rear", "pcb", "edge_1", "edge_2", "edge_3", "edge_4")},
    )
    return planes


def build(folder, output, fixtures, compress=True):
    meta = json.loads((folder / "scene.json").read_text(encoding="utf8"))
    colors = meta["colors"]
    marks = feature_positions(meta)
    names = sorted(p.stem for p in folder.glob("*.stl"))
    if set(names) != set(GROUP):
        raise ValueError(f"Check scene parts: {set(names) ^ set(GROUP)}")
    marks.update(inspect_fit(folder))
    if (marks["cell"]["center"] != meta["cell_center_xyz_mm"]
            or [[v["start"], v["end"]] for v in marks["bridges"]] != meta["edge_angles_deg"]
            or abs(marks["base"]["table"] - marks["tableZ"]) > 1.e-5
            or sorted(marks["base"]["centers"]) != sorted(marks["feet"])
            or set(marks["wires"]) != set(GROUPS["leads"])):
        raise ValueError("Scene coordinate manifest disagrees with the exported meshes")
    marks["slicePlane"] = SLICE_PLANE
    marks["sections"] = {
        name: section(folder / f"{name}.stl", marks["lock"]["angles_deg"]) for name in ("front", "rear")
    }
    marks["planes"] = make_cuts(folder, marks)
    # The two lanes in "packing" describe the permitted handling envelope for
    # temporary sheets, never a printable or installed part.
    # The clearance and release tools also stay out of the main assembly.

    marks["fixtures"] = []
    for name, angle in [("cradle", 0)] + [("lift", a) for a in marks["lock"]["pry_angles_deg"]] + [("packing", 0), ("receiver", 0)]:
        marks["fixtures"].append(dict(
            name=name, group=name, angle=angle, color={"receiver":"5FA8EB","packing":"F19434"}.get(name,"AB7AD1"), gloss=0,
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
        ("INSPECT", "inspect.js"),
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
    parser.add_argument("--fixtures", type=Path, required=True, help="Assembly-space cradle, lift, receiver and packing-envelope STL directory")
    parser.add_argument(
        "--plain", action="store_true", help="Skip compression for browsers without DecompressionStream"
    )
    options = parser.parse_args()
    build(options.scene, options.output, options.fixtures, not options.plain)
