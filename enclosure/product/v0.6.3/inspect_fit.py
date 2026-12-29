"""Geometry checks on generated and re-imported solids, independent of rendering."""
from itertools import combinations
from math import dist, hypot, pi

import cadquery as cq

from assembly import build, rear, speaker, parts, centreline, R_WIRE
from build import require, shape, bounds_of


def no_overlap(a, b, label):
    if build.boxes_overlap(bounds_of(a), bounds_of(b)):
        vol = sum(abs(s.Volume()) for s in a.intersect(b).Solids())
        require(vol < 1e-5, f"{label} 体积相交 {vol:.6f} mm³")


def full_wall(tray, test, label):
    require(abs(tray.intersect(test).Volume() - test.Volume()) < 1e-5, label)


def check_seats(tray, p, b):
    """Inspect the blind socket and the whole 1.5 mm roof, not just the axis."""
    z0 = -p.rear_h
    for i, xy in enumerate(rear.FEET, 1):
        empty = parts._round(rear.SEAT_D / 2 - .001, z0 - .2, z0 + rear.SEAT_DEPTH, xy)
        no_overlap(tray, empty.val(), f"脚位 {i} 直壁")
        roof = parts._round(rear.SEAT_D / 2, z0 + rear.SEAT_DEPTH, z0 + p.floor, xy)
        full_wall(tray, roof.val(), f"脚位 {i} 底厚不足")
    rad = rear.SEAT_D / 2 + rear.ENTRY
    rim = min(p.radius - 2.6 - hypot(*xy) - rad for xy in rear.FEET)
    head = min(dist(xy, h) for xy in rear.FEET for h in b.holes) - rad - (p.head_d / 2 + .3)
    require(rim >= .65 and head > 4, "脚垫座逼近圆角或螺钉口")
    return dict(roof_mm=round(p.floor - rear.SEAT_DEPTH, 3), lip_to_fillet_mm=round(rim, 4),
                lip_to_head_counterbore_mm=round(head, 4), socket_count=len(rear.FEET))


def check_rim(tray, p, variant):
    """Probe both side paths. Airflow, dirt ingress and light leakage need testing."""
    records = []
    for v in rear.VENTS:
        if variant != "vent":
            plug = rear.port(v, start=38.1, end=39.7).val()
            full_wall(tray, plug, f"{variant} 侧壁有意外开口")
            continue
        no_overlap(tray, rear.port(v).val(), "侧槽阻塞")
        # A large rectangular witness behind the entire capsule verifies the
        # shield covers the opening when looking along the normal at slot centre.
        witness = parts._box(.4, rear.SLOT_L, v.z - rear.SLOT_H / 2, v.z + rear.SLOT_H / 2,
                             ((rear.INNER + rear.OUTER) / 2, 0))
        full_wall(tray, parts._turn(witness, v.angle).val(), "径向遮挡不足")
        # The clear space is tested at both ends along a continuous tangential
        # arc and radial returns to r=34, at the actual slot height.
        a = v.angle
        curve = rear.sector(36.85, 37.85, a - 10.5, a + 10.5, v.z - .5, v.z + .5)
        no_overlap(tray, curve.val(), "挡片与圆壁间通道不足 1 mm")
        for side in (-1, 1):
            span = parts._box(3.6, 1., v.z - .5, v.z + .5, (35.8, 0))
            no_overlap(tray, parts._turn(span, a + side * 10).val(), "挡片端部通道堵塞")
        records.append(dict(angle_deg=a, z_mm=v.z, radial_screen=True, side_exits=2,
                            channel_test_mm=[1., 1.], shield_top_z_mm=v.guard_top,
                            floor_to_opening_mm=round(v.z - rear.SLOT_H / 2 + p.rear_h - p.floor, 3)))
    return records


def check_cover(tray, p, b, variant):
    require(tray.isValid() and len(tray.Solids()) == 1, "后盖应为单个有效实体")
    require(build.size(tray) == [p.radius * 2, p.radius * 2, p.rear_h], "后盖外形尺寸变化")
    require(abs(bounds_of(tray).zmax) < 1e-5, "后盖合口高度错误")
    if variant == "speaker":
        speaker.check_grille(tray, p)
    openings = check_rim(tray, p, variant)
    area = rear.SLOT_H * (rear.SLOT_L - rear.SLOT_H) + pi * (rear.SLOT_H / 2)**2
    return dict(seats=check_seats(tray, p, b), vents=openings,
                projected_slot_area_total_mm2=round(len(openings) * area, 4))



def check_probe(refs):
    """The base fit checker treats the board as a unit. Check RT2 internally too."""
    for a, b in combinations(refs, 2):
        if a.startswith("rt2") or b.startswith("rt2"):
            no_overlap(refs[a], refs[b], f"{a} × {b}")
    for name in ("rt2_j6", "rt2_j7"):
        require(all(refs[name].distance(refs[other]) < 1e-5 for other in ("rt2", "pads")),
                f"{name} 引线未接触探头或焊盘")
    require(refs["rt2_j6"].distance(refs["rt2_j7"]) > .04, "RT2 两根套管过近")
    return dict(wire_to_wire_mm=round(refs["rt2_j6"].distance(refs["rt2_j7"]), 4),
                terminal_contact=True, envelope_only=True)


def check_product(items, mech, p, b, variant):
    for label, obj in items.items():
        require(obj.isValid() and obj.Volume() > 0, f"无效装配件 {label}")
    tray = items["rear"]
    data = check_cover(tray, p, b, variant)
    func = speaker.check_assembly if variant == "speaker" else build.check_fit
    data["fit"] = func(items, mech, p, b)
    stand = rear.FOOT_H - rear.SEAT_DEPTH
    table = -p.rear_h - stand
    for name, obj in items.items():
        box = bounds_of(obj)
        if name.startswith("foot_"):
            require(abs(box.zmin - table) < 1e-5 and obj.distance(tray) < 1e-5,
                    "脚垫不同面或未接触后盖")
        else:
            require(box.zmin >= -p.rear_h - 1e-5, f"{name} 突出后盖")
    data["unloaded_table_gap_mm"] = stand
    data["unloaded_height_mm"] = round(bounds_of(items["button"]).zmax - table, 4)

    # Centreline and conservative tolerance deductions as in assembly/rt2.md.
    # The independent XY, Z board offsets have a 0.30 mm resultant.
    lines = {n: centreline(n, b).distance(tray) for n in ("J6", "J7")}
    allowed = R_WIRE + .015 + hypot(.15, .35) + .30 + .20
    remain = min(lines.values()) - allowed
    require(remain > .55, "RT2 套管接近后盖")
    data["rt2_to_case"] = dict(centreline_mm={n: round(d, 4) for n, d in lines.items()},
                               allowance_mm=round(allowed, 4), residual_mm=round(remain, 4))
    if variant == "vent":
        shield = shape(parts._group(rear.guard(p, v) for v in rear.VENTS))
        underside = shield.distance(items["pcb"])
        require(underside >= .9999, "挡片顶端与 PCB 太近")
        data["shield_to_pcb_mm"] = round(underside, 4)
    return data

