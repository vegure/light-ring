"""v0.6.3 rear housing family. All lengths in mm in the original product frame."""
from dataclasses import dataclass
import math
from pathlib import Path
import sys

import cadquery as cq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import parts
import speaker

# Outer faces of purchased feet are flat. Height includes adhesive, unloaded.
FEET = ((28., 16.), (-28., 16.), (-28., -16.), (28., -16.))
FOOT_D, FOOT_H = 8., 3.
SEAT_D, SEAT_DEPTH, ENTRY = 8.6, .5, .15
INNER, OUTER, HALF_ANGLE = 35.5, 36.7, 7.5
SLOT_L, SLOT_H = 6., 1.2
VARIANTS = ("vent", "closed", "speaker")


@dataclass(frozen=True)
class Vent:
    angle: float  # CCW from +X, seen from the light face with USB down
    z: float
    guard_top: float


VENTS = (Vent(60., -3.8, -2.6), Vent(195., -6.9, -5.6))


def polar(radius, angle):
    a = math.radians(angle)
    return radius * math.cos(a), radius * math.sin(a)


def sector(ri, ro, start, stop, lo, hi):
    """True concentric arcs instead of faceted or tapered arc approximations."""
    mid = (start + stop) / 2
    return (cq.Workplane("XY", origin=(0, 0, lo))
            .moveTo(*polar(ri, start)).lineTo(*polar(ro, start))
            .threePointArc(polar(ro, mid), polar(ro, stop))
            .lineTo(*polar(ri, stop)).threePointArc(polar(ri, mid), polar(ri, start))
            .close().extrude(hi - lo))


def guard(p, v):
    """A floor-rooted curved shield. Both ends and the top are open."""
    wall = sector(INNER, OUTER, v.angle - HALF_ANGLE, v.angle + HALF_ANGLE,
                  p.floor - p.rear_h, v.guard_top)
    return wall.edges("|Z").fillet(.45).edges(">Z").fillet(.18)


def port(v, length=SLOT_L, height=SLOT_H, start=37.3, end=41.):
    # YZ has tangential +Y, axial +Z and a radial normal at local angle 0.
    cutter = (cq.Workplane("YZ", origin=(start, 0, v.z))
              .slot2D(length, height).extrude(end - start))
    return parts._turn(cutter, v.angle)


def foot_cut(p, xy):
    # Only the outside rim is bevelled. Keep a flat, full-diameter adhesive land.
    z = -p.rear_h
    hole = parts._round(SEAT_D / 2, z - 1, z + SEAT_DEPTH, xy)
    bevel = cq.Solid.makeCone(SEAT_D / 2 + ENTRY, SEAT_D / 2, ENTRY,
                              (*xy, z), (0, 0, 1))
    return hole.union(bevel)


def foot(p, xy):
    seat = -p.rear_h + SEAT_DEPTH
    return parts._round(FOOT_D / 2, seat - FOOT_H, seat, xy).edges("<Z").fillet(.30)


def modify(tray, p, variant):
    if variant not in VARIANTS:
        raise ValueError(f"Unknown rear cover {variant}")
    tray = tray.cut(parts._group(foot_cut(p, xy) for xy in FEET))
    if variant == "vent":
        tray = tray.cut(parts._group(port(v) for v in VENTS))
        tray = tray.union(parts._group(guard(p, v) for v in VENTS))
    return tray


def mechanism(p, b, variant):
    base = speaker.assembly(p, b) if variant == "speaker" else parts.make_parts(p, b)
    base["rear"] = modify(base["rear"], p, variant)
    base.update({f"foot_{i}": foot(p, xy) for i, xy in enumerate(FEET, 1)})
    return base


def coupon(tray, p):
    """A real print section containing the lower slot, shield and one full seat."""
    clip = sector(26., 42., 185., 222., -p.rear_h - 1, 1)
    return tray.intersect(clip)

