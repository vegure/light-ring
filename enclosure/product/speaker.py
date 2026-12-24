# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh", "numpy<2.3", "scipy"]
# ///
"""Generate the speaker rear shell and its assembly using the original PCB and stack."""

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
AMP = (5, -26.5)
SLOTS = (-5, -2.5, 0, 2.5, 5)
NAME = "rear-speaker"
ASSEMBLY = "light-ring-speaker"
ENVELOPES = {
    "speaker": ("CMS-160903-18SP-X8_envelope", "DEA470"),
    "amp": ("MAX98357A_board_envelope", "046E69"),
    "spk_pads": ("speaker_terminations_envelope", "FFD681"),
    "j12_pads": ("J12_terminations_envelope", "88B3E0"),
    "j12_route": ("J12_bundle_envelope", "2270BE"),
    "spk_route": ("BTL_pair_envelope", "D66C26"),
}


def rear(tray, p):
    bottom = -p.rear_h
    floor = bottom + p.floor
    x, y = DRIVER
    ax, ay = AMP

    # Short locating ribs leave room for wires above them. The thin +X cell
    # stop is also the inner speaker stop. Retention is by tape, not preload.
    def rib(w, d, cx, cy, h):
        return _box(w, d, floor, floor + h, (cx, cy)).edges("|Z").fillet(0.3)

    tray = tray.union(_group([
        rib(7, 1, x - 0.6, y + 8.9, 1.4),
        rib(7, 1, x - 0.6, y - 8.9, 1.4),
        rib(1.4, 6, x + 5.6, y, 1.4),
        rib(1, 5, ax - 8.9, ay, 0.8), rib(1, 5, ax + 8.9, ay, 0.8),
        rib(8, 1, ax, ay - 6.9, 0.8), rib(4, 1, ax + 4, ay + 6.9, 0.8),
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


def check_amp_board():
    """The amplifier pocket assumes a rectangular single-sided daughterboard."""
    tree = board._read(board.PCB.parent / "speaker" / "speaker.kicad_pcb")
    lines = [line for line in board._many(tree, "gr_line")
             if board._one(line, "layer") == ["Edge.Cuts"]]
    corners = {board._xy(line, end) for line in lines for end in ("start", "end")}
    thickness = float(board._one(board._one(tree, "general"), "thickness")[0])
    top = all(board._one(fp, "layer") == ["F.Cu"] for fp in board._many(tree, "footprint"))
    build.require(len(lines) == len(corners) == 4 and top, "检查功放板板框以及贴装面")
    w, d = (max(axis) - min(axis) for axis in zip(*corners))
    build.require((w, d, thickness) == (16, 12, 1), "功放 PCB 尺寸变化，请复核后盖")


def assembly(p, b):
    mech = parts.make_parts(p, b, speaker=True)
    mech["rear"] = rear(mech["rear"], p)
    floor = p.floor - p.rear_h
    # The maximum driver envelope includes 0.5 mm compressed face gasket.
    # Include the amplifier's bottom insulator and top-side wire termination.
    mech["speaker"] = _box(9.2, 16.2, floor, floor + 3.7, DRIVER)
    mech["spk_pads"] = _box(9.2, 1.5, floor + 3.7, floor + 4.5, (DRIVER[0], -7.35))
    mech["amp"] = _box(16, 12, floor, floor + 2.6, AMP)
    j = b.footprints["J12"]
    mech["j12_pads"] = _box(3.8, 9.8, -b.thickness - 1.54, -b.thickness - 0.04, (j.x, j.y))
    # Use separate depths around H4 for the J12 bundle and tightly paired BTL leads.
    mech["j12_route"] = route([
        (j.x - 1, j.y - 1, -4.55), (29.5, -15.5, -4.6), (24.5, -21, -4.6),
        (23, -24, -4.6), (20, -27, -4.6), (16, -27, -4.6), (14.5, -26.5, -5.5),
    ], 1.0)
    mech["spk_route"] = route([
        (-5.2, -26.5, -6.7), (-5, -34.7, -7), (12, -34.8, -7), (21, -28.5, -7),
        (24, -24, -7), (27, -18, -7), (31, -13, -6.8), (32.2, -9.2, -5.8),
    ], 0.7)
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


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=build.HERE / "output")
    cli.add_argument("--check-only", action="store_true")
    args = cli.parse_args()
    p, b = parts.Params(), board.load_board()
    check_amp_board()
    mech = assembly(p, b)
    items = {name: build.shape(wp) for name, wp in (mech | b.parts()).items()}
    for name, obj in items.items():
        build.require(obj.isValid() and obj.Volume() > 0, f"{name} 实体无效")
    tray = items["rear"]
    build.require(len(tray.Solids()) == 1 and build.size(tray) == [80, 80, 10.6], "后盖尺寸或实体数错误")
    check_grille(tray, p)
    fit = build.check_fit(items, mech, p, b)
    gaps = {}
    for a, other in (("speaker", "battery"), ("speaker", "electronics"), ("amp", "usb"),
                     ("j12_pads", "spk_pads"), ("j12_route", "battery"),
                     ("spk_route", "battery"), ("spk_route", "j12_route")):
        gap = items[a].distance(items[other])
        build.require(gap >= 0.4 - 1e-6, f"{a} 与 {other} 设计间隙不足 0.4 mm")
        gaps[f"{a}_to_{other}"] = round(gap, 3)
    mag = b.footprints["U9"]
    fit.update(clear_grille_channels=len(SLOTS), driver_centre_mm=DRIVER, amp_centre_mm=AMP,
               speaker_to_u9_xy_mm=round(dist(DRIVER, (mag.x, mag.y)), 2),
               speaker_max_with_gasket_mm=build.size(items["speaker"]),
               amp_with_tape_and_wires_mm=build.size(items["amp"]),
               j12_bundle_d_mm=2.0, speaker_pair_d_mm=1.4, nominal_gaps_mm=gaps)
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
