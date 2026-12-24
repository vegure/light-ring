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
COLORS = {
    "front": "E5EEF4", "rear": "28384C", "button": "D3DEE8", "baffle": "FAFAF9",
    "battery": "B9BEC7", "screws": "C7A25B", "nuts": "C7A25B", "tube": "9CABB0",
    "pcb": "116158", "leds": "F5F4E9", "lenses": "FBE4A4", "capacitors": "B6A07C",
    "switch": "5B6165", "usb": "B6BCC1", "usb_tongue": "202B35", "module": "A1ABB0",
    "electronics": "363D44", "pads": "DEB15A",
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

    # 检验外部插头到插座端面之间的通道，金属段不伸入简化插座内部。
    usb = bounds["usb"]
    x, z = usb.center.x, usb.center.z
    # 插板时，插座从上方垂直落入后盖。插座最宽处在高度中心，
    # 从该截面向上扫到后盖外；下方的圆角已由插座就位检查覆盖。
    entry = (cq.Workplane("XY").box(usb.xlen, usb.ylen, 1 - z)
             .translate((x, usb.center.y, (1 + z) / 2)).val())
    clear("usb_vertical_entry", entry, "rear")

    def plug(w, h, r, y):
        d = p.radius + 5 + y
        return (cq.Workplane("XY").box(w, d, h).edges("|Y").fillet(r)
                .translate((x, y - d / 2, z)).val())

    for name in ("front", "rear"):
        clear("plug_grip", plug(12.6, 6.6, 1.6, -38.8), name)
        clear("plug_tip", plug(8.4, 2.6, 1.2, usb.ymin), name)
    # 声孔需贯穿前盖、硅胶管及 PCB，对准麦克风声口。
    bore = cq.Solid.makeCylinder(0.225, p.front_h + b.thickness,
                                 (*b.mic, -b.thickness))
    for name in ("front", "tube", "pcb", "baffle"):
        clear("mic_path", bore, name)
    return dict(pairs_checked=checked, exact_intersections=exact, collisions=0,
                overlap_limit_mm3=1e-5, switch_travel_mm=TRAVEL,
                button_travel_mm=round(travel, 4), mic_path_diameter_mm=0.45,
                plug_grip_mm=[12.6, 6.6], plug_tip_mm=[8.4, 2.6],
                usb_vertical_entry_width_mm=round(usb.xlen, 4))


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
