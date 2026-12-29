# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh", "numpy<2.3", "scipy"]
# ///
"""从 KiCad 布局和参数生成整机 STEP、四件打印 STL 及几何检查记录。单位 mm。"""

import argparse
from dataclasses import asdict
from itertools import combinations
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import trimesh
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.Quantity import Quantity_Color

import board
import parts


HERE = Path(__file__).resolve().parent
PRINT = ("front", "rear", "button", "baffle")
TRAVEL = 0.25
# Sensitivity checks in mm, not vendor tolerances or measured printing errors.
USB_X, USB_Z = 0.30, 0.10
BOARD_XY, CELL_Z = 0.20, 0.10
BUTTON_XY, MIC_XY = 0.15, 0.20
COLORS = {
    "front": "E5EEF4", "rear": "28384C", "button": "D3DEE8", "baffle": "FAFAF9",
    "battery": "B9BEC7", "screws": "C7A25B", "nuts": "C7A25B", "tube": "9CABB0",
    "ntc_10k": "187D73", "ntc_100k": "B33548", "cell_terminations": "B4BEC7",
    "pcb": "116158", "leds": "F5F4E9", "lenses": "FBE4A4", "capacitors": "B6A07C",
    "switch": "5B6165", "usb": "B6BCC1", "usb_tongue": "202B35", "module": "A1ABB0",
    "electronics": "363D44", "pads": "DEB15A", "power_amp": "1F757E",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def shape(wp):
    return wp.val() if wp.size() == 1 else cq.Compound.makeCompound(wp.vals())


def bounds_of(obj):
    # STL 导出会给实体缓存三角网格，量尺寸时始终取原始 CAD 曲面。
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(obj.wrapped, box, False)
    return cq.BoundBox(box)


def size(obj):
    box = bounds_of(obj)
    return [round(v, 4) for v in (box.xlen, box.ylen, box.zlen)]


def save_mesh(obj, path, angular_tolerance=0.08):
    ok = obj.exportStl(str(path), tolerance=0.008, angularTolerance=angular_tolerance, relative=False)
    require(ok, f"STL 导出失败：{path}")


def render_inputs(folder, items, p, b):
    folder.mkdir(parents=True, exist_ok=True)
    for name, obj in items.items():
        save_mesh(obj, folder / f"{name}.stl")
    write_json(folder / "scene.json", dict(
        params=asdict(p), leds=b.leds, mic=b.mic, holes=b.holes, thickness=b.thickness,
        front_h=p.front_h, rear_h=p.rear_h, chamber=p.chamber, radius=p.radius,
    ))


def boxes_overlap(a, b):
    # 共面接触允许，跳过在任一方向上无体积交叠的实体对。
    return (min(a.xmax, b.xmax) - max(a.xmin, b.xmin) > 1e-6
            and min(a.ymax, b.ymax) - max(a.ymin, b.ymin) > 1e-6
            and min(a.zmax, b.zmax) - max(a.zmin, b.zmin) > 1e-6)


def post_land_gap(b):
    """Distance to the PCB support after independent ±X, ±Y registration errors."""
    gaps = []
    for centre in b.holes:
        sweep = bounds_of(parts._box(2 * BOARD_XY, 2 * BOARD_XY, -1, 0, centre).val())
        gap, pin = min(b.rear_land_gaps(sweep))
        gaps.append((gap - parts.POST_RADIUS, pin))
    gap, pin = min(gaps)
    require(gap > 0, f"背面焊盘 {pin} 进入后盖螺柱偏位包络，余量 {gap:.3f} mm")
    return round(gap, 4), pin


def check_fit(items, mechanical, p, b):
    """逐对检查结构件及其与板上器件包络的交集。PCB 内部件间的间距由 KiCad 检查。"""
    bounds = {name: bounds_of(obj) for name, obj in items.items()}
    checked = 0
    exact = 0

    def clear(name, obj, other):
        nonlocal checked, exact
        checked += 1
        if not boxes_overlap(bounds[name] if name in bounds else bounds_of(obj), bounds[other]):
            return
        exact += 1
        common = obj.intersect(items[other])
        volume = sum(abs(s.Volume()) for s in common.Solids())
        require(volume < 1e-5, f"装配干涉 {name} × {other}：{volume:.6f} mm³")

    for a, c in combinations(items, 2):
        if a in mechanical or c in mechanical:
            clear(a, items[a], c)

    # 正偏移延长压杆，缩短剩余行程。负偏移增加空行程。
    travel = TRAVEL - p.cap_delta
    require(travel > 0, "按键预压超出开关行程")
    pressed = items["button"].translate((0, 0, -travel))
    down = shape(b.switch(press=TRAVEL))
    require(abs(bounds_of(pressed).zmin - bounds_of(down).zmax) < 1e-4,
            "按到底时开关与压杆高度不一致")
    for name in items:
        if name not in ("button", "switch"):
            clear("button_pressed", pressed, name)
    require(sum(s.Volume() for s in pressed.intersect(down).Solids()) < 1e-5,
            "按到底时压杆与开关本体干涉")
    # The guide, flange and plunger are concentric and round. One radial
    # offset represents any direction of lateral play in this interface.
    for button, switch in ((items["button"], items["switch"]), (pressed, down)):
        shifted = button.translate((BUTTON_XY, 0, 0))
        clear("button_offset", shifted, "front")
        require(shifted.intersect(switch).Volume() < 1e-5, "偏心按键与开关干涉")

    # 用方角外包络扫过允许的横向和高度偏差。金属段只到简化插座端面。
    usb = bounds["usb"]
    x, z = usb.center.x, usb.center.z
    width = usb.xlen + 2 * USB_X
    base = usb.zmin - USB_Z
    shell = parts._box(width, usb.ylen, base, usb.zmax + USB_Z, (x, usb.center.y)).val()
    entry = parts._box(width, usb.ylen, base, 1, (x, usb.center.y)).val()
    clear("usb_vertical_entry", entry, "rear")

    def plug(w, h, r, y):
        d = p.radius + 5 + y
        return (cq.Workplane("XY").box(w + 2 * USB_X, d, h + 2 * USB_Z).edges("|Y").fillet(r)
                .translate((x, y - d / 2, z)).val())

    for name in ("front", "rear"):
        clear("usb_offset", shell, name)
        clear("plug_grip", plug(12.6, 6.6, 1.6, -38.8), name)
        clear("plug_tip", plug(8.4, 2.6, 1.2, usb.ymin), name)
    clear("usb_offset", shell, "power_amp")
    if "speaker" in items:
        for wire in ("spk_positive", "spk_negative"):
            clear("usb_offset", shell, wire)
    # 声孔需贯穿前盖、硅胶管及 PCB，对准麦克风声口。
    bore = cq.Solid.makeCylinder(0.225, p.front_h + b.thickness,
                                 (*b.mic, -b.thickness))
    for name in ("front", "tube", "pcb", "baffle"):
        clear("mic_path", bore, name)
    shifted_bore = cq.Solid.makeCylinder(0.225 + MIC_XY, p.front_h, (*b.mic, 0))
    for name in ("front", "tube", "baffle"):
        clear("mic_offset", shifted_bore, name)

    # Include all four square corners even for a rounded pouch. Travel to the
    # stops is relative to the case. PCB registration adds to it for board parts.
    cell = shape(parts.battery_envelope(p, b, p.battery_gap, CELL_Z))
    relative = shape(parts.battery_envelope(p, b, p.battery_gap + BOARD_XY, CELL_Z))
    probes = parts.cell_probes(p, p.battery_gap, CELL_Z)
    relative_probes = parts.cell_probes(p, p.battery_gap + BOARD_XY, CELL_Z)
    wiring = {name: shape(vol) for name, vol in parts.cable_space().items()}
    fanout = bounds_of(wiring["fanout"])
    for ref, cx, cy, _, _ in b.cell_lands():
        require(fanout.xmin + BOARD_XY <= cx <= fanout.xmax - BOARD_XY
                and fanout.ymin + BOARD_XY <= cy <= fanout.ymax - BOARD_XY,
                f"{ref} 超出电池和温度探头接线区")
    for label, space in wiring.items():
        require(space.intersect(cell).Volume() < 1e-5, f"电池包络侵入线束位置 {label}")
    for name in items:
        if name == "battery" or name in probes:
            continue
        on_board = name not in mechanical or name in ("spk_joints", "spk_positive", "spk_negative")
        clear("cell_sweep", relative if on_board else cell, name)
        for label, probe in (relative_probes if on_board else probes).items():
            clear(label + "_sweep", shape(probe), name)
        for label, space in wiring.items():
            clear("cable_" + label, space, name)
    lands = list(b.rear_land_gaps(bounds_of(relative)))
    gap, nearest = min(lands)
    require(gap > 1e-6, f"背面焊盘 {nearest} 进入电池偏位包络，请复核焊锡和引线")
    # The power amplifier is fitted to the common PCB in both configurations.
    amp = items["power_amp"]
    amp_gap = min(amp.distance(items["rear"]), *(amp.distance(v) for v in wiring.values()))
    require(amp_gap > math.hypot(BOARD_XY, BOARD_XY), "U15 与后盖或电池引线位置冲突")
    post_gap, post_pin = post_land_gap(b)
    margins = {
        "usb_x_mm": USB_X, "usb_z_mm": USB_Z,
        "usb_shell_to_case_mm": round(min(shell.distance(items[n]) for n in ("front", "rear")), 4),
        "button_radial_mm": BUTTON_XY, "mic_radial_mm": MIC_XY,
        "cell_size_mm": size(items["battery"]), "cell_centre_xy_mm": p.battery_xy,
        "cell_probes_mm": {n: size(items[n]) for n in probes},
        "cell_termination_height_mm": board.TERMINATION_HEIGHT,
        "probe_to_termination_mm": round(min(shape(probe).distance(items["cell_terminations"])
                                            for probe in relative_probes.values()), 4),
        "lead_fanout_mm": size(wiring["fanout"]),
        "cell_to_stop_xy_mm": p.battery_gap, "cell_z_mm": CELL_Z, "pcb_xy_mm": BOARD_XY,
        "cell_sweep_to_electronics_mm": round(min(relative.distance(items["electronics"]),
                                                    relative.distance(amp)), 4),
        "amp_to_rear_or_wiring_mm": round(amp_gap, 4),
        "amp_to_cell_sweep_mm": round(relative.distance(amp), 4),
        "post_sweep_to_land_xy_mm": post_gap, "nearest_post_land": post_pin,
        "nearest_rear_land": nearest, "min_rear_land_xy_mm": round(gap, 4),
        "expansion_land_xy_mm": {ref: round(d, 4) for d, ref in sorted(lands)
                                 if ref.split(".")[0] in ("R31", "R32", "R33", "R34", "R35")},
    }
    if "speaker" in items:
        gaps = {name: round(relative.distance(items[name]), 4)
                for name in ("spk_positive", "spk_negative", "spk_joints")}
        require(min(gaps.values()) >= .4, "扬声器线或焊点靠近电芯偏位包络")
        margins["cell_sweep_to_speaker_mm"] = round(cell.distance(items["speaker"]), 4)
        margins["cell_sweep_to_cables_mm"] = min(gaps.values())
        margins["cell_sweep_to_audio_mm"] = gaps
    u15 = b.footprints["U15"]
    return dict(board_sha256=b.sha256, amp_xy_mm=[round(u15.x, 4), round(u15.y, 4)],
                speaker_land_xy_mm={r: [round(x, 4), round(y, 4)] for r, x, y, _, _ in b.speaker_lands()},
                pairs_checked=checked, exact_intersections=exact, collisions=0,
                overlap_limit_mm3=1e-5, switch_travel_mm=TRAVEL,
                button_travel_mm=round(travel, 4), mic_path_diameter_mm=0.45,
                plug_grip_mm=[12.6, 6.6], plug_tip_mm=[8.4, 2.6],
                usb_vertical_entry_width_mm=round(width, 4), tolerance_checks=margins)


def print_mesh(name, obj, path, angular_tolerance=0.08):
    if name in ("front", "button"):
        obj = obj.rotate((0, 0, 0), (1, 0, 0), 180)
    obj = obj.translate((0, 0, -bounds_of(obj).zmin))
    save_mesh(obj, path, angular_tolerance)
    mesh = trimesh.load_mesh(path)
    require(mesh.is_volume and mesh.body_count == 1 and mesh.is_watertight
            and mesh.is_winding_consistent, f"{name} 网格未闭合、法线不一致或实体不连通")
    require(abs(mesh.bounds[0, 2]) < 1e-4, f"{name} 没有贴合打印平面")
    require(math.isclose(mesh.volume, obj.Volume(), rel_tol=0.005),
            f"{name} 网格体积偏离实体超过 0.5%")
    return dict(size_mm=size(obj), volume_mm3=round(obj.Volume(), 3),
                faces=len(mesh.faces), watertight=True, bodies=1,
                print_rotate_x_deg=180 if name in ("front", "button") else 0)


def step_check(path, expected):
    obj = shape(cq.importers.importStep(str(path)))
    count = len(obj.Solids())
    require(obj.isValid() and count == len(expected.Solids()),
            f"{path.name} STEP 回读失败或实体数改变")
    require(math.isclose(obj.Volume(), expected.Volume(), rel_tol=1e-5),
            f"{path.name} STEP 回读体积不符")
    require(all(abs(a - b) < 0.01 for a, b in zip(size(obj), size(expected))),
            f"{path.name} STEP 回读尺寸不符")
    return dict(solids=count, size_mm=size(obj), valid=True)


def export_assembly(path, items, *, title="Light Ring", colors=COLORS, write_pcurves=False):
    assembly = cq.Assembly(name=title)
    for name, obj in items.items():
        srgb = bytes.fromhex(colors[name])
        rgb = [Quantity_Color.Convert_sRGB_To_LinearRGB_s(v / 255) for v in srgb]
        assembly.add(obj, name=name, color=cq.Color(*rgb))
    assembly.export(str(path), write_pcurves=write_pcurves)
    return step_check(path, assembly.toCompound())


def export(folder, items, report):
    step, stl = folder / "step", folder / "stl"
    step.mkdir()
    stl.mkdir()
    report["step"] = {}
    report["stl"] = {}
    for name in PRINT:
        obj = items[name]
        path = step / f"{name}.step"
        obj.exportStep(str(path))
        report["step"][name] = step_check(path, obj)
        report["stl"][name] = print_mesh(name, obj, stl / f"{name}.stl")
        print(f"{name}  {size(obj)} mm   STEP + STL OK", flush=True)

    report["step"]["light-ring"] = export_assembly(step / "light-ring.step", items)
    write_json(folder / "checks.json", report)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=HERE / "output", help="STEP、STL 与检查记录目录")
    ap.add_argument("--config", type=Path, help="覆盖 Params 默认值的 JSON 文件")
    ap.add_argument("--meshes", type=Path, help="另存渲染用装配坐标网格及 scene.json")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--meshes-only", action="store_true", help="仅导出渲染网格，跳过检查")
    mode.add_argument("--check-only", action="store_true", help="仅检查实体与装配，不导出产品文件")
    args = ap.parse_args()
    if args.meshes_only and not args.meshes:
        ap.error("--meshes-only 需要指定 --meshes 目录")
    if args.meshes and args.meshes.resolve() == (args.out / "stl").resolve():
        ap.error("渲染坐标和打印坐标不可共用 STL 目录")
    params = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    require(isinstance(params, dict) and all(type(v) in (int, float) and math.isfinite(v)
                                            for v in params.values()), "参数必须为有限数值")
    p = parts.Params(**params)
    b = board.load_board()
    mechanical = parts.make_parts(p, b)
    references = b.parts(press=max(p.cap_delta, 0))
    items = {k: shape(v) for k, v in (mechanical | references).items()}
    if args.meshes:
        render_inputs(args.meshes, items, p, b)
    if args.meshes_only:
        return

    for name, obj in items.items():
        require(obj.isValid() and obj.Volume() > 0, f"{name} 实体无效")
        if name in PRINT:
            require(len(obj.Solids()) == 1, f"{name} 不是单一实体")
    for name, face_z in (("front", p.front_h), ("rear", -p.rear_h)):
        box = bounds_of(items[name])
        surface = box.zmax if name == "front" else box.zmin
        require(all(abs(v - 2 * p.radius) < 0.01 for v in (box.xlen, box.ylen))
                and abs(surface - face_z) < 0.01, f"{name} 叠层尺寸偏差 {size(items[name])}")
    report = dict(params=asdict(p), pcb_thickness_mm=b.thickness, led_count=len(b.leds),
                  shell_height_mm=round(p.front_h + p.rear_h, 4),
                  fit=check_fit(items, mechanical, p, b))
    print("实体与装配检查通过", report["fit"], flush=True)
    if not args.check_only:
        # 全部检查通过后才更新现有文件，保留目录内其他输出。
        args.out.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.out) as tmp:
            folder = Path(tmp)
            export(folder, items, report)
            for path in folder.rglob("*"):
                if path.is_file():
                    dest = args.out / path.relative_to(folder)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    path.replace(dest)
        print("完整 STEP 回读通过", args.out)


if __name__ == "__main__":
    main()
