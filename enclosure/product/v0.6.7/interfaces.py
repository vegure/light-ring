# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Independent service checks on reimported parts, not tessellation tolerances."""

from pathlib import Path
import json
import math
from hashlib import sha256
import cadquery as cq
import mount as m
from mount import require, shape, base
from inspect_fit import no_overlap

OUT = m.HERE / "output"


def readback(name):
    checks = json.loads((OUT / "checks.json").read_text())
    key = "step/" + name + ".step"
    f = OUT / key
    require(sha256(f.read_bytes()).hexdigest() == checks["files_sha256"][key], name)
    return shape(cq.importers.importStep(str(f)))


def dist(x, y):
    return round(x.distance(y), 6)


def overlap(x, y):
    return round(sum(abs(s.Volume()) for s in x.intersect(y).Solids()), 6)


def roll(obj, t):
    return obj.rotate((0, 0, 0), (0, 0, 1.0), t)


def interface(p, b):
    low, high, skin, base_shell = map(
        readback, ["baffle", "upper", "front", "rear-vent"]
    )
    hard = {k: shape(v) for k, v in m.hardware(p, b).items()}
    tube = shape(m.rear.mechanism(p, b, "vent")["tube"])
    before = low.distance(high)
    other = low.translate((0.55, 0, 0))
    bad = overlap(other, high)
    require(abs(before - 0.5) < 1.0e-4 and bad > 0.08, "lap witness")
    for a in range(0, 360, 30):
        offset = [0.40 * fn(math.radians(a)) for fn in (math.cos, math.sin)]
        no_overlap(low.translate((*offset, 0)), high, "radial window")
    # Primary orientation key is the sound channel. It can be missed when
    # placing the four ears on the board, before the actual tube is present.
    dummy = m.disc(1.50, 0, 5.84, b.mic).val()
    low_duct_contact = overlap(low.translate((0.40, 0, 0)), dummy)
    require(low_duct_contact > 0, "lower baffle to unshifted tube control")
    flipped = roll(low, 180.0)
    solid_screws = hard["screws"]
    no_overlap(flipped, solid_screws, "unexpected physical key")
    mis_upper = overlap(flipped, high)
    no_overlap(flipped, skin, "unexpected cover key")
    wrong = overlap(flipped, dummy)
    pitched = roll(high, 1.0)
    conflict = overlap(pitched, dummy)
    roof = overlap(pitched, skin)
    no_overlap(high, dummy, "duct")
    no_overlap(low, dummy, "duct")
    # A one-degree mistake now clears the roof yet crushes the tube. This
    # is a real assembly hazard, so exercise both signs and two thresholds.
    angle_sweep = {}
    for angle in (-1.5, -1.0, -0.50, 0.50, 1.0, 1.5):
        test = roll(high, angle)
        hit = overlap(test, dummy)
        top = overlap(test, skin)
        require((hit > 0) == (abs(angle) >= 1.0), "duct contact threshold")
        require((top > 0) == (abs(angle) >= 1.5), "lid contact threshold")
        angle_sweep[str(angle)] = dict(
            to_tube_mm3=hit,
            to_lid_mm3=top,
            to_lower_mm3=overlap(test, low),
            tube_gap_mm=dist(test, dummy),
        )
    require(wrong > 1 and conflict > 0 and roof == 0, "orientation key")
    # Use the outer envelope of the soft duct for gap measures.
    ducts = [dist(x, dummy) for x in (low, high)]
    require(
        abs(ducts[0] - 0.35) < 1.0e-4 and abs(ducts[1] - 0.35) < 1.0e-4, "tube witness"
    )
    no_overlap(tube, high, "tube to upper")

    # Reference face areas in compression per joint. Select planar end faces.
    def horizontal(obj, z):
        return [
            f
            for f in obj.Faces()
            if f.geomType() == "PLANE"
            and abs(f.Center().z - z) < 1.0e-6
            and abs(f.normalAt().z) > 0.999999
        ]

    def total(faces):
        return sum(s.Area() for s in faces)

    # Tie undersides are coplanar with each ear but have a downward normal.
    ear = total([f for f in horizontal(low, m.EAR) if f.normalAt().z > 0]) / 4.0
    seats = [
        f
        for f in horizontal(base_shell, -1.60)
        if min(math.dist(f.Center().toTuple()[:2], h) for h in b.holes) < 0.01
    ]
    require(len(seats) == 4, "four annular posts, excluding the five rim tabs")
    support = total(seats) / len(seats)
    require(abs(support - math.pi * (2.50**2 - 1.35**2)) < 1.0e-5, "seat throat")
    washer = total(horizontal(hard["spacers"], 0)) / 4.0
    nut = total(horizontal(hard["nuts"], m.NUT_Z)) / 4.0
    cushion = total(horizontal(hard["cushions"], m.TOP_BASE)) / 4.0
    # Subtract the through-throat and the ear hole, not just the screw OD.
    nut_face = nut - math.pi * (m.BORE**2 - 1.01**2)
    head = math.pi * ((m.HEAD_D / 2) ** 2 - m.EAR_HOLE_R**2)
    ear_washer = washer - math.pi * (m.EAR_HOLE_R**2 - (m.WASHER[1] / 2) ** 2)
    # Footprint is bounded below using the smallest specified diameter.
    # The socket is on top and now entirely outside the soft pad load path.
    min_head = math.pi * ((m.HEAD_LIMITS[0][0] / 2) ** 2 - m.EAR_HOLE_R**2)
    require(min_head > 3.45 and head > min_head and ear > head, "recheck head support")
    require(
        abs(
            total(horizontal(hard["screws"], m.EAR)) / 4.0
            - math.pi * ((m.HEAD_D / 2) ** 2 - 1.0**2)
        )
        < 1.0e-5,
        "head land not flat",
    )
    caps = [
        (hold, shape(m.at_holes(m.disc(d / 2, m.EAR, m.EAR + k), b)))
        for hold, (d, k) in zip(("small", "large"), m.HEAD_LIMITS)
    ]
    proof = {}
    for name, obj in caps:
        no_overlap(low, obj, "head v ear")
        no_overlap(high, obj, "head v light well")
        no_overlap(hard["cushions"], obj, "cushion on crown")
        top = dist(high, obj)
        require(top >= 0.7399, "head room")
        proof[name] = dict(under_hood_mm=top, to_foam_mm=dist(obj, hard["cushions"]))
    landing = shape(m.at_pads(1.5, m.PAD_Z, m.TOP_BASE))
    # Relative single-axis offset probes in the optical comparison.
    sensitive = []
    for dx, dy, yaw in [
        (0.2, 0, 0),
        (-0.2, 0, 0),
        (0, 0.2, 0),
        (0, -0.2, 0),
        (0, 0, 0.12),
        (0, 0, -0.12),
    ]:

        def change(x):
            return roll(x, yaw).translate((dx, dy, 0.0))

        shifted = change(high)
        for obstacle in [low, dummy, caps[-1][1]]:
            no_overlap(shifted, obstacle, "upper offsets")
        shifted_pad = change(landing)
        no_overlap(shifted_pad, low, "pad offset")
        # Inner edge versus groove in the translated cover. The clip system
        # re-centres elastically and is not part of this light-well test.
        no_overlap(change(skin), low, "translated groove")
        no_overlap(change(skin), dummy, "inlet face")
        sensitive.append(
            dict(
                x=dx,
                y=dy,
                yaw_deg=yaw,
                to_lower=dist(shifted, low),
                to_lid=dist(change(skin), low),
            )
        )
    path = shape(m.at_pads(2.00, m.PAD_Z, m.TOP_BASE))
    require(path.distance(high) < 1e-6 and path.distance(low) < 1e-6, "no pad contact")
    for depth, test in [(-0.05, low), (0.05, high)]:
        contact = path.translate((0, 0, depth)).intersect(test).Volume()
        require(abs(contact - 4 * math.pi * 2.0**2 * 0.05) < 1e-5, "missing PU face")
    bearing = dict(
        head_on_ear=head,
        ear_on_shim=ear_washer,
        shim_on_board=washer,
        support_under_board=support,
        nut_on_plastic=nut_face,
    )
    require(
        all(x > 7.0 for key, x in bearing.items() if key != "head_on_ear")
        and support < 15.5
        and ear > head,
        "assembly land area",
    )
    return dict(
        staggered_walls=dict(
            min_solid_mm=round(before, 6),
            z_gap_mm=round(m.TOP_BASE - m.LOW_TOP, 4),
            vertical_overlap_mm=round(m.LIP_TOP - m.TOP_BASE, 5),
            directions_passed_at_point_40_mm=12,
            offset_point_55_mm_clash_mm3=bad,
            scope="Only the two baffle pieces. The tube and screw pattern constrain motion independently.",
            lower_shift_x_point_40_fixed_tube_clash_mm3=low_duct_contact,
        ),
        keying=dict(
            half_turn_down_still_fits_screws=True,
            half_turn_lower_to_tube_mm3=wrong,
            half_turn_lower_to_upper_mm3=mis_upper,
            upper_rotation_deg=angle_sweep,
            one_degree_upper_to_tube_mm3=conflict,
            one_degree_upper_to_lid_mm3=roof,
            tube_envelope_radial_gaps_mm=ducts,
            nominal_sound_axis_xy_mm=list(b.mic),
        ),
        contact_mm2_per_joint={k: round(v, 5) for k, v in bearing.items()},
        cushion_plan_mm2=round(cushion, 6),
        minimum_nominal_head_bearing_mm2=round(min_head, 6),
        solid_head_envelopes=proof,
        light_well_offset_tests=sensitive,
        centered_face_test_gauge_d_mm=4.0,
        installed_foam_d_mm=round(2 * math.sqrt(cushion / math.pi), 5),
        head_socket_relief_mm2=round(m.DRIVE**2 * math.sqrt(3) / 2, 5),
        note="Contact areas use centred, sharp-edged hardware. Thread relief, pressure, foam recovery and torque are not calibrated.",
    )


