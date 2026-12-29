#!/usr/bin/env python3
"""Check the embedded geometry against the assembly STL files. No browser required."""

import argparse
import base64
import json
import math
from pathlib import Path
import struct
import zlib

from build_viewer import GROUP, SLICE_PLANE, TRAVEL, feature_positions, inspect_fit, make_cuts, section


def require(ok, message):
    if not ok:
        raise ValueError(message)


def right_edges(loops, z):
    """Positive-radius crossings at a horizontal inspection plane."""
    edges = []
    for loop in loops:
        for (a, u), (b, v) in zip(loop, loop[1:] + loop[:1]):
            if (u <= z) != (v <= z):
                r = a + (b-a)*(z-u)/(v-u)
                if r > 0:
                    edges.append(r)
    return sorted(edges)


def verify(folder, output, fixtures):
    meta = json.loads((folder / "scene.json").read_text(encoding="utf8"))
    html = output.read_text(encoding="utf8")
    require(f"<title>Light Ring · 结构装配 v{meta['mechanical_version']}</title>" in html, "Stale page title")
    require("connect-src 'none'" in html and "default-src 'none'" in html, "Missing offline policy")
    key = "const archive = "
    require(html.count(key) == 1, "Missing or duplicated scene")
    raw = html.partition(key)[-1].partition(";\n")[0]
    data = json.loads(raw)
    for name, value in feature_positions(meta).items():
        require(data[name] == value, f"Incorrect feature data: {name}")
    for name, value in inspect_fit(folder).items():
        require(data[name] == value, f"Incorrect fitted dimensions: {name}")
    require(data["variant"] == "closed" and data["version"] == "0.6.10", "Expected closed release")
    require(not any("@@"+key+"@@" in html for key in ("STYLE","SCENE","RENDER","INSPECT","LOGIC"))
            and "通风版" not in html, "Incomplete or stale viewer")
    # Compare the displayed sections independently with the release geometry.
    sampled = json.loads(json.dumps(make_cuts(folder, data)))
    require(data["planes"] == sampled, "Stale radial or offset profiles")
    require(data["slicePlane"] == SLICE_PLANE, "Section offset")
    for name in ("front", "rear"):
        profiles = section(folder / f"{name}.stl", data["lock"]["angles_deg"])
        require(data["sections"][name] == json.loads(json.dumps(profiles)), "Stale latch profile: "+name)
    names = sorted(p.stem for p in folder.glob("*.stl"))
    require(names == sorted(GROUP) == sorted(obj["name"] for obj in data["parts"]), "Incorrect part list")
    total = 0
    tools = data["fixtures"]
    angles = data["lock"]["pry_angles_deg"]
    require([(m["group"], m["angle"]) for m in tools] ==
            [("cradle", 0)] + [("lift", a) for a in angles] + [("packing", 0), ("receiver", 0)], "Wrong assembly tools")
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
    def near(a, b, tol=.0001):
        return abs(a - b) < tol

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
        # The narrow air space at the root is separate from the thickness
        # of the arm. Measure both in all three actual sections.
        at_radius = lock["arm_root_z_mm"] + lock["arm_fillet_outer_mm"] + .02
        root = right_edges(contour, at_radius)
        arm = right_edges(contour, lock["arm_root_z_mm"] - .05)
        require(near(root[-2] - root[-3], lock["arm_root_clearance_mm"]), f"Latch root gap {i+1}")
        require(near(arm[-3] - arm[-4], lock["arm_thickness_mm"]), f"Latch wall {i+1}")
        require(near(shoulder[0], lock["heel_r_mm"]) and near(shoulder[1], lock["shoulder_z_mm"]),
                f"Latch shoulder definition {i+1}")
    bounds = {obj["name"]: obj["bounds"][2] for obj in data["parts"]}

    require(
        near(bounds["nuts"][1], lock["nut_z_mm"])
        and near(bounds["nuts"][0], lock["nut_z_mm"] - data["nutHeight"]),
        "Nut seat position",
    )
    require(near(bounds["nuts"][1] - bounds["rear"][0], 4.30), "Nut seat depth")
    require(near(bounds["nuts"][0] - bounds["screws"][0], 1.20), "Screw protrusion")
    require(near(bounds["screws"][0] - bounds["retainers"][1], 1.50), "Screw/film gap")
    require(near(bounds["screws"][1], lock["ear_top_mm"] + lock["screw_head_h_mm"]), "Head height")
    require(near(bounds["spacers"][1], 0.50) and near(bounds["spacers"][0], 0), "Washer height")
    require(near(bounds["upper"][0], lock["upper_base_mm"]) and
            near(bounds["upper"][1], lock["seat_z_mm"]), "Upper ring base and seat")
    require(near(bounds["baffle"][1], lock["inner_top_mm"]), "Inner ring top")
    require(near(bounds["cushions"][0], lock["foam_land_z_mm"]) and
            near(bounds["cushions"][1], lock["upper_base_mm"]), "Foam contact planes")
    require(near(tools[0]["bounds"][2][1], lock["shell_floor_z_mm"] + lock["cradle_projection_mm"]),
            "Cradle support height")
    require(near(bounds["nuts"][0] - tools[0]["bounds"][2][1], 0.70), "Nut free travel")
    require(near(bounds["rear"][0], lock["shell_floor_z_mm"]), "Shell floor")
    require(near(bounds["retainers"][1], lock["film_face_z_mm"]), "Film face")
    # Check every outward half-section, including the thin film outside the flat floor.
    fastener = data["planes"]["bolt"]["profiles"]
    jig = section(fixtures/"cradle.stl", data["planes"]["bolt"]["angles"])
    for i in range(len(data["holes"])):
        z = bounds["rear"][0] + lock["cradle_projection_mm"]/2
        well = right_edges(fastener["rear"][i], z)
        pin = right_edges(jig[i], z)
        require(len(pin) == 4 and near(pin[3]-pin[0],lock["collar_od_id_mm"][0])
                and near(pin[2]-pin[1],lock["collar_od_id_mm"][1]), f"Cradle sleeve {i+1}")
        require(near(well[-2]-well[-3],lock["counterbore_d_depth_mm"][0])
                and well[-3] < pin[0] < pin[3] < well[-2], f"Counterbore {i+1}")
        film = [z for loop in fastener["retainers"][i] for r, z in loop if r > 0]
        tip = min(z for loop in fastener["screws"][i] for r, z in loop if r > 0)
        require(
            near(min(film), -12.15) and near(max(film), -12.00)
            and near(max(film), bounds["rear"][0]) and near(tip - max(film), 1.50),
            f"External film or tip clearance at mounting hole {i+1}",
        )
    require(near(bounds["button"][0] - bounds["switch"][1], lock["button_air_mm"]), "Button air gap")
    for name in ("front", "rear"):
        outer = next(obj for obj in data["parts"] if obj["name"]==name)["bounds"]
        require(all(abs(abs(v)-data["radius"])<.008 for axes in outer[:2] for v in axes), name+" diameter")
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
    # The receiver is separate from the nut cradle. Its two diagonally
    # opposed pilots enter the board holes only once all four bolts are out.
    require(near(tools[-1]["bounds"][2][1],6.40) and near(tools[-1]["bounds"][2][0],-1), "Receiver Z")
    contours = section(fixtures/"receiver.stl",data["planes"]["bolt"]["angles"])
    for i, cut in enumerate(contours):
        center = math.hypot(*data["holes"][i])
        ledge = right_edges(cut, .12)
        require(len(ledge)==2 and near(sum(ledge)/2,center,.003)
                and near(ledge[1]-ledge[0],4.46,.005), f"Receiver seat {i+1}")
        pin = right_edges(cut,-.2)
        pcb = right_edges(fastener["pcb"][i],-.2)
        if i in (0,2):
            require(len(pin)==2 and near(pin[1]-pin[0],1.66,.005)
                    and any(a<pin[0]<pin[1]<b for a,b in zip(pcb[::2],pcb[1::2])),
                    f"Receiver pilot {i+1}")
        else:
            require(not pin, f"Unexpected receiver pilot {i+1}")
    # Compare the two temporary handling lanes with the nominal headroom
    # between the insulating film and PCB. Each raised tail exits at its own side.
    require(tools[-2]["name"] == "packing", "Missing temporary sheet envelope")
    require(near(tools[-2]["bounds"][2][0],bounds["insulator"][1])
            and near(tools[-2]["bounds"][2][1],12), "Working strip envelope")
    for sign in (-1,1):
        cut = section(fixtures/"packing.stl", [0 if sign==1 else 180], offset=5.80)[0]
        low = right_edges(cut,-2)
        tail = right_edges(cut,6.5)
        require(len(low)==1 and near(low[0],37.29) and len(tail)==2
                and near(tail[0],36.85) and near(tail[1],37.29), "Temporary strip tail")
        require(near(max(z for loop in cut for r,z in loop if r<36),bounds["pcb"][0]),
                "Temporary support against PCB without intrusion")
    inspect_sections(folder, data)
    print(
        f"PASS: {len(names)} assembly meshes, {total:,} triangles, {total * 3:,} ordered XYZ triples, "
        f"5 tool placements + temporary sheet envelope ({tools_total:,} triangles), receiver and 2 pilots, 8 radial sections plus button, 3 hooks and shoulders, "
        "arm and root gap, cradle, nut depth, screw protrusion, end gap, independent foam seats, "
        "battery and insulation stack, 6 wire terminals, 4 edge cuts, 4 radial cuts through the continuous base and 4 foot seats"
    )


