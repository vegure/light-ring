# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""Build printable parts, coupon sets and complete ME v0.6.7 STEP assemblies."""

import argparse
import math
from hashlib import sha256
import json
from math import dist, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

import cadquery as cq
import trimesh

import mount as m
from mount import HERE, ORIGINAL, build, parts, shape, base, rear, require
from inspect_fit import check_probe, check_cover, no_overlap, bounds_of
from assembly import speaker, centreline, R_WIRE
from pcb_reference import source_sha256
import clearances

SOURCE = base.ROOT
PUBLISHED = json.loads((ORIGINAL / "output/checks.json").read_text())
OUT = HERE / "output"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def locked(meta):
    source = {k: source_sha256(k) for k in PUBLISHED["locked_sources"]}
    require(
        source == PUBLISHED["locked_sources"] and meta == PUBLISHED["source"],
        "PCB, CPL or production files changed. Review the board datum.",
    )
    return source


def keep_part(tmp, rel, obj):
    src = ORIGINAL / "output" / rel
    require(sha(src) == PUBLISHED["files_sha256"][rel], rel)
    dest = tmp / rel
    shutil.copyfile(src, dest)
    require(sha(src) == sha(dest), rel)
    if rel.endswith(".step"):
        return build.step_check(dest, obj)
    mesh = trimesh.load_mesh(dest)
    require(
        mesh.is_volume
        and mesh.body_count == 1
        and abs(mesh.volume / obj.Volume() - 1) < 0.005,
        rel,
    )
    return dict(
        faces=len(mesh.faces),
        size_mm=build.size(obj),
        watertight=True,
        bodies=1,
        print_rotate_x_deg=180,
        volume_mm3=round(mesh.volume, 3),
    )


def nut_coupon(p):
    # Same seat, lip and lead-in as a real housing. Raised notches on the
    # long side identify the pockets (1,2,3), independent of print orientation.
    z = m.FLOOR
    floor = p.floor - p.rear_h
    bar = m.box(36, 12, z, floor).edges("|Z").fillet(0.8)
    for i, (x, af) in enumerate([(-12.0, 4.30), (0.0, 4.40), (12.0, 4.50)], 1):
        root = m.disc(3.5, floor, floor + 2.0).union(m.disc(2.8, floor, -3.2))
        root = root.union(m.disc(2.5, -3.2, -1.6))
        bar = bar.union(root.translate((x, 0, 0)))
        # Use exactly the production pocket cutter, including its chamfer.
        bar = bar.cut(m.nut_cut(af).translate((x, 0, 0)))
        for j in range(i):
            bar = bar.cut(
                m.disc(0.62, z - 0.1, floor + 0.2, (x + (j - (i - 1) / 2) * 2.4, -6.0))
            )
    return bar


def gauge(b):
    # Low-cost pitch witness, with the connector facing the flat. NOT a board CAD.
    ann = m.ring(28.5, 4.0, -2.50, 0.0)
    holes = m.at_holes(m.disc(1.10, -3, 0.5), b)
    mark = m.box(9.0, 3.8, -3.0, 0.5, (0, -33.0))
    return ann.cut(holes).cut(mark).cut(m.disc(0.8, -3.0, 0.5, b.mic))


def stack_shell_coupon(shell):
    # Preserve the shared R38–42 seating land and the complete locating lip.
    rim = rear.sector(16.80, m.RADIUS + 1, 10.0, 63.0, m.FLOOR - 1.0, 8.0)
    return shell.intersect(rim)


