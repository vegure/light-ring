# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh", "numpy<2.3", "scipy"]
# ///
"""Light Ring v0.6 rear grille and the two direct BTL leads from U15."""

import argparse
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq

import board
import build
import parts
from parts import _box, _group

DRIVER = (32.2, 0)
WIRE_RADIUS = .35
WIRES = ("spk_positive", "spk_negative")
SLOTS = (-5, -2.5, 0, 2.5, 5)
NAME = "rear-speaker"
ASSEMBLY = "light-ring-speaker"
ENVELOPES = {
    "speaker": ("CMS-160903-18SP-X8_envelope", "DEA470"),
    "spk_pads": ("speaker_terminations_envelope", "FFD681"),
    "spk_joints": ("J15_J16_terminations_envelope", "B4BEC7"),
    "spk_positive": ("J15_SPK_P_envelope", "E05133"),
    "spk_negative": ("J16_SPK_N_envelope", "2169A2"),
}


def rear(tray, p):
    bottom = -p.rear_h
    floor = bottom + p.floor
    x, y = DRIVER

    # Short locating ribs leave room for wires above them. The shifted cell
    # stop leaves space for the insulated battery pair. Retention is by tape.
    def rib(w, d, cx, cy, h):
        return _box(w, d, floor, floor + h, (cx, cy)).edges("|Z").fillet(0.3)

    tray = tray.union(_group([
        rib(7, 1, x - 0.6, y + 8.9, 1.4),
        rib(7, 1, x - 0.6, y - 8.9, 1.4),
        rib(1.4, 6, x + 5.6, y, 1.4),
    ]))

    # The acoustic window is 6.6 × 13.6 mm. Shallow grooves across the
    # outside radius keep the five openings vented when placed on a table.
    slots = (cq.Workplane("XY", origin=(x, y, bottom - 1))
             .pushPoints([(0, dy) for dy in SLOTS]).slot2D(5.7, 1.5)
             .extrude(p.floor + 2))
    channels = _group(_box(10, 1.7, bottom - 1, bottom + 0.6, (x + 5, y + dy))
                      for dy in SLOTS)
    return tray.cut(slots).cut(channels)


def route(points, radius):
    """Conservative round bundle between the breakouts, excluding solder fanout."""
    tubes = []
    for start, end in zip(points, points[1:]):
        delta = cq.Vector(end) - cq.Vector(start)
        tubes.append(cq.Solid.makeCylinder(radius, dist(start, end), start, delta.normalized()))
    for point in points[1:-1]:
        tubes.append(cq.Solid.makeSphere(radius, point, angleDegrees1=-90))
    return cq.Workplane(obj=tubes[0].fuse(*tubes[1:]))


def lead_paths(p, b):
    """Separate Ø0.7 insulated leads, from the joints to the terminal fanout."""
    start = -b.thickness - .04 - board.TERMINATION_HEIGHT
    floor = p.floor - p.rear_h
    paths = {}
    for name, offset, (_, x, y, _, _) in zip(WIRES, (-.55, .55), b.speaker_lands(), strict=True):
        paths[name] = [(x, y, start), (x, y, -4.4),
                       (30.5 + offset, -15.4, -5.4), (32.2 + offset, -12.0, -5.6),
                       (DRIVER[0] + offset, -9.6, floor + 4.1),
                       (DRIVER[0] + offset, -8.1, floor + 4.1)]
    return paths


def assembly(p, b):
    mech = parts.make_parts(p, b, speaker=True)
    mech["rear"] = rear(mech["rear"], p)
    floor = p.floor - p.rear_h
    # The maximum driver envelope includes 0.5 mm compressed face gasket.
    mech["speaker"] = _box(9.2, 16.2, floor, floor + 3.7, DRIVER)
    mech["spk_pads"] = _box(9.2, 1.5, floor + 3.7, floor + 4.5, (DRIVER[0], -7.35))
    z = -b.thickness - .04
    mech["spk_joints"] = _group(
        _box(2 * dx, 2 * dy, z - board.TERMINATION_HEIGHT, z, (x, y))
        for _, x, y, dx, dy in b.speaker_lands())
    for name, path in lead_paths(p, b).items():
        mech[name] = route(path, WIRE_RADIUS)
    return mech


def check_grille(obj, p):
    # A clear bore through each slot and a connected passage to the edge.
    x, y = DRIVER
    bottom = -p.rear_h
    for dy in SLOTS:
        hole = parts._round(0.65, bottom, bottom + p.floor, (x, y + dy))
        side = _box(10, 1.5, bottom, bottom + 0.5, (x + 5, y + dy))
        for probe in (hole, side):
            build.require(obj.intersect(probe.val()).Volume() < 1e-5, "出音通道被挡住")


