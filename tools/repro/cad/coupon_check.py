"""Read back v0.6.10 manufacturing coupons without regenerating any parts.

All STEP placements are in the assembly frame. Run through the CAD build CLI.
The gauges below are transient test tools, not new production geometry.
"""

from hashlib import sha256
from itertools import combinations
import json
from math import cos, dist, isclose, pi, radians, sin, sqrt

import cadquery as cq
import trimesh


EPS = 0.001  # small inward displacement to distinguish area contact from edge contact
H1 = (18.3194, 21.8323)
HOLES = [(sx * H1[0], sy * H1[1]) for sx in (-1, 1) for sy in (-1, 1)]


def require(ok, note):
    if not ok:
        raise ValueError(note)


def polar(r, angle):
    return (r * cos(radians(angle)), r * sin(radians(angle)))


def cylinder(xy, r, z, top):
    return cq.Solid.makeCylinder(r, top - z, (*xy, z))


def hexagon(xy, af, z, top):
    return (
        cq.Workplane("XY", origin=(*xy, z))
        .polygon(6, 2 * af / sqrt(3))
        .extrude(top - z)
        .val()
    )


def nut(xy):
    return hexagon(xy, 4, -9.30, -7.70).cut(cylinder(xy, 1.01, -10, -7))


def volume(a, b):
    return sum(abs(s.Volume()) for s in a.intersect(b).Solids())


def apart(a, b, label):
    require(volume(a, b) < 1e-5, f"{label}: solid interference")


def bearing(high, low, label):
    """Axial bearing area proxy, not a pressure or strength prediction."""
    apart(high, low, label)
    require(high.distance(low) < 1e-5, f"{label}: missing contact")
    area = volume(high.translate((0, 0, -EPS)), low) / EPS
    require(area > 0.1, f"{label}: no axial bearing area")
    return round(area, 5)


def circles(solid, diameter, z):
    centers = set()
    for edge in solid.Edges():
        if edge.geomType() == "CIRCLE" and abs(2 * edge.radius() - diameter) < 1e-5:
            x, y, h = edge.arcCenter().toTuple()
            if abs(h - z) < 1e-5:
                centers.add((round(x, 5), round(y, 5)))
    return sorted(centers)


def read_parts(out, coupons):
    report = json.loads((out / "checks.json").read_text())
    require(report["mechanical_version"] == "0.6.10", "Unexpected mechanical version")
    hashes = {}

    def read(rel, target):
        path = out / rel
        hashes[rel] = sha256(path.read_bytes()).hexdigest()
        require(hashes[rel] == target, f"{rel}: mismatch against checks.json")
        return path

    def step(rel, target):
        item = cq.importers.importStep(str(read(rel, target)))
        require(
            item.size() == 1 and len(item.val().Solids()) == 1 and item.val().isValid(),
            rel,
        )
        return item.val()

    parts = {}
    for name in (
        "latch-front",
        "latch-rear",
        "stack-front",
        "stack-rear",
        "stack-upper",
        "stack-baffle",
        "stack-witness",
        "four-holes",
        "nut-fit",
        "spacer",
        "rear-closed",
    ):
        key = name if name in ("spacer", "rear-closed") else "test-" + name
        folder = {"spacer": "reference", "rear-closed": "step"}.get(key, "coupons")
        src = f"{folder}/{key}.step"
        solid = step(src, report["files_sha256"][src])
        parts[name] = solid
        if not key.startswith("test-"):
            continue
        src = f"coupons/{key}.stl"
        mesh = trimesh.load_mesh(read(src, report["files_sha256"][src]))
        meta = coupons[key]["stl"]
        require(
            mesh.is_volume
            and mesh.body_count == 1
            and len(mesh.faces) == meta["faces"],
            key,
        )
        require(
            isclose(mesh.volume, solid.Volume(), rel_tol=0.005), key + " STL volume"
        )
        # Undo the independent print orientations. A mirrored or recentered
        # sector would be misleading when locating holes or the single latch.
        flip = key.endswith("-front")
        require(
            meta["print_rotate_x_deg"] == 180 * flip and abs(mesh.bounds[0, 2]) < 1e-4,
            key,
        )
        if flip:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(pi, [1, 0, 0]))
        mesh.apply_translation([0, 0, solid.BoundingBox().zmin - mesh.bounds[0, 2]])
        require(
            dist(mesh.center_mass, solid.Center().toTuple()) < 0.02, key + " STL datum"
        )
        require(dist(mesh.extents, meta["size_mm"]) < 0.025, key + " STL dimensions")
    for name in ("lift", "cradle"):
        src = f"tools/{name}.step"
        parts[name] = step(src, report["files_sha256"][src])
    return parts, hashes


