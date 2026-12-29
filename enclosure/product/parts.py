"""Light Ring v0.6 assembly, mm. PCB front is z=0 and USB points along -Y.

Printed parts are generated in assembly space. The cell, tube and hardware
represent purchased parts and clearance envelopes, not manufacturing models.
"""
from dataclasses import dataclass, fields
from math import atan2, degrees, isfinite, sqrt

import cadquery as cq

POST_RADIUS = 2.5  # PCB seat, with 1.3 mm of wall around the 2.4 mm screw bore


@dataclass(frozen=True)
class Params:
    gap: float = 5.0
    skin: float = 1.5
    clearance: float = 0.30  # single-sided sliding fit
    cap_delta: float = 0.0  # positive extends the stem and preloads the switch
    battery_l: float = 53.0  # maximum envelope including the protection circuit at +X
    battery_w: float = 34.0
    battery_h: float = 6.0
    battery_gap: float = 0.5
    head_d: float = 4.0
    head_h: float = 1.1
    head_recess: float = 1.2
    screw_l: float = 12.0
    nut_af: float = 4.0
    nut_h: float = 1.6
    nut_clearance: float = 0.15
    usb_w: float = 10.0
    usb_h: float = 4.1
    plug_w: float = 14.0
    plug_h: float = 7.6
    plug_seat: float = 38.7
    tube_d: float = 3.0
    vent_d: float = 1.5
    rib: float = 0.8
    baffle_gap: float = 0.15

    # The PCB, switch and 80 mm exterior set these datums (section 7).
    radius = 40.0
    wall = 2.0
    floor = 2.0
    rear_h = 10.6
    nut_floor = 0.85
    # Bias the pouch away from the inner lands of R31–35 and the J2–5 leads.
    battery_xy = (-1.25, 0.4)

    @property
    def chamber(self):
        return 0.84 + self.gap

    @property
    def front_h(self):
        return self.chamber + self.skin

    @property
    def screw_tip(self):
        return self.screw_l + self.head_recess - self.rear_h

    @property
    def post_radius(self):
        # Leave two 0.4 mm paths behind the deepest corner of the hex pocket.
        return max(3.3, (self.nut_af + 2 * self.nut_clearance) / sqrt(3) + 0.8)

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if not isfinite(v) or (f.name != "cap_delta" and v <= 0):
                raise ValueError(f"Invalid {f.name}: {v}")
        if not (4 <= self.gap <= 6 and 1 <= self.skin <= 2):
            raise ValueError("Use a tested diffuser range: gap 4–6, skin 1–2 mm")
        if not (0.15 <= self.clearance <= 0.4 and -0.4 <= self.cap_delta <= 0.2):
            raise ValueError("Button fit exceeds coupon range or switch travel")
        if not (0.8 <= self.rib <= 1.2 and 0.05 <= self.baffle_gap <= 0.4):
            raise ValueError("Check baffle thickness and axial play")
        # The closest exposed outer-ring capacitor land is 4.74 mm from H1–H4.
        if self.post_radius + self.clearance + self.rib > 4.6 + 1e-8:
            raise ValueError("Reduce rib or clearance to keep the baffle clear of outer capacitor lands")
        if not (46 <= self.battery_l <= 53 and 30 <= self.battery_w <= 34
                and 4 <= self.battery_h <= 6 and 0.2 <= self.battery_gap <= 0.8):
            raise ValueError("Cell must fit the PCB keep-out and leave 1 mm axial reserve")
        if not (3.5 <= self.head_d <= 4.5 and 0.8 <= self.head_h <= self.head_recess <= 1.4):
            raise ValueError("Check the low-profile screw head and counterbore depth")
        if not (3.8 <= self.nut_af <= 4.0 and 1.4 <= self.nut_h <= 1.8
                and 0.1 <= self.nut_clearance <= 0.2):
            raise ValueError("Check M2 nut dimensions and side-entry clearance")
        if not self.nut_floor + self.nut_h <= self.screw_tip <= self.chamber - 1:
            raise ValueError("Screw must traverse the nut without reaching the diffuser")
        if not (9.3 <= self.usb_w <= 10 and 3.7 <= self.usb_h <= 4.3
                and 12 <= self.plug_w <= 14 and 6 <= self.plug_h <= 8
                and 38.6 <= self.plug_seat <= 39):
            raise ValueError("Check connector, cable overmould and plug seat")
        if not (2.5 <= self.tube_d <= 3.4 and 1 <= self.vent_d <= self.tube_d - 1):
            raise ValueError("The silicone tube needs at least 0.5 mm wall thickness")


