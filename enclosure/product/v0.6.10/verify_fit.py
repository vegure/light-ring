# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""Engineering envelopes and discrete failure witnesses for the v0.6.10 closed build.

Dimensions in mm. All selection criteria below are project limits, not SLA
guarantees. Board, joint and battery shapes are mechanical bounding volumes.
"""

import math
from itertools import combinations
import json
import csv
import numpy as np
import cadquery as cq
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
import design as d
from design import m, box, disc, shape, require, legacy, OUT, build
from build import bounds_of, boxes_overlap, BUTTON_XY, MIC_XY, USB_X, USB_Z, TRAVEL
from inspect_fit import no_overlap, full_wall, check_probe, check_cover
import harness as h
from assembly import centreline, R_WIRE
from mount import parts
from math import hypot, dist


def volume(shape):
    return sum(abs(s.Volume()) for s in shape.Solids())


def check_inputs():
    doc = json.loads((OUT / "checks.json").read_text())
    require(doc["mechanical_version"] == d.VERSION, "stale build")
    for rel, digest in doc["files_sha256"].items():
        require(legacy.sha(OUT / rel) == digest, rel)
    return doc


def read(part, folder="step"):
    return shape(cq.importers.importStep(str(OUT / folder / (part + ".step"))))


def check_fit(items, mechanical, p, b):
    """逐对检查结构件及其与板上器件包络的交集。板内布局引用已冻结的 v0.6.10 装配基准。"""
    bounds = {name: bounds_of(obj) for name, obj in items.items()}
    checked = 0
    exact = 0

    def clear(name, obj, other):
        nonlocal checked, exact
        checked += 1
        if not boxes_overlap(
            bounds[name] if name in bounds else bounds_of(obj), bounds[other]
        ):
            return
        exact += 1
        common = obj.intersect(items[other])
        volume = sum(abs(s.Volume()) for s in common.Solids())
        require(volume < 1e-5, f"装配干涉 {name} × {other}：{volume:.6f} mm³")

    for a, c in combinations(items, 2):
        if a in mechanical or c in mechanical:
            clear(a, items[a], c)

    assembly_pairs, boolean_pairs = checked, exact

    # 正偏移延长压杆，缩短剩余行程。负偏移增加空行程。
    travel = TRAVEL - p.cap_delta
    require(travel > 0, "按键预压超出开关行程")
    pressed = items["button"].translate((0, 0, -travel))
    down = shape(b.switch(press=TRAVEL))
    require(
        abs(bounds_of(pressed).zmin - bounds_of(down).zmax) < 1e-4,
        "按到底时开关与压杆高度不一致",
    )
    for name in items:
        if name not in ("button", "switch"):
            clear("button_pressed", pressed, name)
    require(
        sum(s.Volume() for s in pressed.intersect(down).Solids()) < 1e-5,
        "按到底时压杆与开关本体干涉",
    )
    # The guide, flange and plunger are concentric and round. One radial
    # offset represents any direction of lateral play in this interface.
    for button, switch in ((items["button"], items["switch"]), (pressed, down)):
        shifted = button.translate((BUTTON_XY, 0, 0))
        clear("button_offset", shifted, "front")
        require(shifted.intersect(switch).Volume() < 1e-5, "偏心按键与开关干涉")

    # 用方角外包络扫过允许的横向和高度偏差。金属段只到简化插座端面。
    usb = bounds["usb"]
    x, z = usb.center.x, usb.center.z
    width = usb.xlen + 2 * USB_X
    base = usb.zmin - USB_Z
    shell = parts._box(width, usb.ylen, base, usb.zmax + USB_Z, (x, usb.center.y)).val()
    entry = parts._box(width, usb.ylen, base, 1, (x, usb.center.y)).val()
    clear("usb_vertical_entry", entry, "rear")

    def plug(w, h, r, y):
        d = p.radius + 5 + y
        return (
            cq.Workplane("XY")
            .box(w + 2 * USB_X, d, h + 2 * USB_Z)
            .edges("|Y")
            .fillet(r)
            .translate((x, y - d / 2, z))
            .val()
        )

    for name in ("front", "rear"):
        clear("usb_offset", shell, name)
        clear("plug_grip", plug(12.6, 6.6, 1.6, -38.8), name)
        clear("plug_tip", plug(8.4, 2.6, 1.2, usb.ymin), name)
    clear("usb_offset", shell, "power_amp")
    # 声孔需贯穿前盖、硅胶管及 PCB，对准麦克风声口。
    bore = cq.Solid.makeCylinder(0.225, p.front_h + b.thickness, (*b.mic, -b.thickness))
    for name in ("front", "tube", "pcb", "baffle"):
        clear("mic_path", bore, name)
    shifted_bore = cq.Solid.makeCylinder(0.225 + MIC_XY, p.front_h, (*b.mic, 0))
    for name in ("front", "tube", "baffle"):
        clear("mic_offset", shifted_bore, name)

    return dict(
        assembly_pairs=assembly_pairs,
        exact_assembly_pairs=boolean_pairs,
        including_functional_envelopes=checked,
        booleans_including_functional=exact,
        threshold_mm3=1e-5,
        interferences=0,
        button_xy=BUTTON_XY,
        button_stroke_mm=round(travel, 4),
        microphone_d_mm=0.45,
        microphone_offset_mm=MIC_XY,
        usb_entry_width_mm=round(width, 4),
        usb_grip_wh_mm=[12.60, 6.60],
        usb_offset_xz_mm=[USB_X, USB_Z],
        usb_offset_to_case_min_mm=round(
            min(shell.distance(items[n]) for n in ("front", "rear")), 5
        ),
    )


def socket(a):
    p, b, items = a["p"], a["b"], a["items"]
    rear = read("rear-closed")
    old = shape(cq.importers.importStep(str(d.PREV / "output/step/rear-closed.step")))
    # The entire side profile and blind fastener pockets stay unchanged.
    cover = check_cover(rear, p, b, "closed")
    legacy_checks = legacy.verify_housing(rear, p, b, "closed")
    legacy_checks.pop("film_gap_to_table_mm")
    require(
        len(cover["vents"]) == 0 and cover["projected_slot_area_total_mm2"] == 0,
        "vented wall",
    )
    # Compare the whole immutable ring R>=32 and the four mounting stacks.
    # Includes USB throat, side supports, latches and foot sockets.
    masks = [shape(m.ring(38.0, 6.0, -13, 1))]
    masks += [shape(disc(3.70, -12.2, 0.1, xy)) for xy in b.holes]
    invariants = []
    for zone in masks:
        x, y = old.intersect(zone), rear.intersect(zone)
        delta = [volume(x.cut(y)), volume(y.cut(x))]
        require(
            min(volume(x), volume(y)) > 100 and max(delta) < 1e-5,
            "outside or hole stack changed " + str(delta),
        )
        invariants.append([round(v, 8) for v in delta])
    # The continuous base is measured directly on the re-imported body.
    # The generous central witness does not include the eccentric screw holes.
    datum = bounds_of(rear).zmin
    require(abs(datum + 12) < 1e-5, "bottom datum")
    solid = shape(disc(25.0, -12.00, -8.60))
    full_wall(rear, solid, "solid centre deck")
    plain = shape(d.four_stops(cq.Workplane(obj=old)))
    diffs = [volume(plain.cut(rear)), volume(rear.cut(plain))]
    require(max(diffs) < 1e-5, "unexpected change beyond four stops")
    pad = items["cell_bond"]
    area = pad.Volume() / d.BOND
    require(abs(area - (34 * 26 - (4 - math.pi) * 16)) < 1e-4, "paste outline")
    diff = volume(pad.cut(read("cell-bond", "reference")))
    require(diff < 1e-5, "pad STEP mismatch")
    for k, obj, dz in [("battery", items["battery"], d.BOND), ("rear", rear, -d.BOND)]:
        require(pad.distance(obj) < 1e-6, k + " bond gap")
        no_overlap(pad, obj, k + " penetrates bond")
        full_wall(obj, pad.translate((0, 0, dz)), k + " bond footprint")
    # Envelope of the whole adhesive patch displaced by up to 0.5 mm in
    # X and Y in addition to the registration error of the pack itself.
    guard = shape(box(35, 27, d.FLOOR, d.FLOOR + d.BOND, (0, 0)))
    full_wall(rear, guard.translate((0, 0, -d.BOND)), "PSA receiving face")
    for dx in [-0.50, 0.50]:
        for dy in [-0.50, 0.50]:
            full_wall(items["battery"], guard.translate((dx, dy, d.BOND)), "PSA land")
    # Compare centres, not average foot height. Keep the nut films off the desk.
    feet = [items[f"foot_{i}"] for i in range(1, 5)]
    table = min(bounds_of(o).zmin for o in feet)
    for o in feet:
        require(
            abs(bounds_of(o).zmin - table) < 1e-5 and o.distance(rear) < 1e-6,
            "foot support",
        )
    clear = bounds_of(items["retainers"]).zmin - table
    require(
        abs(clear - 0.35) < 1e-6 and abs(table + 12.50) < 1.0e-5, "film/table clearance"
    )
    return dict(
        unchanged_ring_and_four_holes_symmetric_difference_mm3=invariants,
        closed=cover,
        nut_and_tape=legacy_checks,
        datum_z_mm=round(table, 5),
        loaded_foot_deflection_not_modelled=True,
        foot_standoff_mm=d.GAP,
        tape_to_table_mm=round(clear, 4),
        plain_symmetric_difference_mm3=[round(v, 8) for v in diffs],
        solid_center_witness_diameter_mm=50,
        deck_thickness_mm=round(d.FLOOR - datum, 4),
        psa_xy_guard_mm=0.50,
        psa_area_mm2=round(area, 4),
        psa_bulk_K_per_W_at_0p6=round(250 / (area * 0.6), 5),
    )


def wire_checks(a):
    items, b = a["items"], a["b"]
    joints = items["cell_terminations"]
    solder = {q: (x, y, dx, dy) for q, x, y, dx, dy in b.cell_lands()}
    distances = {}
    wirepairs = {}
    for key in d.WIRE:
        part = items[key]
        ref = int(key.split("j")[1])
        label = f"J{ref}"
        body = items[h.OWNER[ref]]
        od, pts, radii = h.ROUTES[ref]
        tip = pts[-1]
        xp, yp, px, py = solder[label]
        endspare = min(px - abs(xp - tip[0]), py - abs(yp - tip[1])) - od / 2
        require(
            endspare >= 0.12 and abs(tip[2] + 3.14) < 1e-6, "lead end overhang " + key
        )
        own = []
        for term in joints.Solids():
            if term.distance(part) < 1e-6:
                own.append(dist(term.Center().toTuple()[:2], (xp, yp)))
        require(
            len(own) == 1 and own[0] < 1e-6 and body.distance(part) < 1e-6,
            "wire end " + key,
        )
        # Recover true tangent length before the first bend, not the
        # intersection of the two tangents in the route input table.
        x, y, z = map(cq.Vector, pts[:3])
        straight = (y - x).Length - radii[0] * math.tan((y - x).getAngle(z - y) / 2)
        length = a["route"][key]["dressed_length_mm"]
        direct = dist(pts[0], pts[-1])
        if ref in (4, 5):
            require(
                straight >= 3 and direct > 5 and length + 1.5 <= 15.5 - 4.0,
                "AT-2 bend, solder, land allowance or available length",
            )
        elif ref in (13, 14):
            require(straight >= 5.50 and direct > 5, "NT-4 clamping")
        elif ref in (2, 3):
            require(min(radii) >= 2.4, "battery pair bend radius")
        gaps = {
            k: round(part.distance(items[k]), 5)
            for k in (
                "rear",
                "cell_bond",
                "pcb",
                "electronics",
                "power_amp",
                "rt2_j6",
                "rt2_j7",
                "ntc_10k",
                "ntc_100k",
                "battery",
            )
            if k != h.OWNER[ref]
        }
        require(min(gaps.values()) >= 0.32, key + " vs adjacent object")
        distances[key] = dict(
            solder_pad_edge_mm=round(endspare, 4),
            straight_before_first_bend_mm=round(straight, 5),
            direct_head_to_termination_mm=round(direct, 4),
            length_mm=length,
            minimum_radius_mm=min(radii),
            clearances_mm=gaps,
        )
    for first, second in combinations(d.WIRE, 2):
        gap = items[first].distance(items[second])
        require(gap > 0.325, "wire-to-wire separation")
        wirepairs[first + "_" + second] = round(gap, 5)
    pitch = dist(h.ROUTES[4][1][0], h.ROUTES[5][1][0])
    require(abs(pitch - 2.54) < 1e-5, "AT pitch")
    # RT2 is a frozen board-mounted probe. Only its clash envelope and
    # terminal connectivity are checked, not its preforming procedure.
    rt2 = {n: centreline(n, b).distance(items["rear"]) for n in ("J6", "J7")}
    residual = min(rt2.values()) - R_WIRE - 0.015 - hypot(0.15, 0.35) - 0.30 - 0.20
    require(residual > 0.55, "RT2 vs rear")
    return dict(
        dressed=distances,
        interwire_mm=wirepairs,
        at2_pitch_mm=round(pitch, 5),
        min_wire_to_wire_mm=min(wirepairs.values()),
        trial_margins_mm={
            "form_and_registration_3d_per_lead": 0.10,
            "net_interwire": round(min(wirepairs.values()) - 2 * 0.10, 5),
            "net_wire_to_case_allowing_0p10_case": round(
                min(z["clearances_mm"]["rear"] for z in distances.values()) - 0.20, 5
            ),
            "net_end_to_own_pad_edge": round(
                min(z["solder_pad_edge_mm"] for z in distances.values()) - 0.10, 5
            ),
        },
        min_wire_to_case_mm=min(z["clearances_mm"]["rear"] for z in distances.values()),
        min_wire_to_adhesive_mm=min(
            z["clearances_mm"]["cell_bond"] for z in distances.values()
        ),
        east_stop_to_power_mm=round(
            min(a["rail"].distance(items["lead_j" + k]) for k in ("2", "3")), 5
        ),
        rt2=check_probe(a["refs"]),
        rt2_to_case_derated_mm=round(residual, 5),
        excluded="Bare lead joints, tail model choice, lead forming load, RT2 clamping, lithium qualification",
    )


def stack(a):
    items, p, b = a["items"], a["p"], a["b"]
    x, y = p.battery_xy
    cell = items["battery"]
    require(
        build.size(cell) == [53.0, 34.0, 6.0]
        and dist(cell.Center().toTuple(), (-1.25, 0.40, -5.35)) < 1e-6,
        "moved envelope",
    )
    for name in d.PACK:
        if name == "battery" or name in d.HEADS:
            require(
                abs(items[name].Volume() - a["prior"][name].Volume()) < 1e-5,
                "unchanged body",
            )
    bb = bounds_of(cell)
    top = bounds_of(items["insulator"]).zmax
    pcb_z = bounds_of(items["pcb"]).zmin
    height = pcb_z - bounds_of(items["cell_bond"]).zmin
    free = pcb_z - top
    require(abs(free - 0.65) < 1e-6 and abs(height - 7) < 1e-6, "stack")
    # +0.4 mm one-sided growth is an engineering qualification allowance,
    # deliberately not attributed to a supplier. Accumulated stack shift
    # includes adhesive/film, board flex, seat/print variation and measurement.
    max_lift = 0.10
    growth = 0.40
    spare = free - max_lift - growth
    require(spare >= 0.15 - 1e-6, "no residual cell space")
    # Full rectangle, including all corners, even where the film is inset.
    play = 0.50
    case_witness = shape(
        box(
            53 + 2 * play,
            34 + 2 * play,
            bb.zmin - 0.10,
            top + growth + max_lift,
            (x, y),
        )
    )
    board_witness = shape(
        box(
            53 + 2 * (play + 0.20),
            34 + 2 * (play + 0.20),
            bb.zmin - 0.10,
            top + growth + max_lift,
            (x, y),
        )
    )
    no_overlap(case_witness, items["rear"], "battery tolerance")
    for name in a["refs"]:
        no_overlap(board_witness, items[name], "swell to " + name)
    lands = list(b.rear_land_gaps(bounds_of(board_witness)))
    gap, pin = min(lands)
    require(gap > 0, "battery above a rear pad")
    # Probe-to-case displacement 0.30 vector + 0.10 Z. No unfounded
    # assumption that a bonded head can move through both end stops.
    head_margins = {}
    for key in d.HEADS:
        f = items[key]
        g1 = f.distance(items["rear"])
        g2 = f.distance(items["cell_terminations"])
        r1 = g1 - hypot(0.30, 0.10) - 0.10
        r2 = g2 - hypot(0.30 + 0.12, 0.10)
        require(min(r1, r2) > 0.10, "probe tolerance")
        head_margins[key] = [round(z, 5) for z in [g1, r1, g2, r2]]
    # Try a 0.05 mm overrun beyond the inward shift limit on the south stop.
    overrun = cell.translate((0, -0.55, 0))
    lateral = volume(overrun.intersect(items["rear"]))
    require(lateral > 0.1, "battery misregistration witness")
    # X/Y interference and vertical compression negatives use real CAD.
    wrong = shape(box(53, 34, bb.zmin, top + 0.70, (x, y)))
    overshoot = volume(wrong.intersect(items["pcb"]))
    require(overshoot > 75, "failed swollen-pack control")
    return dict(
        original_centre_mm=[
            round(v, 4) for v in a["prior"]["battery"].Center().toTuple()
        ],
        new_centre_mm=[round(v, 4) for v in cell.Center().toTuple()],
        limits_mm=build.size(cell),
        free_mm=round(free, 5),
        cavity_mm=round(height, 5),
        assumed_extra_thickness_mm=growth,
        z_budget_mm=max_lift,
        required_residual_mm=round(spare, 5),
        cell_xy_mm=0.5,
        registration_xy_mm=0.2,
        closest_rear_land=pin,
        rear_pad_xy_clearance_mm=round(gap, 5),
        gap_to_electronics_worst_mm=round(
            board_witness.distance(items["electronics"]), 5
        ),
        probe_case_then_terminal_nominal_residual_mm=head_margins,
        south_055_witness_mm3=round(lateral, 5),
        too_thick_witness_clash_mm3=round(overshoot, 5),
    )


def readback(a, meta):
    final = read("light-ring-closed")
    require(final.isValid(), "reimport assembly")
    labels = []
    solids = []
    for name, thing in a["items"].items():
        require(thing.isValid() and thing.Volume() > 0, name)
        group = thing.Solids()
        labels.extend([name] * len(group))
        solids.extend(group)
    targets = final.Solids()
    require(
        len(solids)
        == len(targets)
        == meta["assemblies"]["light-ring-closed"]["solids"],
        "reimport solid count",
    )

    # Each reimported body is used exactly once; classify by centre and
    # logarithmic volume, then compare all bounding faces and contents.
    def signature(o):
        b = bounds_of(o)
        return (
            *o.Center().toTuple(),
            math.log(abs(o.Volume())),
            b.xmin,
            b.xmax,
            b.ymin,
            b.ymax,
            b.zmin,
            b.zmax,
        )

    src = np.array([signature(q) for q in solids])
    dst = np.array([signature(q) for q in targets])
    row, col = linear_sum_assignment(cdist(src, dst))
    diff = np.abs(src[row] - dst[col])
    maxerr = np.max(diff, axis=0)
    groups = {}
    for i, label in enumerate(labels):
        rec = groups.setdefault(
            label,
            dict(
                n=0, max_bbox_error_mm=0, max_center_error_mm=0, max_rel_volume_error=0
            ),
        )
        rec["n"] += 1
        for f, v in (
            ("max_bbox_error_mm", max(diff[i, 4:])),
            ("max_center_error_mm", max(diff[i, :3])),
            ("max_rel_volume_error", math.expm1(diff[i, 3])),
        ):
            rec[f] = max(rec[f], round(float(v), 10))
    culprit = max(groups.items(), key=lambda r: r[1]["max_bbox_error_mm"])
    print("Reimport", maxerr, culprit, flush=True)
    require(
        max(maxerr[4:]) < 0.002
        and max(maxerr[:3]) < 0.002
        and math.expm1(maxerr[3]) < 0.0001,
        "STEP identity " + str(maxerr),
    )
    require(
        all(
            groups[k]["n"] == 4
            for k in ("nuts", "screws", "cushions", "spacers", "retainers")
        ),
        "hardware count",
    )
    require(groups["leds"]["n"] == 76, "LED count")
    return dict(
        solids=len(targets),
        groups=len(groups),
        by_name=groups,
        max_bbox_error_mm=float(max(maxerr[4:])),
        max_centroid_error_mm=float(max(maxerr[:3])),
        max_rel_volume_error=math.expm1(maxerr[3]),
    )


def tools_fit(a):
    b, parts_on_board = a["b"], a["items"]
    catcher = read("receiver", "tools")
    cradle = read("cradle", "tools")
    require(catcher.isValid() and cradle.isValid(), "tool solids")
    # Two independent supports. Do not put feet or retention seals under
    # the nut fixture. They are installed only after withdrawing the jig.
    in_place = (
        *a["refs"],
        *d.PACK,
        *d.edgepads.NAMES,
        "rear",
        "nuts",
    )
    for k in in_place:
        for tool in (catcher, cradle):
            no_overlap(tool, parts_on_board[k], k + " service")
    no_overlap(cradle, catcher, "nut fixture vs receiver")
    no_overlap(cradle, parts_on_board["screws"], "screw tip")
    require(
        catcher.distance(parts_on_board["pcb"]) < 1.0e-6,
        "tool support lost",
    )
    require(cradle.distance(parts_on_board["rear"]) < 1.0e-6, "nut support")
    gap = {
        k: round(catcher.distance(parts_on_board[k]), 5)
        for k in (
            "leds",
            "lenses",
            "pads",
            "capacitors",
            "switch",
            "electronics",
            "usb",
        )
    }
    require(min(gap.values()) > 1.4, "receiver fouls parts")
    require(
        volume(cradle.intersect(parts_on_board["retainers"])) > 1,
        "tool negative control",
    )
    return dict(
        receiver_holes=4,
        location_pegs=2,
        peg_radial_clearance_mm=round(b.hole_d / 2 - 0.83, 4),
        receiver_clearances_mm=gap,
        receiver_to_cradle_mm=round(cradle.distance(catcher), 5),
        holder_to_retainer_negative_mm3=round(
            volume(cradle.intersect(parts_on_board["retainers"])), 4
        ),
    )


def unchanged_gates(meta):
    # The free lid, ring set, buttons, and service aids use byte-identical
    # print and CAD files. Do not replace force/retention tests by a DRC.
    for name in ("front", "upper", "baffle", "button"):
        for ext in ("stl", "step"):
            key = ext + "/" + name + "." + ext
            require(
                meta["files_sha256"][key] == legacy.sha(d.PREV / "output" / key), key
            )
    import limits

    settings = limits.combined()
    import tolerances as tol

    lock = meta["lock"]
    fixed = json.loads((d.PREV / "output/checks.json").read_text())
    require(lock == fixed["lock"], "review upper tolerance assumptions")
    depth = fixed["variants"]["closed"]["seats"]["nut_pocket_depth_mm"]
    waist = lock["lower_top_mm"] - lock["base_z_mm"]
    corners = {}
    for key, scale, broad in (
        ("nominal", 0, False),
        ("inspected", 1, False),
        ("unselected", 1, True),
    ):
        bolt = tol.bolts(scale, depth, broad)
        stack = tol.stack(scale, waist, broad)
        corners[key] = dict(
            bolt={
                k: bolt[k]
                for k in (
                    "thread_beyond_nut_mm",
                    "forward_overlap_at_start_with_cradle_mm",
                    "cradle_to_seated_nut_mm",
                    "tip_to_bowed_film_mm",
                    "cradle_states",
                    "accepted_start_and_end",
                    "cannot_start_without_cradle",
                )
            },
            foam={
                k: stack[k]
                for k in (
                    "cases",
                    "compression_percent",
                    "head_to_hood_mm",
                    "lower_seam_mm",
                    "inner_top_space_mm",
                    "hard_hit",
                    "target_10_to_25",
                    "possible_with_single_site_trim",
                )
            },
        )
    require(
        corners["unselected"]["foam"]["hard_hit"]
        and corners["nominal"]["foam"]["compression_percent"] == [17.5, 17.5],
        "lost foam controls",
    )
    mixed = tol.common_trim([1.41, 1.92, 1.65, 1.65], [2.0] * 4)
    require(not mixed["acceptable"], "mixed pad witness")
    return dict(
        upper=settings,
        fastener_and_pad_corners=corners,
        no_single_trim_negative=mixed,
        geometry_identity="v0.6.7 lid, baffle pair, plunger and fasteners",
        preload=limits.preload(),
        pick=limits.tools(),
        scope="Upper hardware only. No inference of adhesive strength or lower case loads.",
    )


def loading(a):
    """Stationary witness and outgoing routes for individually withdrawn support leaves.
    Their collective occupied volume may only shrink during withdrawal.
    """
    import edgecheck

    groups = edgecheck.obstacles()
    parts = a["items"]
    walls = {
        k: parts[k] for k in (*a["refs"], *d.PACK, *d.edgepads.NAMES, "rear", "nuts")
    }
    walls.update(receiver=read("receiver", "tools"), cradle=read("cradle", "tools"))
    routes = list(d.shim_zones())
    paths = []
    for s, flat, tail in ((-1, *routes[:2]), (1, *routes[2:])):
        body = flat.fuse(tail)
        require(body.isValid() and len(body.Solids()) == 1, "shim tool")
        for k, part in walls.items():
            no_overlap(body, part, f"shim route {s} vs {k}")
        for k in ("insulator", "pcb"):
            require(flat.distance(walls[k]) < 1e-6, "shim loses datum " + k)

        # The assembled PCB model misses actual soldermask and silkscreen
        # relief. Cross-check the release corridor against the manufacturing
        # openings and ink, guarded by ±0.20 mm per axis in obstacles().
        def gap(q):
            x, y, w, h, r = q
            dx = max(0.0, -d.SHIM_X - s * x - w / 2, s * x - d.SHIM_EXIT[1] - w / 2)
            dy = max(0.0, abs(y - s * d.SHIM_Y) - d.SHIM_W / 2 - h / 2)
            return hypot(dx, dy) - r

        clear = {
            k: round(min(map(gap, groups[k])), 5)
            for k in ("parts", "solder_mask_openings", "bottom_legend")
        }
        require(min(clear.values()) > 0.05, f"exposed land or marking {clear}")
        covered = sum(gap(w) <= 0 for w in groups["via_lands"])
        edge = tail.distance(walls["pcb"])
        side = tail.distance(walls["rear"])
        require(min(edge, side) > 0.10, f"tab exit {edge} {side}")
        paths.append(
            dict(
                strip_y_mm=s * d.SHIM_Y,
                strip_width_mm=d.SHIM_W,
                inner_end_x_mm=-s * d.SHIM_X,
                tail_x_mm=sorted(s * v for v in d.SHIM_EXIT),
                guard_xy_mm=edgecheck.XY,
                guarded_mm=clear,
                guarded_via_count=covered,
                tail_to_board_mm=round(edge, 5),
                tail_to_wall_mm=round(side, 5),
                tail_to_bridge_mm=round(
                    min(tail.distance(walls[k]) for k in d.edgepads.NAMES), 5
                ),
            )
        )
    # The full handling envelope must block the lid. Never start frame
    # installation before all strips have been removed and accounted for.
    lid_hit = volume(d.packing().intersect(parts["front"]))
    require(lid_hit > 0.5, "missing upper interlock witness")
    # Mirroring the exit or adding excess material must be rejected.
    thick = volume(routes[0].translate((0, 0, -0.05)).intersect(parts["insulator"]))
    mirrored = volume(
        routes[1].translate((0, 2 * d.SHIM_Y, 0)).intersect(parts["rear"])
    )
    require(thick > 1 and mirrored > 0.1, "shim controls")
    return dict(
        paths=paths,
        nominal_layers_0p05_per_side=13,
        two_tail_tracks_width_mm=0.50,
        max_thickness_per_track_mm=0.35,
        retained_tab_to_lid_negative_mm3=round(lid_hit, 5),
        overheight_negative_mm3=round(thick, 5),
        wrong_exit_negative_mm3=round(mirrored, 5),
        scope="Rigid loading and leaf corridors only. Covered vias, bow, contact load, friction and bend radius require a representative inert test.",
    )


def main():
    meta = check_inputs()
    a = d.make()
    require(
        a["hashes"] == meta["locked_sources"] and a["source"] == meta["source"],
        "stale PCBA",
    )
    motion = json.loads((OUT / "motion.json").read_text())
    require(
        motion["scene_sha256"] == meta["scene_sha256"] and motion["blocks"] == 0,
        "stale path analysis",
    )
    require(
        motion["packing_mm"]
        == dict(
            center_abs_y=d.SHIM_Y,
            width=d.SHIM_W,
            tail_abs_x=list(d.SHIM_EXIT),
            end_abs_x=d.SHIM_X,
        ),
        "stale loading fixture",
    )
    with (OUT / "walls.csv").open() as src:
        scans = list(csv.DictReader(src))
    files = {
        q.name for target in ("tools", "stl") for q in (OUT / target).glob("*.stl")
    }
    require(
        {r["part"] for r in scans} == files
        and all(
            int(row["misses"]) == 0 and float(row["min_opposing_mm"]) >= 0.79
            for row in scans
        ),
        "SLA wall scan",
    )
    report = dict(
        version=d.VERSION,
        release="mechanical checks only",
        board_version="0.6.10",
        wall_rays=sum(int(row["rays"]) for row in scans),
    )
    for k, func in [
        ("step", lambda: readback(a, meta)),
        ("housing", lambda: socket(a)),
        ("stack", lambda: stack(a)),
        ("wiring", lambda: wire_checks(a)),
        ("tools", lambda: tools_fit(a)),
        ("loading", lambda: loading(a)),
        (
            "assembly",
            lambda: check_fit(
                a["items"], a["items"].keys() - a["refs"].keys(), a["p"], a["b"]
            ),
        ),
        ("upper_checks", lambda: unchanged_gates(meta)),
    ]:
        result = func()
        print(k, "OK", flush=True)
        report[k] = result
    report["evidence"] = {
        k: legacy.sha(OUT / k)
        for k in (
            "checks.json",
            "walls.csv",
            "motion.json",
            "step/light-ring-closed.step",
            "step/rear-closed.step",
        )
    }
    build.write_json(OUT / "fit.json", report)


if __name__ == "__main__":
    main()