def stack(p):
    # OD3 pad, M2x12 plain shank and cylindrical upper bound for the nominal crown.
    rear, front, lower, upper, sheet = (
        p["stack-" + k] for k in ("rear", "front", "baffle", "upper", "witness")
    )
    pad = polar(28.5, 19.93)
    screw = cylinder(H1, 1, -10.50, 1.50).fuse(cylinder(H1, 1.825, 1.50, 3.15))
    items = dict(
        front=front,
        rear=rear,
        lower=lower,
        upper=upper,
        sheet=sheet,
        washer=p["spacer"].translate((*H1, 0)),
        screw=screw,
        nut=nut(H1),
        foam=cylinder(pad, 1.50, 2.39, 4.04),
    )
    require(
        circles(sheet, 2.2, -1.60) == [H1] == circles(sheet, 2.2, 0), "1.60 witness"
    )
    require(
        circles(lower, 2.8, 1.50) == [H1] == circles(rear, 2.7, -1.60),
        "stack screw axis",
    )
    # The cutout has only one mounting ear. The two optional 7 mm supports
    # straddle a moulded stop, not the screw. The 0.50 shim carries the pad load.
    items.update(
        post1=cylinder((22.50, 9.70), 2, -8.60, -1.60),
        post2=cylinder((30.00, 9.70), 2, -8.60, -1.60),
        shim=cylinder(pad, 1.5, 0, 0.50),
    )
    for a, b in combinations(items, 2):
        apart(items[a], items[b], a + " vs " + b)
    contacts = {}
    for path in (
        "front rear nut",
        "front upper foam lower washer sheet rear",
        "screw lower",
        "lower shim sheet post1 rear",
        "sheet post2 rear",
    ):
        keys = path.split()
        for a, b in zip(keys, keys[1:]):
            contacts[a + "-" + b] = bearing(items[a], items[b], a + " to " + b)
    require(contacts["front-rear"] > 100, "Incomplete perimeter seating land")
    require(contacts["front-upper"] > 25, "Missing groove seat")
    for key in ("upper-foam", "foam-lower", "lower-shim", "shim-sheet"):
        require(abs(contacts[key] - pi * 1.5**2) < 0.001, key + " partial land")
    # Check that the lip has entered its pocket with an axial gap, not
    # bottomed out in place of the authentic R38–42 parting land.
    lip = cylinder(polar(38.40, 39), 0.15, -1.90, -0.02)
    require(abs(volume(front, lip) - lip.Volume()) < 1e-5, "39 degree pilot")
    require(abs(rear.distance(lip) - 0.45) < 1e-4, "pilot floor clearance")
    # At first contact the free pad spans 2.00 mm. Keep the pilot fully
    # engaged with the gap between the faces open by 0.35 mm.
    open_foam = cylinder(pad, 1.5, 2.39, 4.39)
    bearing(upper.translate((0, 0, 0.35)), open_foam, "free pad")
    apart(upper.translate((0, 0, 0.35)), front.translate((0, 0, 0.35)), "pilot entry")
    apart(front.translate((0, 0, 0.35)), rear, "first contact")
    require(
        volume(upper, open_foam) > 2.4, "free-thickness pad must not fit a closed unit"
    )
    for raised in (front, upper):
        apart(raised.translate((0, 0, 0.35)), lower, "opening travel")
    # Use the same cradle for the sector. Hold the outside of the ring level.
    bearing(rear, p["cradle"], "sector on cradle")
    apart(p["cradle"], screw, "driver relief")
    require(abs(items["nut"].distance(p["cradle"]) - 0.70) < 1e-5, "cradle gap")
    gaps = dict(
        front_to_inner_wall=front.distance(lower),
        upper_to_lower=upper.distance(lower),
        nominal_crown_to_upper=screw.distance(upper),
        sheet_to_lower=sheet.distance(lower),
    )
    require(
        all(
            abs(v - goal) < 1e-5
            for v, goal in zip(gaps.values(), (0.32, 0.50, 0.89, 0.50))
        ),
        "stack gaps",
    )
    return dict(
        sector_deg=[10, 63],
        screw_xy_mm=H1,
        pad_xy_mm=[round(a, 5) for a in pad],
        bearing_area_mm2=contacts,
        gaps_mm={k: round(v, 5) for k, v in gaps.items()},
        nominal_compression_mm=0.35,
        pilot_bottom_clearance_mm=0.45,
        fixture="扇形两切面分别对齐，用外夹具平行压到合缝。单孔不能防转，单垫不能自行保持平行。",
        supports="可在见证片下放两根 Ø4×7.00 托柱，中心 (22.50,9.70) 和 (30.00,9.70)。软垫轴线上可在见证片和下架间临时放 Ø3×0.50 支片。按实测余隙配平，禁止顶起下架。仅试验用。",
        limits="见证片基材厚 1.60，带凸点总高 3.00。H1 另加一片 PA66 硬垫。外力夹持不能代替整圈翘曲、保持力或四垫压力测试。",
    )


