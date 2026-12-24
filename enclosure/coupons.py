# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh", "numpy<2.3", "scipy"]
# ///
"""扩散样片与按键试配件（docs/system-design.md v0.3 第 7 节）。单位 mm。

运行：uv run enclosure/coupons.py
输出：enclosure/stl/（已按打印朝向摆放），并检查网格闭合与按键装配干涉。
"""

from pathlib import Path

import cadquery as cq
import trimesh

# ---------- 扩散样片 ----------
PLATE_THICKNESSES = [1.0, 1.5, 2.0]
GAPS = [4.0, 5.0, 6.0]  # 灯珠顶面到扩散板内表面
STRIP_W = 5.0  # 灯带宽
STRIP_PCB_T = 0.3  # 灯带基板厚（含背胶），按实物卡尺实测后修改
STRIP_LED_H = 0.84  # 灯带灯珠高
STRIP_CLR = 0.2  # 灯带槽单边间隙
SLOT_L = 50.0  # 可见灯区长度（160 颗/m 灯带约 8 颗）
SLOT_W = 8.2  # 整机一圈灯的腔宽：圈距 9 - 隔光筋 0.8
BOX_W = 26.0

# ---------- 按键试配件 ----------
PRESS_GAP = 5.0  # 整机气隙，按扩散样片结论修改
LED_H = 0.84
COVER_T = 1.5  # 前盖厚，按扩散样片结论修改
PROTRUDE = 1.0
SWITCH_H = 1.5  # TS-1187A-B-A-B
SWITCH_BODY = 5.1
SWITCH_TRAVEL = 0.25
CAP_D = 18.0
FLANGE_D = 21.0
FLANGE_T = 1.0
STEM_D = 6.0
GUIDE_H = 2.0
GUIDE_OD = 24.0
# 单边间隙：FDM 打 0.2/0.3/0.4，光固化打 0.15/0.2/0.25
CLEARANCES = [0.15, 0.2, 0.25, 0.3, 0.4]
CAP_DELTAS = [-0.4, -0.2, 0.0, 0.2, 0.4]  # 标记点数 1..5

PCB_TO_COVER = PRESS_GAP + LED_H  # 5.84
CAP_L = PCB_TO_COVER + COVER_T + PROTRUDE - SWITCH_H  # 6.84
POST_XY = 13.5
JIG = 34.0
BASE_T = 3.0

OUT = Path(__file__).parent / "stl"


def box(x, y, z, cx=0.0, cy=0.0, z0=0.0):
    return cq.Workplane("XY").box(x, y, z, centered=(True, True, False)).translate((cx, cy, z0))


def cyl(d, h, cx=0.0, cy=0.0, z0=0.0):
    return cq.Workplane("XY").circle(d / 2).extrude(h).translate((cx, cy, z0))


def engrave(part, text, x, y, top_z, size=5.0, rotate=0):
    label = cq.Workplane("XY").text(text, size, 0.4, combine=False, font="Arial")
    return part.cut(label.rotate((0, 0, 0), (0, 0, 1), rotate).translate((x, y, top_z - 0.4)))


# ---------- 扩散样片 ----------
PIN_X, PIN_Y, PIN_D, PIN_H = SLOT_L / 2 - 5, 9.0, 3.0, 3.0


def diffuser_base():
    t = 3.0
    base = box(SLOT_L + 26, BOX_W, t, z0=-t)
    depth = STRIP_PCB_T + STRIP_LED_H
    # 灯带槽两端贯通，灯珠顶面与底座上表面齐平
    base = base.cut(box(SLOT_L + 30, STRIP_W + 2 * STRIP_CLR, depth, z0=-depth))
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.union(cyl(PIN_D, PIN_H, sx * PIN_X, sy * PIN_Y))
    return base


def diffuser_spacer(gap):
    end = SLOT_L / 2 + 3
    spacer = box(2 * end, BOX_W, gap).union(box(10, BOX_W, gap, cx=-end - 5))
    spacer = spacer.cut(box(SLOT_L, SLOT_W, gap))
    for sx in (-1, 1):
        for sy in (-1, 1):
            spacer = spacer.cut(cyl(PIN_D + 0.5, gap, sx * PIN_X, sy * PIN_Y))
    return engrave(spacer, f"G{gap:g}", -end - 5, 0, gap, rotate=90)


def diffuser_plate(t):
    end = SLOT_L / 2 + 3
    plate = box(2 * end, BOX_W, t).union(box(10, BOX_W, t, cx=end + 5))
    return engrave(plate, f"T{t:.1f}", end + 5, 0, t, rotate=90)


# ---------- 按键试配件（z=0 为 PCB 正面）----------
def posts_xy():
    return [(sx * POST_XY, sy * POST_XY) for sx in (-1, 1) for sy in (-1, 1)]