def coupons(p, b, lid, stock):
    # The unmodified local lock and release pocket, plus a real ear and
    # complete tie around H1. Trial components share assembly coordinates.
    latch = rear.sector(33.0, m.RADIUS + 1, 327.0, 354.0, m.FLOOR - 1.0, 8.0)
    stack = rear.sector(16.80, 34.0, 10.0, 63.0, m.FLOOR - 1.0, 8.0)
    ref = m.disc(36.0, -1.60, 0.0).cut(m.at_holes(m.disc(1.10, -2.0, 1.0), b))
    clip = {
        "test-latch-front": lid.intersect(latch),
        "test-latch-rear": stock["rear"].intersect(latch),
        "test-stack-front": stack_shell_coupon(lid),
        "test-stack-rear": stack_shell_coupon(stock["rear"]),
    }
    for key, obj in (
        ("baffle", stock["baffle"]),
        ("upper", stock["upper"]),
        ("witness", ref),
    ):
        clip["test-stack-" + key] = obj.intersect(stack)
    # Keep the inboard handling tab clear of the ear, screw and optical walls.
    tab = m.turn(
        m.box(6.5, 5.0, -1.60, 0.0, (15, 0)).union(m.disc(2.20, 0, 1.4, (14.5, 0))), 34
    )
    clip["test-stack-witness"] = clip["test-stack-witness"].union(tab)
    for k in ("front", "upper", "baffle", "rear"):
        no_overlap(
            shape(clip["test-stack-" + k]),
            shape(clip["test-stack-witness"]),
            "thickness coupon",
        )
    clip["test-nut-fit"] = nut_coupon(p)
    clip["test-four-holes"] = gauge(b)
    return clip


def one(tmp, k, obj, flip=False):
    require(obj.isValid() and len(obj.Solids()) == 1, f"Invalid print part {k}")
    step = tmp / f"step/{k}.step"
    stl = tmp / f"stl/{k}.stl"
    obj.exportStep(str(step))
    return dict(
        step=build.step_check(step, obj),
        stl=build.print_mesh("front" if flip else k, obj, stl),
    )


def verify_housing(tray, p, b, variant):
    check_cover(tray, p, b, variant)
    for vent in rear.VENTS:
        # The former R41 witness ends inside the new shell. Test the full wall.
        if variant == "vent":
            no_overlap(tray, shape(rear.port(vent, end=p.radius + 1)), "through vent")
        else:
            probe = shape(rear.port(vent, start=38.1, end=p.radius - 0.25))
            require(
                abs(tray.intersect(probe).Volume() - probe.Volume()) < 1e-5,
                "closed rim",
            )
    for z, h in [
        (m.FLOOR, m.COUNTER_H),
        (m.FLOOR + m.COUNTER_H + 0.2, m.NUT_Z - m.FLOOR - m.COUNTER_H - 0.2),
    ]:
        is_fixture = z == m.FLOOR
        bore = (
            m.disc(m.COUNTER_D / 2, z, z + h)
            if is_fixture
            else m.hexagon(m.HEX_AF, z, z + h)
        )
        no_overlap(tray, shape(m.at_holes(bore, b)), "blind nut profile")
        stop = (
            m.disc(m.COUNTER_D / 2 + 0.08, z, z + h)
            if is_fixture
            else m.hexagon(m.HEX_AF + 0.08, z, z + h)
        )
        for xy in b.holes:
            require(
                tray.intersect(shape(parts._locate(stop, xy))).Volume() > 0.25,
                "oversize hole",
            )
    # Re-imported STEP: depth, throat, positive bearing shoulder, and fit at
    # all four positions. A larger AF across flats must not pass the hard stop.
    depth = round(m.NUT_Z - m.FLOOR, 4)

    def bodies(wp):
        return shape(m.at_holes(wp, b))

    for obj in [m.nut_cut(m.HEX_AF), m.hexagon(m.NUT_AF, m.FLOOR - 0.1, m.NUT_Z)]:
        no_overlap(tray, bodies(obj), "pocket or flange obstruction")
    for xy in b.holes:
        check = m.hexagon(m.NUT_AF, m.NUT_Z, m.NUT_Z + 0.10).cut(
            m.disc(m.BORE, m.NUT_Z - 0.1, m.NUT_Z + 0.2)
        )
        witness = shape(parts._locate(check, xy))
        require(
            abs(tray.intersect(witness).Volume() - witness.Volume()) < 1e-5,
            "missing bearing face",
        )
    edge = (
        min(dist(xy, pt) for xy in b.holes for pt in rear.FEET)
        - 4.00
        - (rear.SEAT_D / 2 + rear.ENTRY)
    )
    require(edge - 0.25 > 2.5, "retainer enters foot recess")
    # Run a full-size adhesive witness at all four hex apertures. The
    # The widened fixture well ends in a full circular film land.
    x = m.FLOOR
    patch = bodies(m.disc(4.0, x - 0.15, x))
    no_overlap(tray, patch, "tape intersects underside")
    require(tray.distance(patch) < 1e-5, "tape gap")
    area = math.pi * 4**2 - math.pi * (m.COUNTER_D / 2) ** 2
    width = 4 - m.COUNTER_D / 2 - 0.25
    require(width >= 1.0, "not enough adhesive land")
    for centre in b.holes:
        # A 0.01 mm inward shift interrogates actual material just under the tape.
        test = shape(m.disc(4, x, x + 0.01, centre))
        actual = tray.intersect(test).Volume() / 0.01
        require(abs(actual - area) < 0.001, "incomplete underside land")
    return dict(
        pockets=4,
        nut_pocket_depth_mm=depth,
        film_to_foot_mm=round(edge, 5),
        film_land_per_tape_mm2=round(area, 5),
        min_film_radial_land_at_025_mm=round(width, 5),
        film_gap_to_table_mm=2.35,
        throat_d_mm=m.BORE * 2,
        hex_mm=m.HEX_AF,
    )


