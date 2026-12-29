"""Read back SLA meshes versus the production 0.6.10 mask and NC holes.

This independent planar check uses no CadQuery or design solids. All
allowances below are inspection targets, not guaranteed process capability.
"""

import csv
from hashlib import sha256
import json
from math import hypot, radians, sin
from pathlib import Path
import struct
import sys
from zipfile import ZipFile, Path as ZipPath

import shapely as sh
from shapely import Point, Polygon, box
from shapely.affinity import translate, rotate, scale
from pcb_reference import source_sha256

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LC = ROOT / "hardware/lceda"

sys.path.insert(0, str(ROOT / "docs/power-v0.6.10"))
from copper import read_layer, holes, require  # noqa: E402


def triangles(label, path, expected):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected, label)
    require(
        84 + 50 * struct.unpack_from("<I", raw, 80)[0] == len(raw), "binary STL only"
    )
    dz = {"baffle": 0.50, "spacer": 0.0, "upper": 4.04, "front": 7.34}[label]
    flip = -1.0 if label == "front" else 1.0
    return [
        tuple((x, flip * y, dz + flip * z) for x, y, z in (r[3:6], r[6:9], r[9:12]))
        for r in struct.iter_unpack("<12fH", raw[84:])
    ]


def face(data, z):
    g = sh.union_all(
        [
            Polygon([x[:2] for x in tri])
            for tri in data
            if all(abs(x[2] - z) < 1e-5 for x in tri)
        ]
    )
    require(g.is_valid and g.area > 1.0e-4, "empty or invalid plane")
    return g


def threshold(fit, mode):
    # Largest pure offset magnitude retaining the nominal fit. For angular
    # offsets the first collision may occur on the sound guide or relief.
    def gap(sign):
        a, b = 0.0, 5.0
        for _ in range(17):
            q = (a + b) / 2
            if fit(mode(sign * q)):
                a = q
            else:
                b = q
        return round(sign * a, 5)

    return [gap(-1), gap(1)]


