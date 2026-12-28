# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Continuous axial order, ramp clearance, driver access and retention controls."""

from __future__ import annotations
import argparse
from hashlib import sha256
import itertools
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cadquery as cq
import mount as m
from mount import HERE, shape, require, build, base, rear
from inspect_fit import no_overlap

TOL = 0.005


def stages(v):
    """The sweep solver tests ‘lower never above upper’ over all XY overlaps.

    Fixtures inserted from the bottom are listed first. All parts in each
    co-moving group are rigid with respect to each other, except the two
    foam positions and lid cams checked separately. The return traverses
    the same relative poses with opposite velocity.
    """
    pcb = (
        "capacitors cell_terminations electronics leds lenses module pads pcb "
        "power_amp rt2 rt2_bond rt2_j6 rt2_j7 rt2_supports switch usb usb_tongue"
    ).split()
    base = ["rear", "nuts", "retainers"] + ["foot_" + str(i) for i in range(1, 5)]
    if v == "speaker":
        pcb += ["spk_joints"]
    cases = {
        "bottom_nuts": (["nuts"], ["rear"]),
        "adhesive_film": (["retainers"], ["nuts", "rear"]),
        "feet": (base[3:], base[:3]),
    }
    if v == "speaker":
        cases["speaker"] = (base[:], ["speaker", "spk_pads"])
        base.extend(cases["speaker"][1])
    for name, group in [
        ("dummy_pack", ["battery", "ntc_10k", "ntc_100k"]),
        ("board", pcb),
        ("insulators", ["spacers"]),
        ("lower", ["baffle"]),
        ("screws", ["screws"]),
        ("tool", ["driver"]),
        ("top_and_pads", ["upper", "cushions"]),
        ("duct", ["tube"]),
        ("cap_button", ["button"]),
    ]:
        cases[name] = (base[:], group)
        if name != "tool":
            base.extend(group)
    # The base skin is invariant. Check the inward-most (peak) and nominal
    # blade envelopes against all fixed objects other than the blind socket.
    cases["skin"] = (base[:], ["skin"])
    cases["armed"] = ([k for k in base if k != "rear"], ["front", "peak"])
    cases["bare_sweep_control"] = (["rear"], ["front", "free"])
    return cases


def stroke(exe, tmp, folder, variant):
    def path(name):
        ref = tmp / (name + ".stl")
        return os.path.relpath(ref if ref.is_file() else folder / ref.name, folder)

    cases = [
        (k, a, b)
        for k, (low, high) in stages(variant).items()
        for a, b in itertools.product(low, high)
    ]
    lines = "".join(f"{path(a)} {path(b)}\n" for k, a, b in cases)
    proc = subprocess.run(
        [exe], input=lines, cwd=folder, text=True, capture_output=True
    )
    require(proc.returncode == 0, proc.stderr or "sweep self-test")
    results = {}
    for (k, a, b), line in zip(cases, proc.stdout.splitlines(), strict=True):
        dist, x, y, z, n = map(float, line.split())
        if k == "bare_sweep_control":
            require(dist > 0.1, "A rigid catch should jam instead of sliding freely")
            results.setdefault("unflexed_withdrawal_mm", {})[b] = round(dist, 6)
            continue
        rec = results.setdefault(k, dict(pairs=0, mesh_blocks=0, max_reversal_mm=0.0))
        rec["pairs"] += 1
        rec["max_reversal_mm"] = max(rec["max_reversal_mm"], round(dist, 7))
        if dist > TOL:
            rec["mesh_blocks"] += 1
            print("BLOCK", variant, k, a, b, dist, x, y, z, flush=True)
    return results


def ramp(s):
    """Independent max of the actual front and back piecewise-linear profiles."""
    male = [
        (m.TIP, m.NOSE - (m.PEAK_Z - m.TIP)),
        (m.PEAK_Z, m.NOSE),
        (m.PEAK_Z + m.NOSE - m.TOE - m.BEAM, m.TOE + m.BEAM),
        (m.NECK, m.TOE + m.BEAM),
    ]
    female = [
        (m.WELL_END - s, m.WINDOW),
        (m.SHOULDER - m.WINDOW + m.HEEL - s, m.WINDOW),
        (m.SHOULDER - s, m.HEEL),
        (m.FLAT_END - s, m.HEEL),
        (m.FLAT_END + m.WINDOW - m.HEEL - s, m.WINDOW),
        (-s, m.WINDOW),
    ]

    def radial(pair, z):
        (low, a), (high, b) = pair
        return a + (b - a) * (z - low) / (high - low)

    depth = 0.0
    for a, b in itertools.product(zip(male, male[1:]), zip(female, female[1:])):
        lo = max(a[0][0], b[0][0])
        hi = min(a[1][0], b[1][0])
        if hi >= lo:
            depth = max(depth, *(radial(a, z) - radial(b, z) for z in (lo, hi)))
    return depth


