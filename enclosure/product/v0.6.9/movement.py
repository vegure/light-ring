# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Continuous axial order, ramp clearance, driver access and retention controls."""

from __future__ import annotations
import argparse
import itertools
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cadquery as cq
import json
import design as d
from design import OUT
import aids
import mount as m
from motion import ramp, write_tools, driver_clearance
from mount import shape, require, build, base, rear
from inspect_fit import no_overlap

TOL = 0.005


def stages(variant):
    """Inverted loading with the PCB supported, silicone-free spacers withdrawn
    before locking. Only trial A may reverse the entire wired loading stroke.
    The upper hardware remains separable. Check dry withdrawal after a
    split of the side bridges leaves a small radial stub in each sector.
    """
    pcb = (
        "capacitors cell_terminations electronics leds lenses module pads pcb power_amp "
        "rt2 rt2_bond rt2_j6 rt2_j7 rt2_supports switch usb usb_tongue"
    ).split()
    core = ["rear", "nuts"]
    unit = [*pcb, *d.PACK]
    feet = [f"foot_{i}" for i in range(1, 5)]
    pre = ["lap_" + str(i) for i in range(1, 5)]
    split = ["stub_" + str(i) for i in range(1, 5)]
    wall = ["wall_" + str(i) for i in range(1, 5)]
    cases = {
        "bottom_nuts": (["nuts"], ["rear"]),
        "cradle_on": (["cradle"], core),
        "thermal_tape_on_pack": (["cell_bond"], ["battery", *d.HEADS]),
        "top_film": (["battery"], ["insulator"]),
        "preassembly_dry_fit_before_terminating_wires": (
            [k for k in d.PACK if k not in d.WIRE],
            pcb,
        ),
        "inverted_closure_with_tails": (
            core + ["cradle"],
            unit + pre + ["receiver", "packing"],
        ),
        "pack_over_shimmed_board_before_wiring": (
            [k for k in d.PACK if k not in d.WIRE],
            pcb + ["receiver", "packing"],
        ),
        "receiver_off": (unit + core + pre + ["cradle", "packing"], ["receiver"]),
        # The first closure stroke can run in reverse in A only. For B,
        # hold the untethered dummy upright in the base and lift only the
        # board with stubs. Neither test ever locks over temporary strips.
        "dry_B_unwired_board_install": (
            core + ["cradle"] + [k for k in d.PACK if k not in d.WIRE],
            pcb + pre,
        ),
        "dry_B_unwired_board_after_splitting": (
            core + wall + ["retainers"] + feet + [k for k in d.PACK if k not in d.WIRE],
            pcb + split,
        ),
    }
    base = core + unit + pre + ["cradle"]
    for name, group in [
        ("spacers", ["spacers"]),
        ("lower", ["baffle"]),
        ("four_screws", ["screws"]),
        ("tool", ["driver"]),
    ]:
        cases[name] = (base[:], group)
        if name != "tool":
            base.extend(group)
    base = [k for k in base if k not in pre and k != "cradle"]
    cases["retainers"] = (["retainers"], base[:])
    base += ["retainers"]
    cases["feet"] = (feet, base[:])
    base += feet
    base += list(d.edgepads.NAMES)
    for name, group in [
        ("upper_and_pads", ["upper", "cushions"]),
        ("duct", ["tube"]),
        ("cap_button", ["button"]),
    ]:
        cases[name] = (base[:], group)
        base.extend(group)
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
    stock = rear.mechanism(p, b, "closed")
    rear_step = shape(cq.importers.importStep(str(OUT / "step/rear-closed.step")))
    tray = rear_step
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
    path = ap.parse_args().scene.resolve()
    checks = json.loads((d.OUT / "checks.json").read_text())
    actual = {
        p.name: d.legacy.sha(p)
        for p in sorted(path.iterdir())
        if p.suffix in (".stl", ".json")
    }
    require(actual == checks["scene_sha256"], "stale scene")
    p = m.params()
    b, source = base.load_board()
    d.legacy.locked(source)
    skin = m.front_blank(p, b)
    with TemporaryDirectory() as dr:
        tmp = Path(dr)
        exe = tmp / "sweep"
        subprocess.run(
            ["c++", "-std=c++17", "-O3", str(m.SWEEP), "-o", str(exe)], check=True
        )
        states = write_tools(tmp, p, b, skin)
        build.save_mesh(shape(d.receiver(b)), tmp / "receiver.stl")
        build.save_mesh(shape(aids.cradle(b)), tmp / "cradle.stl")
        build.save_mesh(d.packing(), tmp / "packing.stl")
        for i, edge in enumerate(d.edgepads.assembly().values(), 1):
            for name, r, cut in (
                ("lap", 37.0, False),
                ("stub", 37.35, False),
                ("wall", 37.65, True),
            ):
                trim = shape(m.disc(r, -4.0, 1.0))
                part = edge.cut(trim) if cut else edge.intersect(trim)
                require(part.isValid() and part.Volume() > 0, "split sweep")
                build.save_mesh(part, tmp / (name + "_" + str(i) + ".stl"))
        res = stroke(exe, tmp, path, "closed")
        count = sum(r.get("pairs", 0) for r in res.values())
        blocks = sum(r.get("mesh_blocks", 0) for r in res.values())
        print("Directed projected pairs", count, "blockers", blocks, flush=True)
        require(not blocks, "blocked transition")
        report = dict(
            method="Continuous relative Z of overlapping triangle pairs. Inverted loading, co-moving insulated pack, wires, temporary strip envelopes and PCB. Unwired trial B uses nominal 0.30 mm radial splits in the side bridges.",
            tolerance_mm=TOL,
            trials=dict(
                A="Unbonded wired dummy. Reverse inverted_closure_with_tails before fitting any frame or lid.",
                B="No strips, leads or adhesive. Independent inert block stays on its seat when the board is lifted.",
                C="Bonded sample. Withdraw strips before fitting lower frame. No free board withdrawal.",
            ),
            minimum_projected_area_mm2=1e-10,
            excluded="No friction, tape activation pressure, strip flexure or withdrawal force, tab bending stress, wire loads, torque, inversion stability or foam forces. Do not lift a PCB tethered to a bonded pack.",
            packing_mm=dict(
                center_abs_y=d.SHIM_Y,
                width=d.SHIM_W,
                tail_abs_x=d.SHIM_EXIT,
                end_abs_x=d.SHIM_X,
            ),
            pairs=count,
            blocks=blocks,
            steps=res,
            contact=check_motion(tmp, p, b, skin, states),
            scene_sha256=actual,
        )
        print("Cam samples", len(report["contact"]["states"]), flush=True)
        build.write_json(d.OUT / "motion.json", report)


if __name__ == "__main__":
    main()