def export_assembly(path, items):
    names = {key: label for key, (label, _) in ENVELOPES.items()}
    names["rear"] = NAME
    colors = {label: color for label, color in ENVELOPES.values()}
    colors[NAME] = build.COLORS["rear"]
    labeled = {names.get(key, key): obj for key, obj in items.items()}
    # Preserve trim curves where the channels intersect the filleted base.
    return build.export_assembly(path, labeled, title="Light Ring - Speaker",
                                 colors=build.COLORS | colors, write_pcurves=True)


def check_assembly(items, mech, p, b):
    for name, obj in items.items():
        build.require(obj.isValid() and obj.Volume() > 0, f"{name} 实体无效")
    tray = items["rear"]
    build.require(len(tray.Solids()) == 1 and build.size(tray) == [2 * p.radius, 2 * p.radius, p.rear_h],
                  "后盖尺寸或实体数错误")
    check_grille(tray, p)
    fit = build.check_fit(items, mech, p, b)
    gaps = {}
    for a, other in (("speaker", "battery"), ("speaker", "electronics"),
                     ("spk_joints", "rear"), ("spk_joints", "power_amp")):
        gap = items[a].distance(items[other])
        build.require(gap >= 0.4 - 1e-6, f"{a} 与 {other} 设计间隙不足 0.4 mm")
        gaps[f"{a}_to_{other}"] = round(gap, 3)
    wiring = [build.shape(v) for v in parts.cable_space().values()]
    for name in WIRES:
        lead = items[name]
        for end in ("spk_joints", "spk_pads"):
            build.require(lead.distance(items[end]) < 1e-5, f"{name} 未到达 {end}")
        gap = min(lead.distance(o) for o in wiring + [tray, items["power_amp"], items["electronics"]])
        build.require(gap >= .4, f"{name} 与后盖、器件或电池引线过近")
        gaps[f"{name}_to_wiring_case_or_parts"] = round(gap, 3)
    gaps["lead_to_lead"] = round(items[WIRES[0]].distance(items[WIRES[1]]), 3)
    build.require(gaps["lead_to_lead"] > 0, "两条输出引线重叠")
    mag = b.footprints["U9"]
    fit.update(clear_grille_channels=len(SLOTS), driver_centre_mm=DRIVER,
               speaker_to_u9_xy_mm=round(dist(DRIVER, (mag.x, mag.y)), 2),
               speaker_max_with_gasket_mm=build.size(items["speaker"]),
               speaker_wire_d_mm=WIRE_RADIUS * 2, nominal_gaps_mm=gaps,
               wire_centrelines_mm={k: [[round(t, 4) for t in xyz] for xyz in path]
                                    for k, path in lead_paths(p, b).items()})
    return fit


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=build.HERE / "output")
    cli.add_argument("--check-only", action="store_true")
    cli.add_argument("--meshes", type=Path, help="另存扬声器版装配坐标网格及 scene.json")
    args = cli.parse_args()
    p, b = parts.Params(), board.load_board()
    mech = assembly(p, b)
    items = {name: build.shape(wp) for name, wp in (mech | b.parts()).items()}
    fit = check_assembly(items, mech, p, b)
    tray = items["rear"]
    if args.meshes:
        if args.meshes.resolve() == (args.out / "stl").resolve():
            cli.error("渲染坐标和打印坐标不可共用 STL 目录")
        build.render_inputs(args.meshes, items, p, b)
    print("扬声器后盖装配检查通过", fit, flush=True)
    if args.check_only:
        return
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as tmp:
        folder = Path(tmp)
        step = folder / f"{NAME}.step"
        stl = folder / f"{NAME}.stl"
        model = folder / f"{ASSEMBLY}.step"
        tray.exportStep(str(step))
        report = dict(fit=fit, step={NAME: build.step_check(step, tray),
                                     ASSEMBLY: export_assembly(model, items)},
                      stl={NAME: build.print_mesh(NAME, tray, stl, angular_tolerance=0.2)})
        check = folder / f"{NAME}.json"
        build.write_json(check, report)
        for path, dest in ((step, args.out / "step"), (model, args.out / "step"),
                           (stl, args.out / "stl"), (check, args.out)):
            dest.mkdir(exist_ok=True)
            path.replace(dest / path.name)
    print("整机与后盖 STEP、后盖 STL 回读通过", args.out)


if __name__ == "__main__":
    main()