def check_product(items, mech, p, b, variant):
    """Keep the v0.6.3 assembly gates. The external tape is a separate bottom datum."""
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
        if name == "retainers":
            require(len(obj.Solids()) == 4, "missing exterior nut covers")
            no_overlap(obj, tray, "cover against rear")
            for film in obj.Solids():
                dim = bounds_of(film)
                require(
                    abs(dim.zmax + p.rear_h) < 1e-5
                    and abs(dim.zmin + p.rear_h + 0.15) < 1e-5,
                    "misplaced tape",
                )
                require(
                    film.distance(tray) < 1e-5 and dim.zmin - table >= 2.34999,
                    "tape is loose or too close to the table",
                )
            data["unloaded_table_gap_at_film_mm"] = round(box.zmin - table, 4)
        elif name.startswith("foot_"):
            require(
                abs(box.zmin - table) < 1e-5 and obj.distance(tray) < 1e-5,
                "脚垫不同面或未接触后盖",
            )
        else:
            require(box.zmin >= -p.rear_h - 1e-5, f"{name} 突出后盖")
    data["unloaded_table_gap_mm"] = stand
    data["unloaded_height_mm"] = round(bounds_of(items["button"]).zmax - table, 4)

    # Centreline and conservative tolerance deductions as in assembly/rt2.md.
    # The independent XY, Z board offsets have a 0.30 mm resultant.
    lines = {n: centreline(n, b).distance(tray) for n in ("J6", "J7")}
    allowed = R_WIRE + 0.015 + hypot(0.15, 0.35) + 0.30 + 0.20
    remain = min(lines.values()) - allowed
    require(remain > 0.55, "RT2 套管接近后盖")
    data["rt2_to_case"] = dict(
        centreline_mm={n: round(d, 4) for n, d in lines.items()},
        allowance_mm=round(allowed, 4),
        residual_mm=round(remain, 4),
    )
    if variant == "vent":
        shield = shape(parts._group(rear.guard(p, v) for v in rear.VENTS))
        underside = shield.distance(items["pcb"])
        require(underside >= 0.9999, "挡片顶端与 PCB 太近")
        data["shield_to_pcb_mm"] = round(underside, 4)
    return data


def projections(p):
    # The PCB, vent and foot XY maps are still the production baseline.
    # Recompute the dimensions referenced to the changed bottom surface.
    report = clearances.check(rear.VENTS, rear.FEET)
    foot = report["feet_mm"]
    del foot["screw_recess"]
    foot["floor_remaining"] = round(p.floor - rear.SEAT_DEPTH, 5)
    for vent in report["vents"]:
        g = p.rear_h - 2.60 + vent["slot_z_mm"] - rear.SLOT_H / 2
        require(g > report["allowances_mm"]["z"], "port touches the heel")
        vent["vertical_mm"]["slot_above_fillet"] = round(g, 5)
    return report