def write_tools(tmp, p, b, skin):
    # Slim Ø4 steel shaft envelope starts on the top face. The handle
    # cannot descend between the walls. Shaft and head rotate concentrically.
    bit = m.hexagon(1.25, m.EAR + m.HEAD_H - 0.50, m.EAR + m.HEAD_H + 0.02)
    bit = bit.union(m.disc(1.99, m.EAR + m.HEAD_H, m.EAR + m.HEAD_H + 12.0))
    states = {
        "skin": skin,
        "peak": m.front(skin, m.PEAK),
        "free": m.front(skin, 0.0),
        "driver": m.at_holes(bit, b),
    }
    for k, v in states.items():
        build.save_mesh(shape(v), tmp / f"{k}.stl")
    return states


def driver_clearance(b, section):
    # Four slim cylindrical driver / head envelopes at their actual hard stop.
    # A 1/4-inch holder must stay above the rim, the actual bit is smaller.
    coins = shape(m.at_holes(m.disc(2.0, m.EAR, 16.0), b))
    too_wide = shape(m.at_holes(m.disc(3.175, m.EAR, 16.0), b))
    # The underside of the screw head bears on the ear by design. Only the
    # wall above the bearing plane is a lateral constraint.
    above = shape(section).intersect(m.disc(38.0, m.EAR, 16.0).val())
    gap = coins.distance(above)
    fail = too_wide.intersect(shape(section)).Volume()
    require(gap > 0.48 and fail > 0.5, "driver sensitivity")
    return dict(
        head_and_shaft_d_mm=4.0,
        gap_to_baffle_mm=round(gap, 6),
        wide_control_d_mm=6.35,
        wide_clash_mm3=round(fail, 4),
    )