def inspect(out, spacer, spacer_sha256):
    doc = json.loads((out / "checks.json").read_text())

    def mesh(key):
        if key == "spacer":
            return triangles(key, spacer, spacer_sha256)
        name = "stl/" + key + ".stl"
        return triangles(key, out / name, doc["files_sha256"][name])

    for name, h in doc["locked_sources"].items():
        require(source_sha256(name) == h, name)
    with ZipFile(LC / "release/LightRing-v0.6.10-Gerber.zip") as g:
        layer = read_layer(ZipPath(g, "Gerber_TopSolderMaskLayer.GTS"))
        mask = [translate(p, -100, 100) for p in layer["Pad"]]
        bores = holes(ZipPath(g, "Drill_NPTH_Through.DRL"))
        vias = [
            translate(p, -100, 100).buffer(d / 2, quad_segs=40)
            for p, d in holes(ZipPath(g, "Drill_PTH_Through.DRL"))
        ]
    centres = [translate(p, -100, 100) for p, d in bores if d == 2.2]
    (mic,) = [translate(p, -100, 100) for p, d in bores if d == 0.5]
    require(len(centres) == 4, "bore count")
    require(all(abs(hypot(p.x, p.y) - 28.5) < 0.0002 for p in centres), "pitch circle")
    # Exclude exactly the four hole apertures and retain the sound opening.
    openings = [p for p in mask if min(p.distance(x) for x in centres) > 1.0e-6]
    require(len(mask) == 479 and len(openings) == 475, "top mask registration changed")
    with (LC / "verification/placements.csv").open(encoding="utf-8-sig") as f:
        top = {
            r["Reference"]: (
                float(r["X_mm"]) - 100,
                float(r["Y_mm"]) + 100,
                float(r["Rotation_deg"]),
            )
            for r in csv.DictReader(f)
            if r["Side"] == "Top"
        }

    require(len(top) == doc["source"]["top"] == 153, "top side placement count")

    def boxes(pre, w, h):
        return {
            key: translate(rotate(box(-w / 2, -h / 2, w / 2, h / 2), a), x, y)
            for key, (x, y, a) in top.items()
            if key.startswith(pre)
        }

    led, cap = boxes("D", 2.0, 2.0), boxes("C", 1.0, 0.5)
    require(len(led) == len(cap) == 76, "populated light wells")
    lower = mesh("baffle")
    bottom = face(lower, 0.50)
    full = face(lower, 6.22)
    # Ear tops share Z with the tie undersides. Keep just the four short rectangular bridges.
    faces = face(lower, 1.50)
    ties = sh.union_all(
        [g for g in faces.geoms if hypot(g.centroid.x, g.centroid.y) < 26.5]
    )
    lips = face(lower, 5.35)
    up = mesh("upper")
    ledge = face(up, 4.04)
    rim = face(up, 6.54)
    grooves = face(mesh("front"), 6.54)
    shim = face(mesh("spacer"), 0.0)
    shims = sh.union_all([translate(shim, p.x, p.y) for p in centres])

    def projected(foot):
        nearest = min(openings, key=foot.distance)

        def target(pts):
            d, k = min((foot.distance(v), k) for k, v in pts.items())
            return [round(d, 5), k]

        nonmetal = int(sum(foot.intersects(x) for x in vias))
        pads = int(sum(foot.intersects(x) for x in openings))
        return dict(
            nearest_mask_mm=round(foot.distance(nearest), 5),
            other_mask_overlaps=pads,
            nearest_led=target(led),
            nearest_cap=target(cap),
            plated_drill_projections=nonmetal,
        )

    data = {
        key: projected(g)
        for key, g in [
            ("lower_with_ears", bottom),
            ("insulators", shims),
            ("tie_bottom", ties),
            ("upper_shelves", ledge),
            ("guide_lips", lips),
        ]
    }
    # Independent readback: check all four split pad sites directly from
    # the two STL plane boundaries. Any sign error or missing seat must fail.
    flats = face(lower, 2.39)
    pads = [Point(*xy) for xy in doc["lock"]["foam_centers_mm"]]
    residual_seat = []
    for pt in pads:
        require(flats.contains(pt) and ledge.contains(pt), "missing PU seat")
        keep = min(pt.distance(x.boundary) for x in (flats, ledge)) - 1.5
        require(keep > 0.59, "PU station too small")
        residual_seat.append(round(keep, 5))
    data["pad_lands"] = projected(flats)
    top_edge = sh.union_all([full, rim])
    rtop = max(hypot(*p) for p in sh.get_coordinates(top_edge))
    slot_gap = grooves.boundary.distance(top_edge)
    # Conservative Hausdorff bound. Relative motion, not absolute PCB error.
    total = 0.12 + rtop * 0.0015 + 2 * rtop * sin(radians(0.12) * 0.5) + 0.06
    combined = translate(full, 0.35, -0.35)
    crowd = translate(grooves, -0.15, 0.15)
    require(
        not crowd.contains(combined) and slot_gap - total > 0.25,
        "registration extremes",
    )
    require(grooves.contains(top_edge), "lid clearance lost")
    require(not ledge.intersects(lips), "raised light trap meets canopy")
    require(
        not (
            data["lower_with_ears"]["other_mask_overlaps"]
            or data["insulators"]["other_mask_overlaps"]
        ),
        "low section touches unmasked features",
    )
    gap = bottom.distance(sh.union_all(openings))
    # Each budget pertains to one interface. Do not add PCB movement twice.
    margin = gap - hypot(0.20, 0.20) - 0.08 - 0.02
    require(margin > 0.25, "low wall loses solder budget")
    keep = sh.union_all([Point(p.x, p.y).buffer(1.0, quad_segs=160) for p in centres])
    head = sh.union_all([Point(p.x, p.y).buffer(1.9, quad_segs=160) for p in centres])
    guide_clear = mic.distance(bottom) - 1.5
    duct_above = mic.distance(ledge) - 1.5
    require(min(guide_clear, duct_above) > 0.22, "duct has no installation allowance")

    def nearby(g, distance):
        return [
            [round(x.centroid.x, 4), round(x.centroid.y, 4)]
            for x in openings
            if g.distance(x) < distance
        ]

    solder_z = dict(
        total_z_allowance=0.10,
        bridge_sag=0.20,
        component_extra=0.15,
        led_height=0.84,
        capacitor_height=0.60,
        mask_top=0.04,
    )
    residual = dict(
        low_to_board=0.50 - 0.10 - 0.04,
        led_to_tie=1.50 - 0.10 - 0.84 - 0.15 - 0.20,
        capacitor_to_tie=1.50 - 0.10 - 0.60 - 0.15 - 0.20,
        low_to_led_xy=data["lower_with_ears"]["nearest_led"][0]
        - hypot(0.2, 0.2)
        - 0.08
        - 0.10,
        low_to_cap_xy=data["lower_with_ears"]["nearest_cap"][0]
        - hypot(0.2, 0.2)
        - 0.08
        - 0.10,
    )
    over_hood = nearby(ledge, 0.0001)
    require(
        len(over_hood) == 6 and all(abs(x) < 3.1 and 27 < y < 30 for x, y in over_hood),
        "Check sensor area",
    )
    require(min(residual.values()) > 0.10, "Conditional budget")
    require(
        len(ties.geoms) == 4 and all(5.7 < g.area / 1.10 < 6.6 for g in ties.geoms),
        "bridge support",
    )
    return dict(
        datum="Front view, USB-C down. XY projections, mm, not 3D solder heights.",
        board=dict(
            top_openings=len(mask),
            mounting_apertures=4,
            leds=len(led),
            caps=len(cap),
            mounts=[[p.x, p.y] for p in centres],
            mic=[mic.x, mic.y],
        ),
        planar=data,
        foam_seat_surround_mm=residual_seat,
        lower_solder_budget_mm=round(margin, 5),
        closest_mask_centres_mm=nearby(bottom, gap + 0.001),
        upper_overlap_centres_mm=over_hood,
        shim_plated_hole_centres_mm=[
            [round(x.centroid.x, 4), round(x.centroid.y, 4)]
            for x in vias
            if shims.intersects(x)
        ],
        bridge_span_mm=round(max(x.area / 1.10 for x in ties.geoms), 5),
        trial_z_limits_mm=solder_z,
        trial_body_xy_extra_mm=0.10,
        conditional_remaining_mm={k: round(v, 5) for k, v in residual.items()},
        lower_solder_allowances_mm=dict(x=0.20, y=0.20, edge=0.08, mask=0.02),
        shim_to_shank_mm=round(keep.distance(shims), 5),
        ear_to_shank_mm=round(keep.distance(bottom), 5),
        bare_metal_head_via_projections=int(sum(head.intersects(x) for x in vias)),
        sound=dict(
            lower_radial_mm=round(guide_clear, 6), upper_radial_mm=round(duct_above, 6)
        ),
        registration=dict(
            both_top_edges_to_slot_mm=round(slot_gap, 6),
            joint_budget=dict(
                radial_offset_mm=0.12,
                relative_scale_percent=0.15,
                yaw_deg=0.12,
                local_pair_error_mm=0.06,
                outer_radius_mm=round(rtop, 5),
                maximum_displacement_mm=round(total, 5),
                remaining_mm=round(slot_gap - total, 5),
                opposing_offset_mm=[0.50, -0.50],
                opposing_inner_fits=crowd.contains(combined),
            ),
            lower_lip_top_to_upper_projection_mm=round(lips.distance(ledge), 6),
            angular_limit_deg=threshold(
                grooves.contains, lambda a: rotate(top_edge, a, origin=(0, 0))
            ),
            x_limit_mm=threshold(grooves.contains, lambda x: translate(top_edge, x, 0)),
            y_limit_mm=threshold(grooves.contains, lambda y: translate(top_edge, 0, y)),
            scale_limit_pct=threshold(
                grooves.contains,
                lambda d: scale(top_edge, 1 + d / 100, 1 + d / 100, origin=(0, 0)),
            ),
        ),
        bridge_bottom_z_mm=1.5,
        tie_count=len(ties.geoms),
    )