def button_base():
    base = box(JIG, JIG, BASE_T, z0=-BASE_T)
    for x, y in posts_xy():
        base = base.cut(cyl(2.4, BASE_T, x, y, -BASE_T))
    wall, h, clr = 1.0, 0.7, 0.1
    half = SWITCH_BODY / 2 + clr
    for s in (-1, 1):
        base = base.union(box(SWITCH_BODY, wall, h, cy=s * (half + wall / 2)))
        base = base.union(box(wall, 2.4, h, cx=s * (half + wall / 2)))
    # 引脚下方通孔 + 底面走线槽，方便焊两根线接万用表
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.cut(box(1.4, 1.3, BASE_T, sx * 3.0, sy * 1.85, -BASE_T))
            base = base.cut(box(JIG / 2 - 2.3, 1.3, 1.5, sx * (JIG / 4 + 1.15), sy * 1.85, -BASE_T))
    return base


def button_cover(clr):
    z = PCB_TO_COVER
    cover = box(JIG, JIG, COVER_T, z0=z)
    for x, y in posts_xy():
        cover = cover.union(cyl(6.0, z, x, y))
    ring = cyl(GUIDE_OD, GUIDE_H, z0=z - GUIDE_H).cut(cyl(FLANGE_D + 2 * clr, GUIDE_H, z0=z - GUIDE_H))
    cover = cover.union(ring).cut(cyl(CAP_D + 2 * clr, COVER_T, z0=z))
    for x, y in posts_xy():
        cover = cover.cut(cyl(2.4, z + COVER_T, x, y))
    return engrave(cover, f"C{clr:.2f}", 0, 13.7, z + COVER_T, size=4.0)


def button_cap(delta, dots):
    top = SWITCH_H + CAP_L + delta
    flange_top = top - COVER_T - PROTRUDE
    flange_bottom = flange_top - FLANGE_T
    cap = cyl(CAP_D, top - flange_top, z0=flange_top).faces(">Z").chamfer(0.5)
    cap = cap.union(cyl(FLANGE_D, FLANGE_T, z0=flange_bottom))
    cap = cap.union(cyl(STEM_D, flange_bottom - SWITCH_H, z0=SWITCH_H))
    for i in range(dots):
        dot = cyl(1.4, 0.4, 7.0, 0, flange_bottom).rotate((0, 0, 0), (0, 0, 1), i * 30)
        cap = cap.cut(dot)
    return cap


def switch_dummy(pressed=0.0):
    body = box(SWITCH_BODY, SWITCH_BODY, 1.2)
    return body.union(cyl(2.0, SWITCH_H - pressed - 1.2, z0=1.2))


# ---------- 导出与检查 ----------
def overlap(a, b):
    return sum(s.Volume() for s in a.intersect(b).solids().vals())


def check_button_assembly():
    base = button_base()
    for clr in CLEARANCES:
        cover = button_cover(clr)
        assert overlap(cover, base) < 1e-6, "前盖与底座干涉"
        for pressed in (0.0, SWITCH_TRAVEL):
            cap = button_cap(0.0, 3).translate((0, 0, -pressed))
            for other in (cover, base, switch_dummy(pressed)):
                assert overlap(cap, other) < 1e-6, f"按键帽干涉 clr={clr} pressed={pressed}"


def export(name, part, flip=False):
    if flip:
        part = part.rotate((0, 0, 0), (1, 0, 0), 180)
    shape = part.val()
    assert len(part.solids().vals()) == 1 and shape.isValid(), f"{name}: 实体无效或不连通"
    shape = shape.translate((0, 0, -shape.BoundingBox().zmin))
    path = OUT / f"{name}.stl"
    path.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(shape, str(path), tolerance=0.01, angularTolerance=0.1)
    mesh = trimesh.load(path)
    ok = mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0 and mesh.body_count == 1
    assert ok, f"{name}: 网格未闭合或不是单一实体"
    print(f"OK {name:32s} {'x'.join(f'{v:.2f}' for v in mesh.extents)} mm")


def main():
    export("diffuser/base", diffuser_base())
    for g in GAPS:
        export(f"diffuser/spacer_gap{g:g}", diffuser_spacer(g))
    for t in PLATE_THICKNESSES:
        export(f"diffuser/plate_t{t:.1f}", diffuser_plate(t))

    check_button_assembly()
    export("button/base", button_base())
    for c in CLEARANCES:
        export(f"button/cover_c{c:.2f}", button_cover(c), flip=True)
    for dots, d in enumerate(CAP_DELTAS, start=1):
        export(f"button/cap_{dots}dot_L{CAP_L + d:.2f}", button_cap(d, dots), flip=True)


if __name__ == "__main__":
    main()
