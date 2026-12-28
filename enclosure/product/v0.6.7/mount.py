# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""ME 0.6.7. Right-handed assembly coordinates in mm. Origin on the LED-side solder mask.

V0.6.2 PCBA, battery, tube and USB datums. SLA-specific surrounding parts.
The v0.6.6 PCB STEP is reused byte for byte. All other prints are generated.
"""

from __future__ import annotations
import math
from pathlib import Path
import sys
import cadquery as cq

HERE = Path(__file__).resolve().parent
PRIOR = HERE.with_name("v0.6.3")
ORIGINAL = HERE.with_name("v0.6.6")
SWEEP = HERE.with_name("v0.6.4") / "sweep.cpp"
sys.path.insert(0, str(PRIOR))
import assembly as base
from assembly import parts, rear, build
from build import require, shape
from parts import _round as disc, _box as box, _turn as turn, _group as group
from rear import polar, sector

COLORS = base.COLORS | {
    "spacers": "BCD6D7",
    "cushions": "71898B",
    "retainers": "8DA3AC",
    "baffle": "F5F6F1",
    "upper": "FFFBEB",
}
ANGLES = (100.0, 242.0, 343.0)
PICKS = tuple(a - 9 for a in ANGLES)
GUIDES = (39.0, 189.0, 297.0)
TIES = (19.93, 109.93, 199.93, 289.93)
# Radial section of the lid flexure and inside of its blind socket.
# Preserve R38 internally. The 2 mm increase is outside the PCBA and the FPC.
RADIUS, WALL_R = 42.0, 38.0
ROOT, NECK = 5.14, -5.60
BEAM, HALF = 1.50, 1.70
STEM = TOE = 38.00
FILLET_IN, FILLET_OUT = 0.70, 0.40
NOSE, PEAK_Z = 40.09, -6.60
HEEL, SHOULDER, FLAT_END = 39.69, -6.43, -5.70
WINDOW, MOUTH = 40.50, 2.40
TIP, WELL_END = -7.18, -7.62
PEAK, SET, RELEASE = 0.40, 0.23, 1.30
PICK_DEPTH, PICK_HEIGHT = 1.35, 1.40
# Continuous white walls. Seat heights follow the 2 mm compressible discs.
INNER, OUTER, WALL = 19.50, 28.50, 1.00
WIDTH, SLOT, SOCKET = 2.20, 6.54, 2.35
SOUND_ID, SOUND_OD = 3.80, 5.80
SEAL_R, BRIDGE_R, RELIEF_Z = 3.50, 4.10, 5.54
PLANE, EAR, LOW_TOP, INNER_TOP = 0.50, 1.50, 3.44, 6.22
TOP_BASE, TOP_LEDGE, TIE = 4.04, 5.04, 1.50
LIP_TOP = 5.35
LIP_IN, LIP_OUT = 26.50, 27.50
HOOD_LIMIT = 31.10
NUT_AF, HEX_AF, NUT_Z = 4.0, 4.40, -7.70
COUNTER_D, COUNTER_H = 5.50, 2.20
CRADLE_OD, CRADLE_ID = 5.00, 3.00
CAP_AIR = 0.10
SCREW, PITCH = 12.0, 0.40
HEAD_D, HEAD_H, DRIVE = 3.65, 1.65, 1.30
HEAD_LIMITS = ((3.50, 1.50), (3.80, 1.80))
LIM = (0.7, 28.2)
DET = 3.00
PAD_FREE, PAD_D, PAD_Z = 2.0, 3.0, 2.39
SEAT_R, PAD_R = 2.10, 28.50
CENTERS = tuple(polar(PAD_R, a) for a in TIES)
WASHER = (5.0, 2.5)
EAR_R, EAR_HOLE_R = 3.0, 1.40
BORE = 1.35
FLOOR = -12.00
FILM_SEAT = 0.0  # Ø8 tape on the outside, no unsupported annular roof.
CRADLE = 2.00


class HousingBlank(parts.Params):
    """Use the old blank cutters so the exterior can grow outwards only.

    The inherited head/seat fields drive discarded, subsequently filled
    features in parts._rear and parts._front. Actual hardware is defined below.
    """

    radius = RADIUS
    wall = RADIUS - WALL_R
    rear_h = -FLOOR
    floor = rear_h - 8.60

    @property
    def screw_tip(self):
        # Dummy tower drilling, measured from the original tooling datum.
        return self.screw_l + self.head_recess - parts.Params.rear_h


def params():
    p = HousingBlank(cap_delta=-CAP_AIR)
    require(
        (p.rear_h, p.radius, p.chamber, p.skin, p.nut_af, p.nut_h)
        == (12.0, 42.0, 5.84, 1.5, 4.0, 1.6)
        and p.floor - p.rear_h == -8.60
        and p.screw_l == SCREW,
        "Revisit enclosure stack",
    )
    require(
        (p.battery_l, p.battery_w, p.battery_h, p.battery_xy)
        == (53.0, 34.0, 6.0, (-1.25, 0.4)),
        "Battery geometry changed",
    )
    return p


def radial(outline, half):
    return cq.Workplane("XZ").polyline(outline).close().extrude(half, both=True)


def triple(wp, angles=ANGLES):
    return group(turn(wp, a) for a in angles)


def at_holes(wp, b):
    return group(parts._locate(wp, xy) for xy in b.holes)


def lift(s):
    """Required inward head travel with the cover s above its hard stop."""
    if s < -1.0e-8:
        raise ValueError("The rim is a hard stop")
    return max(0.0, min(SET + s, PEAK, RELEASE - s))


def blade_dx(z, move):
    u = min(1.0, max(0.0, (ROOT - z) / (ROOT - NECK)))
    return move * u * u * (3.0 - u) / 2


def blade(d=0.0):
    # Inverted for printing. Inner fillet carries the root, outer fillet is
    # smaller to leave the flexure separated from the translucent skin.
    require(-0.001 <= d <= 0.90, "outside qualified geometric range")
    fi, fo = FILLET_IN, FILLET_OUT
    z = ROOT + fi
    root_out = STEM + BEAM
    a = math.sqrt(0.5)
    left = (
        cq.Workplane("XZ")
        .moveTo(STEM - fi, z)
        .threePointArc((STEM - fi + fi * a, ROOT + fi * a), (STEM, ROOT))
    )

    # Constant section all the way past the PCB. Round the root towards
    # the free space. Preserve the open slot even behind the outer fillet.
    def axis(q):
        return STEM - blade_dx(q, d)

    levels = sorted(
        {ROOT, NECK}
        | (
            {round(ROOT - (ROOT - NECK) * i / 22, 7) for i in range(1, 22)}
            if d
            else set()
        ),
        reverse=True,
    )
    path = [(axis(q), q) for q in levels[1:]]
    path += [
        (TOE - d, TIP),
        (NOSE - (PEAK_Z - TIP) - d, TIP),
        (NOSE - d, PEAK_Z),
        (TOE + BEAM - d, PEAK_Z + NOSE - TOE - BEAM),
    ]
    path += [(axis(q) + BEAM, q) for q in levels[::-1]]
    for pt in path:
        left = left.lineTo(*pt)
    left = left.threePointArc(
        (root_out + fo - fo * a, ROOT + fo * a), (root_out + fo, ROOT + fo)
    )
    return left.lineTo(root_out + fo, z).close().extrude(HALF, both=True)


def female(inside=36.0):
    # Closed back. Only the inner wall is relieved. The 45-degree transitions
    # print progressively on a base standing on its outside.
    profile = radial(
        [
            (inside, 0.40),
            (WINDOW, 0.40),
            (WINDOW, FLAT_END + WINDOW - HEEL),
            (HEEL, FLAT_END),
            (HEEL, SHOULDER),
            (WINDOW, SHOULDER - WINDOW + HEEL),
            (WINDOW, WELL_END),
            (38.0, -8.35),
            (inside, -8.35),
        ],
        MOUTH,
    )

    # Flare the side edges at the entry only. A full pilot is already
    # engaged when the arm first loads its cam (1.90 > 1.30 mm).
    entry = (
        cq.Workplane("YZ", origin=(inside, 0, 0))
        .polyline(
            [
                (-MOUTH, -0.60),
                (MOUTH, -0.60),
                (MOUTH + 0.80, 0.20),
                (-MOUTH - 0.80, 0.20),
            ]
        )
        .close()
        .extrude(WINDOW - inside)
    )
    return profile.union(entry)


def male_guides():
    # Short interrupted pilot lips, away from USB, antenna and board stops.
    one = sector(37.80, 38.95, -8, 8, -1.90, 0.25)
    one = one.edges("<Z").chamfer(0.15)
    return triple(one, GUIDES)


def female_guides():
    return triple(sector(37.45, 39.35, -9, 9, -2.35, 0.50), GUIDES)


def front_blank(p, b):
    _, plug = parts._usb_cutouts(p, b)
    # The old R38 cavity behind the Y=-38.70 cable relief left a 0.70
    # strip. Flatten only the inside behind J1, ending 0.60 from the PCB.
    # The existing short USB tongue, receptacle and plug cuts stay in place.
    web = box(14.0, 0.8, 0, 1.45, (0, -38.0)).edges("|X and >Y and >Z").chamfer(0.5)
    lid = parts._front(p, b, plug).union(web)
    # Restore uninterrupted diffuser across all four former nut towers.
    lid = lid.cut(at_holes(disc(3.42, -0.05, p.chamber), b))
    # Register the flexible duct on the fixed board carrier. Keep a broad, flat
    # sealing face around the original Ø1.5 inlet, no double registration.
    lid = lid.cut(disc(2.56, 4.55, p.chamber, b.mic))
    # Finger release at seam, shallow with a solid radial backstop.
    pick = (
        box(2 * PICK_DEPTH, 5.60, -0.1, PICK_HEIGHT, (RADIUS, 0))
        .edges("|X and >Z")
        .fillet(0.24)
    )
    slot = box(WINDOW - 36.4, 2 * MOUTH, -0.1, p.chamber, (0.5 * (WINDOW + 36.4), 0))
    groove = outer(b, WIDTH / 2, p.chamber - 0.05, SLOT, False)
    groove = groove.cut(disc(SEAL_R, 5.0, 7.0, b.mic))
    grooves = group([ring(INNER, WIDTH / 2, p.chamber - 0.05, SLOT), groove])
    return (
        lid.cut(triple(pick, PICKS)).cut(triple(slot)).cut(grooves).union(male_guides())
    )


def front(skin, d):
    return skin.union(triple(blade(d)))


def hexagon(af, low, top):
    return (
        cq.Workplane("XY", origin=(0, 0, low))
        .polygon(6, af * 2 / math.sqrt(3))
        .extrude(top - low)
    )


def nut_cut(af):
    # Straight gauging flats and an independent round well for a thick
    # assembly fixture. The cone flares into the counterbore, not the tape.
    split = FLOOR + COUNTER_H
    nut = hexagon(af, split, NUT_Z)
    look = (
        cq.Workplane("XY", origin=(0, 0, split - 0.01))
        .polygon(6, (af + 0.22) * 2 / math.sqrt(3))
        .workplane(offset=0.11)
        .polygon(6, af * 2 / math.sqrt(3))
        .loft(ruled=True)
    )
    inner = disc(BORE, FLOOR - 0.1, 0)
    counter = disc(COUNTER_D / 2, FLOOR - 0.1, split)
    return nut.union(look).union(inner).union(counter)


def printable_edge(p, variant):
    """Tangent 45 degree lead-in below the outer R2.60. Keep all foot recesses clear."""
    # Centre of the old fillet is R37.4, 2.6 above the printing surface.
    # Retain the wall and the upper 45 degrees of the original arc.
    r = 2.60
    rise = r * (1.0 - 1.0 / math.sqrt(2))
    land = p.radius - r + r * (math.sqrt(2) - 1)
    inner = p.radius - r - 0.30
    require(
        inner > max(math.hypot(*xy) for xy in rear.FEET) + rear.SEAT_D / 2 + rear.ENTRY,
        "edge reaches a foot",
    )
    edge = (
        cq.Workplane("XZ")
        .moveTo(inner, FLOOR)
        .lineTo(land, FLOOR)
        .lineTo(land + rise, FLOOR + rise)
        .lineTo(inner, FLOOR + rise)
        .close()
        .revolve(360, (0, 0), (0, 1))
    )
    if variant == "speaker":
        # The acoustic vents are already cut in the blank. A solid ring
        # here would block all five at the very last millimetre.
        x, y = rear.speaker.DRIVER
        edge = edge.cut(
            group(
                box(10, 1.7, FLOOR - 1, FLOOR + 0.60, (x + 5, y + dy))
                for dy in rear.speaker.SLOTS
            )
        )
    return edge


def tray(raw, p, b, af=HEX_AF, variant="vent"):
    # Close the old circular head recess and re-cut from the outside. The old
    # Ø5/5.6/7 shoulders, cell stops and vents stay fixed. Feet follow the base.
    port, plug = parts._usb_cutouts(p, b)
    web = box(14.0, 0.8, -8.60, 0.0, (0, -38.0)).cut(port).cut(plug)
    raw = raw.union(web)
    filler = disc(2.45, FLOOR, FLOOR + 1.35)
    raw = raw.union(at_holes(filler, b)).union(printable_edge(p, variant))
    if variant == "vent":
        raw = raw.cut(group(rear.port(v, end=RADIUS + 1.0) for v in rear.VENTS))
    tool = nut_cut(af)
    # The speaker variant has a short rib just behind the -17 degree socket.
    # Restrict that cutter to the shell. The old tool clipped the rib end.
    socket = female(37.25) if variant == "speaker" else female()
    return raw.cut(at_holes(tool, b)).cut(triple(socket)).cut(female_guides())


def ring(r, h, z0, z1):
    return disc(r + h, z0, z1).cut(disc(r - h, z0 - 0.1, z1 + 0.1))


def outer(b, h, z0, z1, low):
    details = [(b.mic, SOCKET)]
    if low:
        details += [(LIM, 3.70)] + [(xy, DET) for xy in b.holes]

    def contour(of, bot, top):
        return disc(OUTER + of, bot, top).union(
            group(disc(r + of, bot, top, xy) for xy, r in details)
        )

    return contour(h, z0, z1).cut(contour(-h, z0 - 0.1, z1 + 0.1))


def at_pads(r, z0, z1):
    return group(disc(r, z0, z1, pt) for pt in CENTERS)


def lower(b, land_z=PAD_Z):
    # Flat first layer. Independent dielectric shims lift the wall off the
    # solder mask. R29-ish detours stop below the heads' bridging covers.
    waist = outer(b, WALL / 2, PLANE, LOW_TOP, True)
    duct = disc(SOUND_OD / 2, PLANE, LOW_TOP, b.mic).cut(
        disc(SOUND_ID / 2, 0, LOW_TOP + 0.1, b.mic)
    )
    waist = waist.union(duct)
    ears = disc(EAR_R, PLANE, EAR).cut(disc(EAR_HOLE_R, 0.0, EAR + 0.1))
    waist = waist.union(at_holes(ears, b))
    links = group(turn(box(9.0, 1.10, TIE, TIE + 1.00, (24, 0)), a) for a in TIES)
    lower = waist.union(links).union(ring(INNER, WALL / 2, PLANE, INNER_TOP))
    # Interior return lips: 45-degree outward support under each step.
    # The ends stay clear of the four hoods, sensor reservation and mic duct.
    profile = [
        (28.35, LOW_TOP - 1.85),
        (28.35, LOW_TOP),
        (LIP_OUT, LOW_TOP),
        (LIP_OUT, LIP_TOP),
        (LIP_IN, LIP_TOP),
        (LIP_IN, LOW_TOP - 0.20),
    ]

    def lip(a, c):
        v = cq.Workplane("XZ").polyline(profile).close().revolve(c - a, (0, 0), (0, 1))
        return turn(v, a)

    lips = [
        (318, 374.83),
        (25.03, 42),
        (58, 79),
        (101, 104.83),
        (115.03, 122),
        (138, 194.83),
        (205.03, 222),
        (259, 284.83),
        (295.03, 302),
    ]
    body = lower.union(group(lip(a, c) for a, c in lips))
    # Coaxial seat and pocket edges. A wider cut would mill the tie down
    # to 0.69 in the low trim. Keep the entire 1.00 tie and 0.60 pad margin.
    require(PAD_Z - 0.20001 <= land_z <= PAD_Z + 0.20001, "use a qualified flat height")
    land = at_pads(SEAT_R, PLANE, land_z)
    recess = at_pads(SEAT_R, land_z, LOW_TOP + 0.05)
    return body.union(land).cut(recess)


def upper(b):
    # Flat continuous base with all five hoods in the first layer. The small
    # inner returns of the lower part provide coarse centring and block line of sight.
    rim = outer(b, WALL / 2, TOP_BASE, SLOT, False)
    rim = rim.cut(disc(BRIDGE_R, RELIEF_Z, 7.0, b.mic))
    hoods = at_holes(disc(3.44, TOP_BASE, TOP_LEDGE), b)
    sensor = disc(4.25, TOP_BASE, TOP_LEDGE, LIM)
    # The screw shields only block light. The four pad seats are separate.
    crop = disc(26.60, TOP_BASE - 0.05, TOP_LEDGE + 0.10)
    covered = rim.union(hoods.cut(crop)).union(
        sensor.cut(disc(28.0, TOP_BASE - 0.1, TOP_LEDGE + 0.1))
    )
    # Limit the outer shadow on the ring but keep the full microphone bypass.
    cutback = covered.intersect(disc(HOOD_LIMIT, TOP_BASE - 0.10, SLOT + 0.10))
    return cutback.union(rim).union(at_pads(SEAT_R, TOP_BASE, TOP_LEDGE))


def screw(diameter=HEAD_D, height=HEAD_H, af=DRIVE, length=SCREW):
    """Brass button head. Nominal shaft, no thread or run-out simulation.

    Sized by the supplier drawing. Dome shape and socket depth are visual
    proxies. Proof of clearance uses a full cylinder enclosing the crown.
    """
    radius = diameter / 2
    stem = disc(1.0, EAR - length, EAR).edges("<Z").chamfer(0.10)
    crown = (
        cq.Workplane("XZ")
        .moveTo(0, EAR)
        .lineTo(radius, EAR)
        .lineTo(radius, EAR + 0.22)
        .bezier([(radius, EAR + height), (0.90, EAR + height)], includeCurrent=True)
        .lineTo(0, EAR + height)
        .close()
        .revolve()
    )
    socket = hexagon(af, EAR + height - 0.75, EAR + height + 0.10)
    return stem.union(crown.cut(socket))


def spacer():
    return disc(WASHER[0] / 2, 0, PLANE).cut(disc(WASHER[1] / 2, -0.1, PLANE + 0.1))


def hardware(p, b):
    metal = hexagon(NUT_AF, NUT_Z - p.nut_h, NUT_Z).cut(disc(1.01, FLOOR, 0))
    pack = {
        "screws": screw(),
        "nuts": metal,
        "spacers": spacer(),
        "retainers": disc(4.0, FLOOR + FILM_SEAT - 0.15, FLOOR + FILM_SEAT),
    }
    return {k: at_holes(v, b) for k, v in pack.items()} | {
        "cushions": at_pads(PAD_D / 2, PAD_Z, TOP_BASE)
    }


def fastener_meshes(folder, b):
    for name, (d, h) in zip(("small", "large"), HEAD_LIMITS):
        target = folder / name
        target.mkdir(parents=True, exist_ok=False)
        build.save_mesh(shape(at_holes(screw(d, h, DRIVE), b)), target / "screws.stl")


def lock_meta():
    return dict(
        angles_deg=ANGLES,
        heads_xyz_mm=[(*polar(NOSE - SET, a), PEAK_Z) for a in ANGLES],
        clip_set_mm=SET,
        clip_peak_mm=PEAK,
        clip_clear_lift_mm=RELEASE,
        arm_stem_r_mm=STEM,
        toe_r_mm=TOE,
        window_r_mm=WINDOW,
        tip_z_mm=TIP,
        arm_fillet_outer_mm=FILLET_OUT,
        arm_half_width_mm=HALF,
        button_air_mm=CAP_AIR,
        pick_height_mm=PICK_HEIGHT,
        pick_depth_mm=PICK_DEPTH,
        seat_end_z_mm=FLAT_END,
        shoulder_z_mm=SHOULDER,
        heel_r_mm=HEEL,
        arm_side_clearance_mm=round(MOUTH - HALF, 4),
        arm_root_clearance_mm=round(WINDOW - STEM - BEAM - FILLET_OUT, 4),
        ear_hole_d_mm=2 * EAR_HOLE_R,
        collar_od_id_mm=[CRADLE_OD, CRADLE_ID],
        counterbore_d_depth_mm=[COUNTER_D, COUNTER_H],
        arm_thickness_mm=BEAM,
        arm_root_z_mm=ROOT,
        arm_neck_z_mm=NECK,
        clip_width_mm=2 * HALF,
        clip_root_r_mm=FILLET_IN,
        pry_angles_deg=PICKS,
        guide_angles_deg=GUIDES,
        groove_depth_mm=round(SLOT - 5.84, 4),
        groove_width_mm=WIDTH,
        wall_mm=WALL,
        seat_z_mm=SLOT,
        base_z_mm=PLANE,
        tie_z_mm=TIE,
        tie_angles_deg=TIES,
        nominal_radii_mm=[INNER, OUTER],
        sound_bypass_mm=SOCKET,
        tube_guide_id_mm=SOUND_ID,
        tube_guide_od_mm=SOUND_OD,
        mic_flat_radius_mm=SEAL_R,
        mic_wall_top_mm=RELIEF_Z,
        lower_bypass_mm=DET,
        ear_top_mm=EAR,
        lower_top_mm=LOW_TOP,
        inner_top_mm=INNER_TOP,
        upper_base_mm=TOP_BASE,
        upper_ledge_top_mm=TOP_LEDGE,
        foam_thickness_mm=PAD_FREE,
        foam_compressed_mm=round(TOP_BASE - PAD_Z, 4),
        foam_centers_mm=CENTERS,
        foam_land_z_mm=PAD_Z,
        foam_land_d_mm=SEAT_R * 2,
        foam_d_mm=PAD_D,
        screw_head_d_mm=HEAD_D,
        screw_head_h_mm=HEAD_H,
        screw_d_h_limits_mm=HEAD_LIMITS,
        screw_tip_z_mm=round(EAR - SCREW, 4),
        screw_af_mm=DRIVE,
        screw_pitch_mm=PITCH,
        washer_od_id_t_mm=[*WASHER, PLANE],
        shell_floor_z_mm=FLOOR,
        film_face_z_mm=round(FLOOR + FILM_SEAT, 4),
        cradle_projection_mm=CRADLE,
        lip_top_mm=LIP_TOP,
        light_hood_limit_r_mm=HOOD_LIMIT,
        screw_length_mm=SCREW,
        nut_z_mm=NUT_Z,
        hex_af_mm=HEX_AF,
        screw_bore_d_mm=2 * BORE,
        lip_radius_mm=[LIP_IN, LIP_OUT],
    )


def cover_set(p, b):
    skin = front_blank(p, b)
    return {
        "front": front(skin, SET),
        "baffle": lower(b),
        "upper": upper(b),
        **hardware(p, b),
    }, skin


def assembly(p, b, refs, variant, package):
    stock = rear.mechanism(p, b, variant)
    stock["rear"] = tray(stock["rear"], p, b, variant=variant)
    stock.update(package)
    return {k: shape(v) for k, v in stock.items()} | refs, stock


def scene(folder, items, p, b, variant="vent"):
    from dataclasses import asdict

    meta = asdict(p)
    for k in ("baffle_gap", "head_recess", "nut_clearance"):
        del meta[k]
    meta.update(
        screw_l=SCREW,
        rib=WALL,
        nut_af=NUT_AF,
        head_h=HEAD_H,
        head_d=HEAD_D,
        floor=round(p.floor, 5),
    )
    build.render_inputs(folder, items, p, b)
    build.write_json(
        folder / "scene.json",
        dict(
            mechanical_version="0.6.7",
            pcb_version="0.6.2",
            params=meta,
            leds=b.leds,
            mic=b.mic,
            holes=b.holes,
            thickness=b.thickness,
            front_h=p.front_h,
            rear_h=p.rear_h,
            chamber=p.chamber,
            radius=p.radius,
            lock=lock_meta(),
            variant=variant,
            vents=[asdict(v) for v in rear.VENTS] if variant == "vent" else [],
            feet=rear.FEET,
            colors={name: COLORS[name] for name in items},
        ),
    )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(
        description="Rebuild an assembly frame for optical tests or rendering"
    )
    ap.add_argument("folder", type=Path)
    ap.add_argument("--variant", default="vent", choices=rear.VARIANTS)
    ap.add_argument(
        "--fasteners", action="store_true", help="export two optical corner cases only"
    )
    args = ap.parse_args()
    if args.folder.exists():
        ap.error("A new scene directory is required")
    p = params()
    b, _ = base.load_board()
    if args.fasteners:
        fastener_meshes(args.folder, b)
        raise SystemExit(0)
    package, skin = cover_set(p, b)
    items, mech = assembly(p, b, base.board_items(b), args.variant, package)
    for k in package.keys() | {"rear"}:
        obj = items[k]
        print(
            k,
            build.size(obj),
            len(obj.Solids()),
            round(obj.Volume(), 3),
            obj.isValid(),
            flush=True,
        )
    scene(args.folder, items, p, b, args.variant)
