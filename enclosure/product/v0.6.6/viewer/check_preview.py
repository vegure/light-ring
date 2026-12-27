#!/usr/bin/env python3
"""Check the embedded geometry against the assembly STL files. No browser required."""

import argparse
import base64
import json
import math
from pathlib import Path
import struct
import zlib

from build_viewer import GROUP, TRAVEL, feature_positions, make_cuts


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(folder, output, fixtures):
    meta = json.loads((folder / "scene.json").read_text(encoding="utf8"))
    html = output.read_text(encoding="utf8")
    require("connect-src 'none'" in html and "default-src 'none'" in html, "Missing offline policy")
    key = "const archive = "
    require(html.count(key) == 1, "Missing or duplicated scene")
    raw = html.partition(key)[-1].partition(";\n")[0]
    data = json.loads(raw)
    for name, value in feature_positions(meta).items():
        require(data[name] == value, f"Incorrect feature data: {name}")
    # Compare the displayed sections independently with the release geometry.
    sampled = json.loads(json.dumps(make_cuts(folder, data)))
    require(data["planes"] == sampled, "Stale bolt/pad profiles")
    names = sorted(p.stem for p in folder.glob("*.stl"))
    require(names == sorted(GROUP) == sorted(obj["name"] for obj in data["parts"]), "Incorrect part list")
    total = 0
    tools = data["fixtures"]
    angles = data["lock"]["pry_angles_deg"]
    require([(m["group"], m["angle"]) for m in tools] ==
            [("cradle", 0)] + [("lift", a) for a in angles], "Wrong assembly tools")
    tools_total = 0
    for obj in data["parts"] + tools:
        name = obj["name"]
        assembly = name in GROUP
        angle = math.radians(obj.get("angle", 0))
        u, v = math.cos(angle), math.sin(angle)
        if assembly:
            group = GROUP[name]
            require(
                obj["group"] == group
                and obj["lift"] == TRAVEL[group]
                and obj["color"] == meta["colors"][name],
                f"Incorrect placement or appearance: {name}",
            )
        content = base64.b64decode(obj["data"], validate=True)
        if data["compressed"]:
            content = zlib.decompress(content)
        mesh = memoryview(((folder if assembly else fixtures) / f"{name}.stl").read_bytes())
        count = struct.unpack_from("<I", mesh, 80)[0]
        require(count == obj["triangles"] and len(mesh) == 84 + count * 50, f"Triangle count: {name}")
        base = obj["vertices"] * 16
        stride = obj["stride"]
        require(stride in (2, 4) and len(content) == base + stride * count * 3, f"Buffer size: {name}")
        indices = struct.iter_unpack("<H" if stride == 2 else "<I", memoryview(content)[base:])
        coord = struct.Struct("<3f").unpack_from
        for i in range(count):
            for j in range(3):
                k = next(indices)[0] * 16
                xyz = coord(mesh, 96 + i * 50 + j * 12)
                if angle:
                    x, y, z = xyz
                    xyz = struct.unpack("<3f", struct.pack("<3f", u*x-v*y, v*x+u*y, z))
                if k >= base or xyz != coord(content, k):
                    raise ValueError(f"Geometry changed in {name} triangle {i} vertex {j}")
        if assembly:
            total += count
        else:
            tools_total += count
    lock = data["lock"]
    for i, (x, y, z) in enumerate(lock["heads_xyz_mm"]):
        peak = (math.hypot(x, y), z)
        contour = data["sections"]["front"][i]
        error = min(math.dist(peak, p) for loop in contour for p in loop)
        require(error < 0.0001, f"Check seated latch {i + 1}, miss {error} mm")
        ramp = lock["clip_peak_mm"] - lock["clip_set_mm"]
        shoulder = (peak[0] - ramp, peak[1] + ramp)
        socket = data["sections"]["rear"][i]
        require(
            min(math.dist(shoulder, p) for loop in socket for p in loop) < 0.0001,
            f"Check socket shoulder {i + 1}",
        )
    bounds = {obj["name"]: obj["bounds"][2] for obj in data["parts"]}

    def near(a, b):
        return abs(a - b) < 0.0001

    require(
        near(bounds["nuts"][1], lock["nut_z_mm"])
        and near(bounds["nuts"][0], lock["nut_z_mm"] - data["nutHeight"]),
        "Nut seat position",
    )
    require(near(bounds["nuts"][1] - bounds["rear"][0], 4.10), "Nut seat depth")
    require(near(bounds["nuts"][0] - bounds["screws"][0], 1.20), "Screw protrusion")
    require(near(bounds["screws"][0] - bounds["retainers"][1], 1.30), "Screw/film gap")
    require(near(bounds["screws"][1], lock["ear_top_mm"] + lock["screw_head_h_mm"]), "Head height")
    require(near(bounds["spacers"][1], 0.50) and near(bounds["spacers"][0], 0), "Washer height")
    require(near(bounds["upper"][0], lock["upper_base_mm"]), "Upper ring base")
    require(near(bounds["cushions"][0], lock["foam_land_z_mm"]) and
            near(bounds["cushions"][1], lock["upper_base_mm"]), "Foam contact planes")
    require(near(tools[0]["bounds"][2][1], lock["shell_floor_z_mm"] + lock["cradle_projection_mm"]),
            "Cradle support height")
    require(near(bounds["nuts"][0] - tools[0]["bounds"][2][1], 0.40), "Nut free travel")
    require(near(bounds["rear"][0], lock["shell_floor_z_mm"]), "Shell floor")
    require(near(bounds["retainers"][1], lock["film_face_z_mm"]), "Film face")
    # Check every outward half-section, including the thin film outside the flat floor.
    fastener = data["planes"]["bolt"]["profiles"]
    for i in range(len(data["holes"])):
        film = [z for loop in fastener["retainers"][i] for r, z in loop if r > 0]
        tip = min(z for loop in fastener["screws"][i] for r, z in loop if r > 0)
        require(
            near(min(film), -12.15) and near(max(film), -12.00)
            and near(max(film), bounds["rear"][0]) and near(tip - max(film), 1.30),
            f"External film or tip clearance at mounting hole {i+1}",
        )
    require(near(bounds["screws"][0], lock["screw_tip_z_mm"]), "Screw tip")
    require(near(lock["ear_top_mm"] - lock["screw_length_mm"], lock["screw_tip_z_mm"]), "Length")
    for i, center in enumerate(lock["foam_centers_mm"]):
        radius = math.hypot(*center)
        sections = data["planes"]["pad"]["profiles"]
        r_values = [r for loop in sections["cushions"][i] for r, _ in loop if r>0]
        require(near(min(r_values)+max(r_values), 2*radius) and
                abs(max(r_values)-min(r_values)-lock["foam_d_mm"]) < .002, f"Pad {i+1} centre")
        for name, z in [("baffle", bounds["cushions"][0]), ("upper", bounds["cushions"][1])]:
            edges = [r for loop in sections[name][i] for r, h in loop if near(h, z) and r>0]
            require(min(edges) < min(r_values) and max(edges) > max(r_values), f"Pad {i+1} seat")
        require(all(math.dist(center, hole) > (lock["foam_d_mm"] + lock["screw_d_h_limits_mm"][1][0])/2
                    for hole in data["holes"]), f"Pad {i+1} overlaps a screw head")
    print(
        f"PASS: {len(names)} assembly meshes, {total:,} triangles, {total * 3:,} ordered XYZ triples, "
        f"4 tool instances ({tools_total:,} triangles), 8 radial sections, 3 hooks and shoulders, "
        "nut depth, screw protrusion, end gap and independent foam seats"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--fixtures", type=Path, required=True)
    args = parser.parse_args()
    verify(args.scene, args.html, args.fixtures)
