# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""ME 0.6.6. Right-handed assembly coordinates in mm. Origin on the LED-side solder mask.

The battery, PCBA, spacings, sound tube and button come directly from the
0.6.2 reference used by the 0.6.3 enclosure. Only the mounting system changes.
"""

from __future__ import annotations
import math
from pathlib import Path
import sys
import cadquery as cq

HERE = Path(__file__).resolve().parent
PRIOR = HERE.with_name("v0.6.3")
ORIGINAL = HERE.with_name("v0.6.5")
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
ROOT, NECK = 5.34, -3.80
BEAM, HALF = 0.90, 2.20
STEM, TOE = 37.72, 37.47
NOSE, PEAK_Z = 38.96, -4.80
HEEL, SHOULDER = 38.53, -4.63
WINDOW, MOUTH = 39.10, 2.65
TIP = -5.62
PEAK, SET = 0.43, 0.26
# Light well and shims.
INNER, OUTER, WALL = 19.50, 28.50, 0.80
WIDTH, SLOT, SOCKET = 1.50, 6.54, 2.35
SOUND_ID, SOUND_OD = 3.50, 5.20
SEAL_R, BRIDGE_R, RELIEF_Z = 3.50, 3.95, 5.54
PLANE, EAR, LOW_TOP, INNER_TOP = 0.50, 1.30, 3.30, 6.20
TOP_BASE, TOP_LEDGE, TIE = 3.84, 4.64, 1.50
LIP_TOP = 5.15
HOOD_LIMIT = 31.10
NUT_AF, HEX_AF, NUT_Z = 4.0, 4.30, -7.90
SCREW, PITCH = 12.0, 0.40
HEAD_D, HEAD_H, DRIVE = 3.65, 1.65, 1.30
HEAD_LIMITS = ((3.50, 1.50), (3.80, 1.80))
LIM = (0.7, 28.2)
DET = 2.90
PAD_FREE, PAD_D, PAD_Z = 1.0, 3.0, 3.00
SEAT_R, PAD_R = 2.10, 28.50
CENTERS = tuple(polar(PAD_R, a) for a in TIES)
WASHER = (5.0, 2.5)
EAR_R, EAR_HOLE_R = 3.0, 1.32
BORE = 1.35
FLOOR = -12.00
FILM_SEAT = 0.0  # Ø8 tape on the outside, no unsupported annular roof.
CRADLE = 2.10


class HousingBlank(parts.Params):
    """Use the old blank cutters so the exterior can grow outwards only.

    The inherited head/seat fields drive discarded, subsequently filled
    features in parts._rear and parts._front. Actual hardware is defined below.
    """

    rear_h = -FLOOR
    floor = rear_h - 8.60

    @property
    def screw_tip(self):
        # Dummy tower drilling, measured from the original tooling datum.
        return self.screw_l + self.head_recess - parts.Params.rear_h


def params():
    p = HousingBlank()
    require(
        (p.rear_h, p.radius, p.chamber, p.skin, p.nut_af, p.nut_h)
        == (12.0, 40.0, 5.84, 1.5, 4.0, 1.6)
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
    return max(0.0, min(SET + s, PEAK, 1.28 - s))


def blade_dx(z, move):
    u = min(1.0, max(0.0, (ROOT - z) / (ROOT - NECK)))
    return move * u * u * (3.0 - u) / 2


def blade(d=0.0):
    # Inverted for printing. Inner fillet carries the root, outer fillet is
    # smaller to leave the flexure separated from the translucent skin.
    require(-0.001 <= d <= 0.90, "outside qualified geometric range")
    fi, fo = 0.50, 0.30
    z = ROOT + fi
    root_out = STEM + BEAM
    a = math.sqrt(0.5)
    left = (
        cq.Workplane("XZ")
        .moveTo(STEM - fi, z)
        .threePointArc((STEM - fi + fi * a, ROOT + fi * a), (STEM, ROOT))
    )

    # Slight offset near the hook below board level. Both ramps are <=45 deg.
    def axis(q):
        return (
            STEM - (STEM - TOE) * max(0.0, min(1.0, (-q - 3.0) / 0.60)) - blade_dx(q, d)
        )

    levels = sorted(
        {ROOT, -3.0, -3.6, NECK}
        | (
            {round(ROOT - (ROOT - NECK) * i / 18, 7) for i in range(1, 18)}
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


def female():
    # Closed back. Only the inner wall is relieved. The 45-degree transitions
    # print progressively on a base standing on its outside.
    return radial(
        [
            (36.0, 0.40),
            (WINDOW, 0.40),
            (WINDOW, -3.95 + WINDOW - HEEL),
            (HEEL, -3.95),
            (HEEL, SHOULDER),
            (WINDOW, SHOULDER - WINDOW + HEEL),
            (WINDOW, -6.32),
            (38.0, -7.44),
            (36.0, -7.44),
        ],
        MOUTH,
    )


def male_guides():
    # Short interrupted pilot lips, away from USB, antenna and board stops.
    one = sector(37.80, 38.65, -8, 8, -0.80, 0.25)
    one = one.edges("<Z").chamfer(0.16)
    return triple(one, GUIDES)


def female_guides():
    return triple(sector(37.55, 38.98, -9, 9, -1.15, 0.50), GUIDES)


def front_blank(p, b):
    _, plug = parts._usb_cutouts(p, b)
    lid = parts._front(p, b, plug)
    # Restore uninterrupted diffuser across all four former nut towers.
    lid = lid.cut(at_holes(disc(3.42, -0.05, p.chamber), b))
    # Register the flexible duct on the fixed board carrier. Keep a broad, flat
    # sealing face around the original Ø1.5 inlet, no double registration.
    lid = lid.cut(disc(2.56, 4.55, p.chamber, b.mic))
    # Finger release at seam, shallow with a solid radial backstop.
    pick = box(1.80, 5.20, -0.1, 0.80, (39.78, 0)).edges("|X and >Z").fillet(0.24)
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
    nut = hexagon(af, FLOOR - 0.1, NUT_Z)
    # Small lead-in below the hex, then through clearance to the PCB.
    look = (
        cq.Workplane("XY", origin=(0, 0, FLOOR + FILM_SEAT - 0.01))
        .polygon(6, (af + 0.42) * 2 / math.sqrt(3))
        .workplane(offset=0.21)
        .polygon(6, af * 2 / math.sqrt(3))
        .loft(ruled=True)
    )
    bore = disc(BORE, FLOOR - 0.1, 0)
    return nut.union(look).union(bore)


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
    filler = disc(2.45, FLOOR, FLOOR + 1.35)
    raw = raw.union(at_holes(filler, b)).union(printable_edge(p, variant))
    tool = nut_cut(af)
    return raw.cut(at_holes(tool, b)).cut(triple(female())).cut(female_guides())


def ring(r, h, z0, z1):
    return disc(r + h, z0, z1).cut(disc(r - h, z0 - 0.1, z1 + 0.1))


def outer(b, h, z0, z1, low):
    details = [(b.mic, SOCKET)]
    if low:
        details += [(LIM, 3.8)] + [(xy, DET) for xy in b.holes]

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
    links = group(turn(box(9.0, 0.8, TIE, TIE + 0.8, (24, 0)), a) for a in TIES)
    lower = waist.union(links).union(ring(INNER, WALL / 2, PLANE, INNER_TOP))
    # Interior return lips: 45-degree outward support under each step.
    # The ends stay clear of the four hoods, sensor reservation and mic duct.
    profile = [
        (28.3, LOW_TOP - 1.60),
        (28.3, LOW_TOP),
        (27.70, LOW_TOP),
        (27.70, LIP_TOP - 0.15),
        (27.55, LIP_TOP),
        (26.90, LIP_TOP),
        (26.90, LOW_TOP - 0.20),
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
    # Pads sit on full flat lands in gaps between the return lips. Clear a local
    # shallow step as well, so an offset pad cannot ride up on the wall.
    require(PAD_Z - 0.20001 <= land_z <= PAD_Z + 0.20001, "use a qualified flat height")
    land = at_pads(SEAT_R, PLANE, land_z)
    recess = at_pads(2.40, land_z, LOW_TOP + 0.05)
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
        clip_clear_lift_mm=1.28,
        arm_thickness_mm=BEAM,
        arm_root_z_mm=ROOT,
        arm_neck_z_mm=NECK,
        clip_width_mm=2 * HALF,
        clip_root_r_mm=0.5,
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
        lip_radius_mm=[26.9, 27.7],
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
        nut_af=NUT_AF,
        head_h=HEAD_H,
        head_d=HEAD_D,
        floor=round(p.floor, 5),
    )
    build.render_inputs(folder, items, p, b)
    build.write_json(
        folder / "scene.json",
        dict(
            mechanical_version="0.6.6",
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