def latch(p):
    top, base = p["latch-front"], p["latch-rear"]
    free = volume(top, base)
    require(free > 0.10, "Expected interference with free, rigid hook")
    # Only the nose below the neck translates as a rigid body. Independently
    # check the rest of the unbent stem against the rear at the same lifts.
    cut = cq.Workplane("XY", origin=(39, 0, -8)).box(
        5, 5, 2.40, centered=(True, True, False)
    )
    cut = cut.val().rotate((0, 0, 0), (0, 0, 1), 343)
    nose, rest = top.intersect(cut), top.cut(cut)
    require(nose.Volume() > 5, "Missing hook nose")
    area = bearing(rest, base, "latch rim")
    wedge = p["lift"].rotate((0, 0, 0), (0, 0, 1), 334)
    bearing(wedge, base, "wedge on seam")
    bearing(top.translate((0, 0, 0.32)), wedge, "wedge travel")
    samples = []
    for z in (0, 0.17, 0.32, 0.90, 1, 1.30, 1.5):
        radial = max(0, min(0.23 + z, 0.40, 1.30 - z))
        moving = nose.translate((*polar(-radial, 343), z))
        apart(moving, base, "loaded hook")
        apart(rest.translate((0, 0, z)), base, "stationary stem envelope")
        if z <= 1.30:
            require(moving.distance(base) < 1e-5, "lost ramp contact")
            require(
                volume(moving.translate((*polar(0.005, 343), 0)), base) > 1e-6,
                "missed ramp control",
            )
        else:
            require(moving.distance(base) > 0.10, "hook still retained")
        samples.append([z, round(radial, 4)])
    return dict(
        sector_deg=[327, 354],
        hook_deg=343,
        wedge_deg=334,
        undeformed_interference_mm3=round(free, 6),
        seam_bearing_mm2=area,
        lift_vs_radial_inward_mm=samples,
        fixture="用导向夹具保持两侧切面齐平、同轴开合。此段没有整机的定位唇。用一片专用塑料楔，限深 0.92，抬盖 0.32 后沿轴向继续提起。",
        limits="自由钩在闭合位置有意干涉。仅核受力钩头离散位姿，余杆按自由外形检查，不计算力、疲劳或三扣同步。",
    )


def fit_gauges(p):
    bar, ring, tray = p["nut-fit"], p["four-holes"], p["rear-closed"]
    require(
        circles(bar, 1.24, -12)
        == [
            (-12.0, -6.0),
            (-1.20, -6.0),
            (1.20, -6.0),
            (9.6, -6.0),
            (12.0, -6.0),
            (14.4, -6.0),
        ],
        "notch groups must correspond to the three AF sizes",
    )
    require(
        circles(ring, 1.6, 0) == [(-9.7476, -26.7812)], "pitch ring orientation mark"
    )
    pockets = []
    for n, (x, af) in enumerate([(-12, 4.30), (0, 4.40), (12, 4.50)], 1):
        xy = (x, 0)
        apart(bar, hexagon(xy, af, -9.70, -7.70), "nut pocket")
        require(
            volume(bar, hexagon(xy, af + 0.02, -9.4, -8)) > 0.05, "oversize AF entered"
        )
        apart(bar, cylinder(xy, 2.75, -12, -9.8), "counterbore")
        apart(bar, cylinder(xy, 1.35, -7.7, -1.6), "screw bore")
        pockets.append(
            dict(notches=n, af_mm=af, seat_mm2=bearing(bar, nut(xy), "nut shoulder"))
        )
    require(
        circles(ring, 2.20, 0) == HOLES == circles(ring, 2.20, -2.50), "pitch witness"
    )
    require(circles(tray, 2.70, -1.60) == HOLES, "carrier holes")
    placed = ring.translate((0, 0, 0.9))
    seats = bearing(placed, tray, "pitch ring seat")
    require(abs(seats - 4 * pi * (2.5**2 - 1.35**2)) < 0.01, "four seating lands")
    for xy in HOLES:
        pin = cylinder(xy, 1, -9.5, 2)
        apart(placed, pin, "pitch gauge pin")
        apart(tray, pin, "boss pin")
    return dict(
        pockets=pockets,
        throat_d_mm=2.70,
        counterbore_d_depth_mm=[5.50, 2.20],
        pitch_xy_mm=HOLES,
        seat_area_mm2=seats,
        fixture="螺母试条边缘一、二、三道缺口依次对应 4.30、4.40、4.50 对边，中间窝是正式尺寸。四孔框削平边朝 USB、小孔在左下，单独放在完整封闭底座，四根 Ø2 光杆试通。",
        limits="四孔框厚 2.50，放平后上表面比名义平面高 0.90。只验孔距及支承面，不作 1.60 厚度见证片或紧固量规。",
    )


def inspect(out, coupons):
    parts, hashes = read_parts(out, coupons)
    return dict(
        mechanical_version="0.6.10",
        files_sha256=hashes,
        method="生产 STEP 回读，试片 STL 复查方向、体积与网格。承压面积取轴向内移 0.001 mm 的相交体积除以位移。名义尺寸，非实物试验。",
        stack=stack(parts),
        latch=latch(parts),
        gauges=fit_gauges(parts),
    )