def check_motion(tmp, p, b, skin, states):
    # The wall section is equivalent at all three hooks. Its Ø76/84 skin
    # bounds the real wall. Copies on stepped end stops are checked below.
    slab = (
        m.disc(p.radius, -8, 0)
        .cut(m.disc(38, -9, 1))
        .intersect(m.box(8, 9, -9, 1, (39, 0)))
    )
    local = shape(slab.cut(m.female()))
    slab_board = shape(m.disc(b.radius, -b.thickness, 0.0))
    cover = shape(m.front(skin, m.SET))
    carrier = m.lower(b)
    cap = m.upper(b)
    refs = base.board_items(b)
    stock = rear.mechanism(p, b, "vent")
    tray = shape(m.tray(stock["rear"], p, b))
    rear_step = shape(cq.importers.importStep(str(HERE / "output/step/rear-vent.step")))
    # Negative controls against actual shell before evaluating the contact law.
    unflexed = shape(states["free"]).intersect(rear_step).Volume()
    stuck = shape(states["free"]).translate((0, 0, 0.6)).intersect(rear_step).Volume()
    require(unflexed > 0.1 and stuck > unflexed, "lost positive retention")
    n = 3001
    err = max(abs(ramp(i / 1000) - m.lift(i / 1000)) for i in range(n))
    require(err < 1e-7, "incorrect onset curve")
    poses = []
    for s in (
        0,
        0.02,
        0.10,
        0.159,
        m.PEAK - m.SET,
        m.FLAT_END - m.PEAK_Z,
        m.RELEASE,
        6.6,
        7.18,
        7.6,
        0.16,
        0.169,
        0.171,
        0.18,
        0.25,
        0.26,
        0.45,
        0.66,
        0.80,
        0.85,
        0.88,
        0.98,
        1.13,
        1.23,
        1.28,
        1.5,
        2.0,
        2.8,
        3.20,
        4.50,
        5.62,
        6.0,
    ):
        d = m.lift(s)
        arm = m.blade(d).translate((0, 0, s))
        one = shape(arm)
        gap = one.distance(local)
        no_overlap(one, local, "cam")
        if d > 0:
            require(gap < 1e-6, "missing cam contact")
        board_gap = one.distance(slab_board)
        require(board_gap > 0.36, "arm brushes the edge of the PCB")
        # Check the reimported STEP, including all rotational copies and
        # the real opening of each blind pocket.
        all3 = shape(m.triple(arm))
        no_overlap(all3, rear_step, "release sweep")
        no_overlap(all3, refs["rt2_j6"], "RT2 positive")
        no_overlap(all3, refs["rt2_j7"], "RT2 negative")
        poses.append(
            dict(
                cover_lift_mm=s,
                deflection_mm=round(d, 5),
                socket_gap_mm=round(gap, 6),
                edge_gap_mm=round(board_gap, 6),
            )
        )
    poses.sort(key=lambda row: row["cover_lift_mm"])
    require(
        len(poses) == len({round(row["cover_lift_mm"], 5) for row in poses}),
        "duplicate pose",
    )
    # Local 1.08 mm x 3.6 mm plastic pick enters at the seam. Check its
    # reach up to the inboard end of the shallow pocket, not human fingers.
    pick = m.box(3.82, 3.60, 0.05, 1.13, (42.99, 0.0))
    picks = shape(m.triple(pick, m.PICKS))
    for obj in (cover, rear_step, slab_board):
        no_overlap(picks, obj, "release tip")

    def lift(a, s):
        return shape(a).translate((0, 0, s))

    # Tip has a straight path, passed through all four mounting axes.
    no_overlap(shape(states["driver"]), shape(carrier), "driver access")
    no_overlap(shape(states["driver"]), shape(m.hardware(p, b)["screws"]), "bit socket")
    driver = driver_clearance(b, carrier)
    pre = m.PAD_FREE - (m.TOP_BASE - m.PAD_Z)
    for s in (0.0, 0.08, 0.16, 0.30, 0.35, 0.55, 0.8, 1.30, 3.0):
        # Upper ring rides on soft pads until it meets the groove floor.
        up = lift(cap, min(pre, s))
        lid = shape(m.front(skin, m.lift(s))).translate((0, 0, s))
        no_overlap(up, lid, "upper engagement")
        no_overlap(shape(carrier), up, "interleaving rim")
        foam = shape(m.at_pads(m.PAD_D / 2, m.PAD_Z, m.TOP_BASE + min(pre, s)))
        for side in [shape(carrier), up]:
            no_overlap(foam, side, "foam at nominal XY")
            require(foam.distance(side) < 1.0e-6, "foam lost contact")
        no_overlap(foam, shape(m.hardware(p, b)["screws"]), "foam touches screw")
        no_overlap(shape(carrier), lid, "inner groove")
        if s <= pre + 1e-6:
            require(up.distance(lid) < 1e-6, "missing pad compression")
    for obj in [shape(carrier), shape(cap), cover]:
        no_overlap(m.disc(0.425, 0, 8, b.mic).val(), obj, "acoustic witness")
    tip = m.disc(0.225, -b.thickness, 8, b.mic).val()
    for obj in (refs["pcb"], shape(stock["tube"])):
        no_overlap(tip, obj, "sound path")
    # Negative controls. A half turn should not fit the USB key/three pockets,
    # and reversing the upper ring puts its five hoods into the face.
    mislid = shape(m.turn(m.front(skin, m.SET), 180)).intersect(tray).Volume()
    inv = shape(
        cap.rotate(
            (0, 0, (m.TOP_BASE + m.SLOT) / 2), (1, 0, (m.TOP_BASE + m.SLOT) / 2), 180
        )
    )
    upside = inv.intersect(cover).Volume()
    require(mislid > 0.2 and upside > 1.0, "lost indexing")
    return dict(
        law_max_error_mm=err,
        section_samples=n,
        states=sorted(poses, key=lambda p: p["cover_lift_mm"]),
        flexures=3,
        rigid_intersection_mm3=round(unflexed, 6),
        no_flex_partial_lift_mm3=round(stuck, 6),
        min_sampled_pcb_clearance_mm=min(r["edge_gap_mm"] for r in poses),
        upper_travel_mm=round(pre, 4),
        pad_compression_pct=round(100 * pre / m.PAD_FREE, 2),
        pick_size_mm=[1.08, 3.60],
        pick_nearest_radius_mm=41.08,
        upside_down_upper_clash_mm3=round(upside, 4),
        wrong_azimuth_cover_clash_mm3=round(mislid, 4),
        mic_witness_d_mm=0.45,
        mic_extra_radius_mm=0.20,
        driver=driver,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path)
    ap.add_argument("--vent-only", action="store_true")
    args = ap.parse_args()
    path = args.scene.resolve()
    p = m.params()
    b, _ = base.load_board()
    skin = m.front_blank(p, b)
    report = dict(
        method="Continuous overlap of projected triangles, separate cam profile and exact solids.",
        excluded="Threads, torque, adhesive peel, real wiring flex and acoustic seals. Speaker leads checked in final pose only.",
        tolerance_mm=TOL,
        minimum_projected_area_mm2=1.0e-10,
        variants={},
        scene_hashes={},
    )
    with TemporaryDirectory(dir=path.parent) as dr:
        tmp = Path(dr)
        exe = tmp / "sweep"
        subprocess.run(
            ["c++", "-std=c++17", "-O3", str(m.SWEEP), "-o", str(exe)], check=True
        )
        states = write_tools(tmp, p, b, skin)
        for variant in ["vent"] if args.vent_only else rear.VARIANTS:
            f = path if variant == "vent" else path.with_name(path.name + "-" + variant)
            res = stroke(exe, tmp, f, variant)
            results = [r for r in res.values() if "pairs" in r]
            count = sum(r["pairs"] for r in results)
            blocks = sum(r["mesh_blocks"] for r in results)
            print(variant, count, blocks, res["unflexed_withdrawal_mm"], flush=True)
            report["variants"][variant] = dict(pairs=count, blocks=blocks, steps=res)
            report["scene_hashes"][variant] = {
                a.stem: sha256(a.read_bytes()).hexdigest()
                for a in sorted(f.glob("*.stl"))
            }
            require(not blocks, "blocked transition")
        if not args.vent_only:
            report["contact"] = check_motion(tmp, p, b, skin, states)
            build.write_json(HERE / "output" / "motion.json", report)


if __name__ == "__main__":
    main()