def generate(tmp, meshes):
    p = m.params()
    b, source = base.load_board()
    files = locked(source)
    refs = base.board_items(b)
    package, skin = m.cover_set(p, b)
    lid = m.front(skin, 0.0)
    for ext in ("step", "stl"):
        (tmp / ext).mkdir()
    data = dict(
        mechanical_version="0.6.7",
        pcb_version="0.6.2",
        rear_version="0.6.7",
        source=source,
        locked_sources=files,
        rt2=check_probe(refs),
        geometry=PUBLISHED["geometry"],
        lock=m.lock_meta(),
        printed={},
        variants={},
        scope="Reference electronics and maximum battery envelope. Lid is free in print files, seated in assemblies. Foam at nominal 17.5% on dedicated lands. Spacer is a purchased part, its files are gauges only.",
    )
    data["projections"] = projections(p)
    data["envelope_mm"] = dict(
        diameter=p.radius * 2,
        body=round(p.front_h + p.rear_h, 4),
        exterior_bottom=m.FLOOR,
        interior_floor=round(p.floor - p.rear_h, 4),
        rear=p.rear_h,
        deck=round(p.floor, 4),
        battery_center_xy=p.battery_xy,
        battery_limit_xyz=[p.battery_l, p.battery_w, p.battery_h],
    )
    report = data["printed"]
    board = cq.Compound.makeCompound(list(refs.values()))
    data["pcb_step"] = keep_part(tmp, "step/pcb-v0.6.2.step", board)
    for variant in rear.VARIANTS:
        print("Building", variant, flush=True)
        items, mech = m.assembly(p, b, refs, variant, package)
        if variant == "vent":
            report["front"] = one(tmp, "front", shape(lid), True)
            report["button"] = one(tmp, "button", items["button"], True)
            for name, wp in (
                {
                    "baffle": package["baffle"],
                    "upper": package["upper"],
                    "spacer": m.spacer(),
                    **coupons(p, b, lid, mech),
                }
            ).items():
                report[name] = one(tmp, name, shape(wp), name.endswith("front"))
                print(name, report[name]["stl"]["size_mm"], flush=True)
        name = "rear-" + variant
        report[name] = one(tmp, name, items["rear"])
        restored = shape(cq.importers.importStep(str(tmp / f"step/{name}.step")))
        pocket = verify_housing(restored, p, b, variant)
        case = check_product(items, mech, p, b, variant)
        del case["seats"]["lip_to_head_counterbore_mm"]
        case["seats"].update(pocket)
        require(
            abs(
                case["seats"]["roof_mm"]
                - data["projections"]["feet_mm"]["floor_remaining"]
            )
            < 1e-6,
            "inconsistent foot depth",
        )
        if meshes:
            folder = (
                meshes
                if variant == "vent"
                else meshes.with_name(meshes.name + "-" + variant)
            )
            m.scene(folder, items, p, b, variant)
        path = tmp / f"step/light-ring-{variant}.step"
        case["assembly_step"] = build.export_assembly(
            path,
            items,
            title=f"Light Ring ME v0.6.7 {variant}",
            colors=m.COLORS,
            write_pcurves=True,
        )
        data["variants"][variant] = case
        print(
            variant,
            case["fit"]["pairs_checked"],
            "checks,",
            case["fit"]["collisions"],
            "clashes,",
            case["assembly_step"]["solids"],
            "solids",
            flush=True,
        )
    require(files == locked(source), "PCB changed during build")
    data["files_sha256"] = {
        str(f.relative_to(tmp)): sha(f) for f in sorted(tmp.rglob("*")) if f.is_file()
    }
    build.write_json(tmp / "checks.json", data)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--meshes",
        type=Path,
        help="new directory, outside the repository, for rendering and independent tests",
    )
    args = ap.parse_args()
    s = args.meshes.resolve() if args.meshes else None
    if s and any(
        f.exists() or f == SOURCE or SOURCE in f.parents
        for f in [s, s.with_name(s.name + "-closed"), s.with_name(s.name + "-speaker")]
    ):
        ap.error("use a fresh scene path outside the source tree")
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as dr:
        tmp = Path(dr)
        generate(tmp, s)
        outputs = [
            x for x in sorted(tmp.rglob("*")) if x.is_file() and x.name != "checks.json"
        ]
        for f in outputs + [tmp / "checks.json"]:
            target = OUT / f.relative_to(tmp)
            target.parent.mkdir(exist_ok=True)
            f.replace(target)


if __name__ == "__main__":
    main()