def inspect_sections(folder, data):
    """Measure sections and endpoints independently from the nominal metadata."""
    planes = data["planes"]
    def near(a, b, e=.0001):
        return abs(a-b) < e

    def vertical(loops, x):
        hits = []
        for loop in loops:
            for (u, a), (v, b) in zip(loop, loop[1:]+loop[:1]):
                if (u <= x) != (v <= x):
                    hits.append(a+(x-u)*(b-a)/(v-u))
        return sorted(hits)

    cell = data["cell"]
    require(near(planes["cell"]["offset"], -cell["sectionX"]), "Offset section X")
    cp = planes["cell"]["profiles"]
    for y in (-10, -.5, 10):
        t0, t1 = vertical(cp["cell_bond"][0], y)
        z0, z1 = vertical(cp["battery"][0], y)
        u, v = vertical(cp["insulator"][0], y)
        circuit = vertical(cp["pcb"][0], y)[0]
        bottom, top = vertical(cp["rear"][0], y)[:2]
        require(near(t0, top) and near(t1, z0) and near(z1, u), f"Cell contact at Y={y}")
        require(near(circuit-top, 7) and near(t1-t0, .25) and near(z1-z0, 6)
                and near(v-u, .10) and near(circuit-v, .65), f"Cell stack at Y={y}")
        require(near(top-bottom,3.40) and near(bottom,-12), f"Continuous base at Y={y}")
    require(not vertical(cp["cell_bond"][0],13.1), "Single thermally conductive adhesive sheet extent")
    require(near(cell["air"]-cell["allowance"],.25) and near(cell["minChamber"]-sum(
            [cell["size"][2],cell["tape"],cell["film"],cell["allowance"]]),cell["residual"]),
            "Battery allowance or acceptance threshold")
    for key, route in data["wires"].items():
        xyz = {tri[j:j+3] for tri in struct.iter_unpack("<12f2x", (folder / (key+".stl")).read_bytes()[84:])
               for j in (3, 6, 9)}
        x, y, z = route["tangent_polygon_mm"][-1]
        end = [v for v in xyz if near(v[2], z)]
        radius = route["outer_mm"]*.5
        require(near(max(v[2] for v in xyz), -3.14) and len(end)>=8
                and all(near(math.hypot(a-x,b-y), radius, .001) for a,b,_ in end),
                f"Lead landing or diameter {key}")
        require(key == "lead_"+route["terminal"].lower(), f"Lead reference {key}")
    # Faceted radial meshes deviate from the nominal cylinder by a few µm.
    bp = planes["bridge"]["profiles"]
    for i, obj in enumerate(data["bridges"]):
        contour = bp[obj["name"]][i]
        board = right_edges(bp["pcb"][i], -1)[-1]
        wall = right_edges(bp["rear"][i], -1)[0]
        a, b = right_edges(contour, -1)
        c, d = right_edges(contour, -2)
        require(near(a, board, .01) and near(b, wall, .01) and near(b-a, obj["gap"], .01),
                f"Radial contact {i+1}")
        require(near(a-c, obj["lap"], .01) and near(d,b,.01), f"Back lap {i+1}")
        bottom, top = vertical(contour, obj["radius"]-.3)
        require(near(top-bottom, obj["heel"]) and near(top, cell["underside"]), f"Back thickness {i+1}")
        bottom, top = vertical(contour, obj["radius"]+.3)
        require(near(-top, obj["reveal"]) and near(bottom, obj["bottom"]), f"LED reveal {i+1}")

    floor = planes["floor"]["profiles"]["rear"]
    for k, loops in enumerate(floor):
        for i in range(-160,161):
            z0, z1 = vertical(loops, .1*i)[:2]
            require(near(z0,-12) and near(z1,-8.6), f"Continuous centre section {k} radius {i/10}")
    foot = planes["foot"]["profiles"]
    for k, xy in enumerate(data["base"]["centers"]):
        r = math.hypot(*xy)
        c = foot[f"foot_{k+1}"][k]
        a,b = right_edges(c,-12.25)
        require(near(a+b,2*r,.005) and near(b-a,8,.006), f"Foot {k+1} ID and span")
        seat = foot["rear"][k]
        for dx in (-3.5,0,3.5):
            lo,hi = vertical(c,r+dx)
            z = vertical(seat,r+dx)[0]
            require(near(lo,data["tableZ"]) and near(hi,-11.50) and near(z,hi), f"Foot seat {k+1}")
        require(near(vertical(seat,r-5)[0],-12), f"Outer datum next to foot {k+1}")
    for obj in data["parts"]:
        if obj["name"].startswith("foot_"):
            require(near(obj["bounds"][2][0],data["tableZ"])
                    and near(data["base"]["bottom"]-data["tableZ"],.50), "Table clearance")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--fixtures", type=Path, required=True)
    args = parser.parse_args()
    verify(args.scene, args.html, args.fixtures)