def _round(r, lo, hi, xy=(0, 0)):
    return cq.Workplane("XY", origin=(*xy, lo)).circle(r).extrude(hi - lo)


def _box(w, d, lo, hi, xy=(0, 0)):
    return cq.Workplane("XY", origin=(*xy, lo)).rect(w, d).extrude(hi - lo)


def _turn(part, angle):
    return part.rotate((0, 0, 0), (0, 0, 1), angle)


def _locate(part, xy):
    return _turn(part, degrees(atan2(xy[1], xy[0]))).translate((*xy, 0))


def _group(workplanes):
    return cq.Workplane(obj=cq.Compound.makeCompound([part.val() for part in workplanes]))


def _usb_cutouts(p, b):
    # Centre on the back-mounted receptacle. The cable relief crosses the seam.
    z = -b.thickness - 3.26 / 2
    depth = -b.usb[1]

    def opening(width, height, depth, radius):
        return _box(width, 44 - depth, z - height / 2, z + height / 2,
                    (b.usb[0], -(44 + depth) / 2)).edges("|Y").fillet(radius)

    # Open the rear notch all the way to z=0 so the populated board can drop
    # in vertically. A short tongue on the cover closes the gap above J1.
    port = opening(p.usb_w, p.usb_h, depth, 0.55)
    port = port.union(_box(p.usb_w, 44 - depth, z, 1, (b.usb[0], -(44 + depth) / 2)))
    return port, opening(p.plug_w, p.plug_h, p.plug_seat, 1.7)


def _nut_post(p):
    # A side-loading pocket retains a solid shoulder between nut and PCB.
    # Slide the nut radially inward before fitting the outer baffle.
    half = p.nut_af / 2 + p.nut_clearance
    r = half * 2 / sqrt(3)
    slot = (cq.Workplane("XY", origin=(0, 0, p.nut_floor))
            .polyline([(-r, 0), (-r / 2, -half), (4, -half),
                       (4, half), (-r / 2, half)]).close()
            .extrude(p.nut_h + 2 * p.nut_clearance))
    return (_round(p.post_radius, 0, p.chamber).cut(slot)
            .cut(_round(1.2, -1, p.screw_tip + 0.45)))


def _front(p, b, plug):
    c = p.chamber
    cover = (_round(p.radius, 0, p.front_h).edges(">Z").fillet(2)
             .edges("<Z").chamfer(0.22)
             .cut(_round(p.radius - p.wall, -1, c)).cut(plug))
    inner = b.radius + 0.4
    lip = _box(p.usb_w - 2 * p.clearance, p.plug_seat - inner,
               -b.thickness - 1.63 + p.usb_h / 2, 0, (b.usb[0], -(p.plug_seat + inner) / 2))
    cover = cover.union(lip.edges("|Y and <Z").fillet(0.2))
    guide = _round(12, c - 2, c).cut(_round(10.5 + p.clearance, c - 3, c + 1))
    # A small bevel in the face catches light around the moving cap.
    aperture = _round(9 + p.clearance, c - 1, p.front_h + 1)
    bevel = (cq.Workplane("XY", origin=(0, 0, p.front_h - 0.25))
             .circle(9 + p.clearance).workplane(offset=0.5)
             .circle(9.5 + p.clearance).loft())
    cover = cover.union(guide).cut(aperture).cut(bevel)
    post = _nut_post(p)
    cover = cover.union(_group(_locate(post, xy) for xy in b.holes))
    tube_r = p.tube_d / 2
    socket = _round(tube_r + 1, c - 1.2, c, b.mic).cut(_round(tube_r + 0.2, c - 2, c + 1, b.mic))
    return cover.union(socket).cut(_round(p.vent_d / 2, c - 1, p.front_h + 1, b.mic))