def fpc(p, b):
    """Side-wall reservation only. Radius 38, arc length 25 at the inner face,
    6 mm tall, 0.2 for the radiator and an extra 0.1 for adhesive."""
    half = math.degrees(12.5 / 37.70)
    angles = (135.0 - half, 135.0 + half)
    witness = shape(m.sector(37.70, 38.0, *angles, -7.70, -1.70))
    wall = shape(m.sector(38.0, 38.10, *angles, -7.70, -1.70))
    disk = shape(m.disc(b.radius, -b.thickness, 0.0))
    peak = shape(m.triple(m.blade(m.PEAK)))
    gap = witness.distance(peak)
    fit = {}
    for variant in m.rear.VARIANTS:
        tray = readback("rear-" + variant)
        no_overlap(tray, witness, "antenna clearance")
        require(
            abs(tray.intersect(wall).Volume() - wall.Volume()) < 1.0e-5,
            "antenna bonding face",
        )
        # Overlap check on other back-side hardware from the corresponding
        # assembly, e.g. speaker case and terminals. No FPC or cable is added.
        other = m.rear.mechanism(p, b, variant)
        state = {
            **base.board_items(b),
            **{
                k: shape(v)
                for k, v in other.items()
                if k not in ("front", "rear", "nuts", "screws", "baffle")
            },
        }
        for item, obj in state.items():
            no_overlap(witness, obj, item)
        fit[variant] = dict(tested_components=len(state), bonding_face_continuous=True)
    require(witness.distance(disk) > 0.7 and gap > 5.0, "antenna interference")
    return dict(
        body_mm=[25, 6, 0.2],
        adhesive_allowance_mm=0.1,
        arc_deg=[round(v, 4) for v in angles],
        z_mm=[-7.7, -1.7],
        pcb_body_mm=dist(witness, disk),
        to_peak_hooks_mm=round(gap, 6),
        cases=fit,
        note="Provisional antenna envelope only, no coax, strain relief, ground-plane or RF check.",
    )


def sources():
    old = json.loads((m.ORIGINAL / "output/motion.json").read_text())["scene_hashes"]
    now = json.loads((OUT / "motion.json").read_text())["scene_hashes"]
    out = {}
    for name in now:
        a = {Path(k).stem: h for k, h in old[name].items()}
        z = now[name]
        retained = {k for k in a if a[k] == z[k]}
        changed = set(a) - retained
        more = set(z) - set(a)
        require(
            changed
            == {
                "baffle",
                "upper",
                "nuts",
                "rear",
                "screws",
                "cushions",
                "front",
                "button",
            },
            "unexpected changes",
        )
        require(not more and len(z) == len(a), "unexpected additions")
        require(
            {"battery", "pcb", "ntc_10k", "ntc_100k", "tube", "rt2", "leds"}
            <= retained,
            "changed component",
        )
        out[name] = dict(
            identical=sorted(retained), replaced=sorted(changed), added=sorted(more)
        )
    return out


if __name__ == "__main__":
    b, _ = base.load_board()
    result = interface(m.params(), b)
    print(result)
    result["antenna_reserve"] = fpc(m.params(), b)
    print(result["antenna_reserve"])
    result["unchanged_vs_066"] = sources()
    (OUT / "interfaces.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