def _cell_stops(p, floor_z, speaker):
    # Keep the south edge open for two independent temperature probes.
    rails = []

    def rail(w, d, x, y):
        rails.append(_box(w, d, floor_z, floor_z + 2.2, (x, y))
                     .edges("|Z").fillet(min(0.75, w / 2 - 0.05)).edges(">Z").fillet(min(0.4, w * 0.3)))

    x = p.battery_l / 2 + p.battery_gap + 0.8
    y = p.battery_w / 2 + p.battery_gap + 0.8
    rail(1.6, 20, -x, 0)
    # The short eastern wall leaves the south-east lead exit unobstructed.
    if speaker:
        rail(0.8, 14, x - 0.4, 4)
    else:
        rail(1.6, 14, x, 4)
    rail(20, 1.6, 0, y)
    rail(3.5, 1.6, -13.5, -y)
    rail(3.5, 1.6, 13.5, -y)
    return _group(rails).translate((*p.battery_xy, 0))


def _rear(p, b, port, plug, speaker):
    bot = -p.rear_h
    floor_z = bot + p.floor
    rim = p.radius - p.wall
    tray = (_round(p.radius, bot, 0).edges("<Z").fillet(2.6)
            .edges(">Z").chamfer(0.22).cut(_round(rim, floor_z, 1))
            .cut(port).cut(plug))
    tray = tray.union(_cell_stops(p, floor_z, speaker))

    # Short registration steps leave the upper-left inner wall free for FPC.
    seat = _box(3, 6, floor_z, 0, (rim, 0)).intersect(_round(rim + 0.5, floor_z, 0))
    seat = (seat.cut(_round(b.radius - 0.6, floor_z - 1, 1))
            .cut(_round(b.radius + p.clearance, -b.thickness, 1)))
    # Leave the upper corner of the speaker pocket clear of the PCB step.
    tray = tray.union(_group(_turn(seat, angle) for angle in (22 if speaker else 15, 78, 174, 215, 317)))

    # Relieve only the upper 1.6 mm, where the nearby R51 lands face the seat.
    shoulder = -b.thickness - 1.6
    boss = (_round(3.5, floor_z, floor_z + 2)
            .union(_round(2.8, floor_z, shoulder))
            .union(_round(POST_RADIUS, shoulder, -b.thickness)))
    tray = tray.union(_group(boss.translate((*xy, 0)) for xy in b.holes))
    bore = (_round(1.2, bot - 1, 1)
            .union(_round(p.head_d / 2 + 0.3, bot - 1, bot + p.head_recess)))
    return tray.cut(_group(bore.translate((*xy, 0)) for xy in b.holes))


def _button(p):
    c = p.chamber
    top = _round(9, c, p.front_h + 1).edges(">Z").fillet(0.6)
    flange = _round(10.5, c - 1, c)
    stem = _round(3, 1.5 - p.cap_delta, c - 1).edges("<Z").chamfer(0.15)
    return top.union(flange).union(stem)


def _baffle(p, b):
    # Each detour bulges outward only. This keeps the inner side clear of the
    # LEDs at r=24 and closes the radial nut slots once the frame is installed.
    h = p.chamber - p.baffle_gap
    half = p.rib / 2
    detours = [(xy, p.post_radius + p.clearance) for xy in b.holes]
    detours += [(b.mic, p.tube_d / 2 + 1 + p.clearance),
                ((0.7, 28.2), 3.4)]  # optional U10 + C25 pads

    def outline(extra, lo, hi):
        bumps = _group(_round(r + extra, lo, hi, xy) for xy, r in detours)
        return _round(28.5 - half + extra, lo, hi).union(bumps)

    outer = outline(p.rib, 0, h).cut(outline(0, -1, h + 1))
    inner = _round(19.5 + half, 0, h).cut(_round(19.5 - half, -1, h + 1))
    # The 24 middle LEDs are at 15° intervals, with capacitors halfway.
    # Place low ties in the free corridors between each LED and capacitor.
    # At 4.93° the tie clears both exposed land edges by about 0.325 mm.
    tie = _box(9, 0.8, 0, 0.8, (24, 0))
    links = _group(_turn(tie, a + 4.93) for a in (15, 105, 195, 285))
    return inner.union(links).union(outer)


def _hardware(p, b):
    seat = p.head_recess - p.rear_h
    head = _round(p.head_d / 2, seat - p.head_h, seat).edges("<Z").fillet(0.35)
    socket = (cq.Workplane("XY", origin=(0, 0, seat - p.head_h - 0.1))
              .polygon(6, 1.5, circumscribed=True).extrude(0.6))
    screw = head.cut(socket).union(_round(1, seat, p.screw_tip).edges(">Z").chamfer(0.12))
    nut = (cq.Workplane("XY", origin=(0, 0, p.nut_floor))
           .polygon(6, p.nut_af * 2 / sqrt(3)).extrude(p.nut_h)
           .cut(_round(1.01, 0, p.nut_h + p.nut_floor + 1)))
    return {"screws": _group(_locate(screw, xy) for xy in b.holes),
            "nuts": _group(_locate(nut, xy) for xy in b.holes)}


def battery_envelope(p, b, xy_play=0, z_play=0):
    """Rectangular maximum envelope swept over independent X, Y and Z offsets."""
    mid = (-p.rear_h + p.floor - b.thickness) / 2
    half = p.battery_h / 2 + z_play
    return _box(p.battery_l + 2 * xy_play, p.battery_w + 2 * xy_play,
                mid - half, mid + half, p.battery_xy)


def cell_probes(p, xy_play=0, z_play=0):
    """SEMITEC heads with insulation on the southern edge, leads pointing west."""
    edge = p.battery_xy[1] - p.battery_w / 2

    def sensor(x, w, depth, h):
        return _box(w + 2 * xy_play, depth + 2 * xy_play,
                    -5.5 - h / 2 - z_play, -5.5 + h / 2 + z_play, (x, edge - depth / 2))
    return {"ntc_10k": sensor(1.5, 4.2, 2.6, 4.0),
            "ntc_100k": sensor(-6.9, 3.4, 1.9, 1.9)}


def cable_space():
    """Free space for fanout and the battery pair, excluding final solder joints.

    The pair passes above the short stop, then turns down inside the speaker pair.
    These volumes can overlap at bends and are not part of the STEP assembly.
    """
    return {
        "fanout": _box(19.3, 2.75, -7.4, -3.45, (-3.15, -18.825)),
        "pair": _box(17, 1.20, -6.1, -3.9, (15, -18.05)),
        "bend": _box(2, 1.20, -7.8, -3.9, (22.5, -18.05)),
        "exit": _box(3.5, 1.20, -7.8, -5.8, (25.25, -18.05)),
        "leads": _box(1.1, 5, -7.8, -5.8, (26.45, -14.95)),
    }


def make_parts(p, b, *, speaker=False):
    """Return one Workplane per assembly item. Board datums come from board.py."""
    port, plug = _usb_cutouts(p, b)
    cell = battery_envelope(p, b)
    tube = _round(p.tube_d / 2, 0, p.chamber, b.mic).cut(_round(p.vent_d / 2, -1, p.chamber + 1, b.mic))
    return {"front": _front(p, b, plug), "rear": _rear(p, b, port, plug, speaker),
            "button": _button(p), "baffle": _baffle(p, b),
            "battery": cell, **cell_probes(p), "tube": tube, **_hardware(p, b)}
