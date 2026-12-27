# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""Original engineering plots from binary assembly sections and Q4 fields."""

import argparse
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
PRE = HERE / "preview"
OUT = HERE / "output"
FONT = os.environ.get("LR_FONT", "/System/Library/Fonts/Hiragino Sans GB.ttc")
W, H, S = 1800, 1190, 2
ink, muted, rule = "#12283c", "#495f71", "#cfdee3"
teal, hot, sky, bg = "#007770", "#ae4724", "#34628d", "#f1f6f7"
palette = dict(
    pcb="#28665f",
    rear="#8daabf",
    front="#d7e5f0",
    leds="#e0b862",
    baffle="#18a197",
    upper="#efa746",
    screws="#ddb262",
    nuts="#ab7439",
    retainers="#3a5267",
    spacers="#5eb8df",
    cushions="#9b5377",
    tube="#715d9a",
    lift="#f49853",
    cradle="#f49853",
)


@lru_cache(maxsize=48)
def font(s):
    return ImageFont.truetype(FONT, round(S * s))


def p(x, y):
    return (int(round(S * x)), int(round(S * y)))


def label(x, y, t, s=24, c=ink, anchor="lm", b=0.0):
    draw.text(
        p(x, y), t, font=font(s), fill=c, anchor=anchor, stroke_width=round(b * S), stroke_fill=c
    )


def line(pts, c=muted, t=1.5):
    draw.line([p(*q) for q in pts], c, round(S * t))


def disk(x, y, r, col, outline=None, w=1.0):
    draw.ellipse([p(x - r, y - r), p(x + r, y + r)], fill=col, outline=outline, width=int(w * S))


def box(x, z, X, Z, col="#ffffff", r=14):
    draw.rounded_rectangle([p(x, z), p(X, Z)], r * S, fill=col)


def leader(pt, x, y, msg, color=ink, s=21):
    i = 1 if x > pt[0] else -1
    knee = (x - i * 22, y)
    line([pt, knee, (x - i * 8, y)], color, 1.45)
    disk(*pt, 4, color, "white", 1.0)
    label(x, y, msg, s, color, "lm" if i > 0 else "rm")


def start(title, sub):
    global paper, draw
    paper = Image.new("RGB", (W * S, H * S), bg)
    draw = ImageDraw.Draw(paper)
    label(50, 58, title, 40, ink, b=0.62)
    label(W - 52, 57, "LIGHT RING      /      ME 0.6.6      +      PCB 0.6.2", 22, teal, "rm")
    line([(50, 107), (W - 50, 107)], rule, 2)
    label(51, 1144, sub, 22, muted)
    label(W - 51, 1144, "名义尺寸   /   mm", 22, muted, "rm")


def end(name):
    out = paper.resize((W, H), Image.Resampling.LANCZOS)
    out.save(PRE / name, optimize=True)


def section(name, angle, window, loc, k, c=None, zoffset=0.0, xy=False, move=(0, 0), cam=None):
    """Even-odd fill directly from triangles. zoffset is out-of-plane."""
    f = frame / (name + ".stl")
    if name in ("lift", "cradle"):
        f = OUT / "tools" / (name + ".stl")
    v = np.fromfile(f, offset=84, dtype=[("n", "<f4", 3), ("xyz", "<f4", (3, 3)), ("a", "<u2")])[
        "xyz"
    ].astype(float)
    if name == "lift":
        x, y, z = v.transpose(2, 0, 1).copy()
        # Inverse of print rotation and centring.
        v = np.stack((x + (39.08 + 54.40) / 2, z - 1.8, -y), axis=2)
    if name == "cradle":
        v[:, :, 1] += (32.75 + min(-31.10, -math.sqrt(32.75**2 - 5**2))) / 2
        v[:, :, 2] += meta["lock"]["shell_floor_z_mm"] - 2.0
    a = math.radians(angle)
    if cam is not None:
        w = np.clip((5.34 - v[:, :, 2]) / 9.14, 0.0, 1.0)
        ds = (0.26 - cam) * w * w * (3.0 - w) * 0.5
        # Only the hook on the sectional cut is shifted. Exclude skin.
        r = v[:, :, 0] * math.cos(a) + v[:, :, 1] * math.sin(a)
        l = -v[:, :, 0] * math.sin(a) + v[:, :, 1] * math.cos(a)
        active = (r > 36.95) & (r < 38.96) & (np.abs(l) < 2.25) & (v[:, :, 2] < 5.34)
        v[:, :, :2] += (ds * active)[:, :, None] * np.array([math.cos(a), math.sin(a)])
    if xy:
        u = v[:, :, [0, 2, 1]]
    else:
        u = v @ np.array(
            [[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]]
        )
    u[:, :, 1] -= zoffset
    sel = u[:, :, 1] < 0
    u = u[sel.any(axis=1) & ~sel.all(axis=1)]
    if not len(u):
        raise ValueError(name)
    b = np.roll(u, 1, axis=1)
    r = (u[:, :, 1] < 0) != (b[:, :, 1] < 0)
    u, b = u[r], b[r]
    pts = (u + (b - u) * (u[:, 1:2] / (u[:, 1:2] - b[:, 1:2])))[:, [0, 2]].reshape(-1, 2, 2)
    x0, y0, x1, y1 = window
    A, B = p(x0, y0)
    C, D = p(x1, y1)
    pts = (pts + move) * [k * S, -k * S] + p(*loc)
    flat = pts.reshape(-1, 4)
    # Horizontal scan lines at pixel centres avoid shared vertex ambiguities.
    lo, hi = flat[:, 1], flat[:, 3]
    mask = Image.new("1", (C - A, D - B))
    pen = ImageDraw.Draw(mask)
    for row in range(B, D):
        q = row + 0.5
        h = flat[(lo > q) != (hi > q)]
        hit = np.sort(h[:, 0] + (q - h[:, 1]) * (h[:, 2] - h[:, 0]) / (h[:, 3] - h[:, 1]))
        if len(hit) % 2:
            raise ValueError(f"unpaired intersection {name} {row}")
        for start, stop in hit.reshape(-1, 2):
            left, right = max(A, round(start)), min(C, round(stop))
            if right > left:
                pen.line((left - A, row - B, right - A - 1, row - B), fill=1)
    if not mask.getbbox():
        raise ValueError(f"{name} empty section")
    paper.paste(c or palette[name], (A, B, C, D), mask)
    return lambda x, z: (loc[0] + k * (x + move[0]), loc[1] - k * (z + move[1]))


def mount():
    start(
        "先对声孔，再对角锁紧",
        "由装配网格剖切。色彩帮助识别零件。底面防掉贴在下方，不承受螺钉预紧力。",
    )
    box(43, 140, 886, 1090)
    box(913, 140, 1757, 1090)
    label(79, 194, "01   从灯面看下架", 29, teal, b=0.5)
    label(848, 195, "USB-C 朝下", 23, muted, "rm")
    x0, y0, k = 460, 584, 8.18
    disk(x0, y0, 40 * k, "#ecf1f4")
    disk(x0, y0, 37 * k, "#dfeeea")
    for x, y in meta["leds"]:
        disk(x0 + x * k, y0 - y * k, 7.5, "#fff7e3", "#ab782c", 1.1)
    for z in (0.63, 1.73):
        section("baffle", 0, (70, 250, 855, 910), (x0, y0), k, xy=True, zoffset=z)
    for i, (x, y) in enumerate(meta["lock"]["foam_centers_mm"]):
        a, c = x0 + x * k, y0 - y * k
        disk(a, c, 14, palette["cushions"], "white", 1.35)
        label(a, c, "ABCD"[i], 16, "white", "mm", 0.25)
    for i, (x, y) in enumerate(meta["holes"]):
        a, c = x0 + x * k, y0 - y * k
        disk(a, c, 16, "#eab75f", ink, 1.0)
        label(a, c, str([1, 3, 2, 4][i]), 18, ink, "mm", 0.4)
    label(x0, y0 - 18, "1 → 2 → 3 → 4", 25, ink, "mm", 0.4)
    label(x0, y0 + 28, "全部起牙后交替收紧", 18, muted, "mm")
    box(x0 - 38, y0 + 35.9 * k, x0 + 38, y0 + 38.7 * k, "#648095", 4)
    label(x0, y0 + 41.5 * k, "USB-C", 17, muted, "mm")
    for deg in meta["lock"]["angles_deg"]:
        a = math.radians(deg)
        line([(x0 + t * k * math.cos(a), y0 - t * k * math.sin(a)) for t in (37.8, 40.1)], sky, 11)
    for deg in meta["lock"]["pry_angles_deg"]:
        a = math.radians(deg)
        xy = lambda t: (x0 + t * k * math.cos(a), y0 - t * k * math.sin(a))
        line([xy(38), xy(41)], hot, 6)
        label(*xy(44), str(int(deg)) + "°", 19, hot, "mm")
    x, y = meta["mic"]
    m = (x0 + x * k, y0 - y * k)
    disk(*m, 28, None, hot, 3)
    line([(m[0] - 21, m[1] + 21), (245, 936), (219, 936)], hot, 2)
    label(209, 937, "声轴 250°", 22, hot, "rm", 0.35)
    label(78, 991, "橙色为起盖浅槽，蓝色为暗扣，紫色 A–D 为软垫座。", 22, ink)
    label(78, 1035, "先把管座对准左下方声孔，目视检查，勿用硬针探孔。", 22, muted)
    label(955, 194, "02   右下安装孔剖面", 29, teal, b=0.5)
    label(1718, 195, "由圆心向外   →", 21, muted, "rm")
    scale = 34.0
    loc = (1284 - scale * 28.50, 517)
    for name in (
        "rear",
        "pcb",
        "baffle",
        "spacers",
        "screws",
        "nuts",
        "retainers",
        "upper",
        "front",
    ):
        pt = section(name, 310, (1106, 247, 1462, 951), loc, scale, zoffset=0.041)
    for pos, x, y, t in [
        ((29.4, 6.52), 1496, 274, "透光上盖"),
        ((28.5, 4.56), 1496, 332, "连续上环"),
        ((28.7, 3.42), 1496, 389, "上隙 ≥ 0.74 *"),
        ((29.9, 1.91), 1496, 448, "高 1.50–1.80"),
        ((30.65, 0.86), 1496, 507, "小耳厚 0.80"),
        ((26.55, 0.25), 1080, 469, "绝缘垫 0.50"),
        ((25.4, -0.8), 1080, 561, "PCB 1.60"),
        ((30.4, -4.62), 1496, 671, "支柱贴板"),
        ((28.65, -5.4), 1080, 700, "头下长 12"),
        ((30, -8.60), 1496, 790, "黄铜螺母"),
        ((28.25, -10.42), 1080, 849, "穿出 1.20"),
        ((31.15, -12.075), 1496, 915, "防掉贴"),
    ]:
        leader(pt(*pos), x, y, t, s=20)
    label(954, 991, "* 仅取最大头高。其余叠差另计，含公差时最小 0.38。", 22)
    label(954, 1035, "六角窝深 4.10，平贴内面距螺尾 1.30。装钉前取下上环。", 22, muted)
    end("mount.png")


def foam():
    start(
        "把预压放在四对平面上",
        "从装配网格取 A 位剖面。粘在上环底面的四片软垫和下架平座配合，避开四枚黄铜螺钉。",
    )
    box(43, 140, 885, 1090)
    box(913, 140, 1757, 1090)
    label(79, 194, "01   软垫座 A · 19.93°", 29, teal, b=0.5)
    label(78, 252, "装好后自然合盖，软垫厚度含单面胶。", 22, muted)
    scale = 74.0
    for name in ("front", "upper", "cushions", "baffle", "pcb"):
        pt = section(
            name, 19.93, (170, 292, 740, 957), (452 - 28.5 * scale, 861), scale, zoffset=0.017
        )
    for pos, x, y, desc in [
        ((28.55, 6.89), 652, 339, "上盖定位槽"),
        ((28.5, 5.24), 648, 447, "上环"),
        ((29.58, 4.23), 687, 536, "上垫台"),
        ((27.33, 3.48), 186, 582, "压至 0.84"),
        ((29.25, 2.16), 692, 684, "下架平座"),
        ((26.06, 1.89), 172, 684, "横梁"),
        ((27.57, 0.27), 672, 848, "板面留空"),
        ((27.55, -0.66), 171, 905, "主板"),
    ]:
        leader(pt(*pos), x, y, desc, s=20)
    label(79, 992, "两侧平台直径 4.20，居中贴直径 3 的软垫。", 22)
    label(79, 1036, "先量 A、B、C、D 四处，不能从螺钉头顶量。", 22, muted)
    label(947, 194, "02   用实测空隙选下架", 29, teal, b=0.5)
    label(947, 252, "压缩率 = (1 - 净空 / 自由厚度) × 100%", 23, ink)
    label(947, 306, "下图采用 1.00 mm 含胶软垫和名义装配高度。", 21, muted)
    left = 1210
    for x, t in [(957, "平座高度修正"), (left, "0%"), (left + 440, "40%")]:
        label(x, 382, t, 19, muted)
    box(left + 125, 412, left + 312.5, 760, "#dff4e9", 1)
    for i, delta in enumerate([-0.2, -0.1, 0.0, 0.1, 0.2]):
        yy = 452 + 67 * i
        q = 16 + 100 * delta
        label(
            963,
            yy,
            "标准下架" if not delta else f"{delta:+.2f} mm",
            23,
            ink if delta else teal,
            b=0.2,
        )
        line([(left, yy), (left + 500, yy)], "#d5e2e5", 2)
        x = left + 12.5 * q
        disk(x, yy, 8.5, teal if 10 <= q <= 25 else hot)
        label(x + 16, yy, ("离座" if q < 0 else f"{q:.0f}%"), 20, teal if 10 <= q <= 25 else hot)
    label(left + 219, 787, "目标 10%–25%", 19, teal, "mm", 0.2)
    label(947, 848, "先印标准件。偏松时升高平座，偏紧时降低。", 23)
    label(947, 905, "全机只选一种下架，四处都须复测。", 23)
    label(947, 976, "压缩比例合格后还要测反力。目标每片 ≤ 14.1 mN，", 21, muted)
    label(947, 1022, "导音管 ≤ 20 mN，并确认合缝、开关和异响。", 21, muted)
    end("pads.png")


def fit(mesh, contact):
    start(
        "暗扣从锁住到脱开",
        "二维线弹性估算。假设弹性模量 1.70 GPa，忽略打印层间弱化、蠕变与摩擦。数值不能用作寿命或拔出力。",
    )
    box(43, 140, 794, 1088)
    label(76, 194, "01   起盖的三个位置", 29, teal, b=0.45)
    label(74, 244, "每一幅都沿 100° 暗扣中心剖切，外侧在右。", 21, muted)
    sample = {i["cover_lift_mm"]: i for i in contact["states"]}
    for i, (h, tag) in enumerate([(0, "锁定"), (0.45, "越过锁肩"), (1.28, "脱开")]):
        a = sample[h]
        x0 = 171 + i * 247
        k = 41
        win = (x0 - 101, 284, x0 + 101, 869)
        origin = (x0 - 38 * k, 560)
        for name in ("rear", "pcb", "front"):
            if name == "front":
                # Deform the seated mesh by the same controlled cam motion
                # used in motion.py.
                section(
                    name, 100, win, origin, k, zoffset=0.003, move=(0, h), cam=a["deflection_mm"]
                )
            else:
                section(name, 100, win, origin, k, zoffset=0.003)
        z = 560 - k * (-4.8 + h)
        x = x0 + k * (38.96 - a["deflection_mm"] - 38.0)
        disk(x, z, 5, hot, "white", 1.3)
        label(x0, 897, tag, 25, ink, "mm", 0.36)
        label(x0, 950, "抬升  %.2f" % h, 21, muted, "mm")
        label(x0, 994, "内收  %.2f" % a["deflection_mm"], 21, hot, "mm")
    label(75, 1050, "初抬 0.17 即达最大内收。抬高 1.28 后仍需直上取盖。", 21, ink)
    box(818, 140, 1757, 1088)
    stats = json.loads((OUT / "spring.json").read_text())
    q = stats["mesh_runs"][-1]
    label(852, 194, "02   最容易受拉的地方在根部", 29, teal, b=0.45)
    label(852, 244, "越峰位置的最大主拉应变，色块取单元平均值。", 21, muted)
    a = np.load(mesh)
    nodes, ele, u, t = [a[k] for k in ("nodes", "elements", "U", "tensile")]
    if len(ele) != q["quads"] or abs(float(a["area"]) - stats["cad_area_mm2"]) > 0.001:
        raise ValueError("FE mesh")
    peak = q["crossing"]["max_root_tensile_strain_pct"]
    palette = np.array(
        [
            [42, 79, 123],
            [35, 142, 157],
            [58, 198, 164],
            [248, 206, 116],
            [233, 121, 55],
            [176, 52, 44],
        ]
    )
    rgb = lambda v: tuple(
        round(np.interp(v, np.linspace(0, 1, len(palette)), k)) for k in palette.T
    )
    color = np.array([rgb(i / 1023) for i in range(1024)])

    def field(poly, values):
        for g, value in zip(np.rint(S * poly).astype(int), values, strict=True):
            fill = tuple(int(x) for x in color[int(min(1023, max(0, value * 100 / 0.70 * 1023)))])
            draw.polygon(list(g.ravel()), fill=fill)

    # Horizontal beam true scale, magnified root in the second view.
    xy = nodes + u
    full = np.stack((906 + 65 * (5.84 - xy[:, 1]), 365 - 65 * (xy[:, 0] - 38.17)), axis=1)
    field(full[ele], t)
    label(910, 456, "固定在上盖", 19, muted)
    label(1653, 456, "卡头向内挠曲", 19, muted, "rm")
    line([(885, 288), (885, 435)], muted, 2.0)
    for y in range(295, 433, 16):
        line([(876, y + 6), (885, y)], muted, 1.0)
    for j in range(360):
        line([(885 + j, 535), (885 + j, 552)], rgb(j / 359), 1.0)
    for j, va in enumerate((0, 0.35, 0.70)):
        label(885 + j * 180, 577, "%g%%" % va, 18, muted, "mm")
    label(1694, 536, f"越峰根部峰值   {peak:.3f}%", 22, hot, "rm", 0.35)
    line([(856, 625), (1715, 625)], rule, 1.5)
    label(861, 672, "模拟工况", 20, muted)
    label(1430, 672, "内收输入", 20, muted, "rm")
    label(1700, 672, "根部最大拉应变", 20, muted, "rm")
    for i, (k, title) in enumerate(
        [
            ("latched", "锁定，贴合斜面"),
            ("entry", "压入上盖"),
            ("tight", "单点偏紧"),
            ("held_070", "偏心敏感性试算"),
            ("held_091", "大偏差敏感性试算"),
        ]
    ):
        y = 726 + i * 58
        label(860, y, title, 23)
        x = next(row[-1] for row in stats["cases"] if row[0] == k)
        label(1430, y, f"{x:.2f}", 22, ink, "rm")
        label(
            1700, y, f"{q[k]['max_root_tensile_strain_pct']:.3f}%", 23, hot if i > 2 else teal, "rm"
        )
    label(859, 1040, "30,576 个四边形单元。大偏差两行仅用于观察趋势。", 21, muted)
    end("fit.png")


def tools():
    start(
        "先托后锁，拆盖时三点同步",
        "工装不留在成品内。示意为名义尺寸的平行操作，未验证人手施力、摩擦、材料强度和单边撬动。",
    )
    box(43, 140, 886, 1090)
    box(913, 140, 1757, 1090)
    label(79, 194, "01   用托具托住四枚螺母", 29, teal, b=0.5)
    label(79, 245, "四枚螺钉起牙时，用托具保持螺母位置。", 21, muted)
    top = (442, 488)
    section("cradle", 0, (107, 275, 820, 692), top, 6.1, xy=True, zoffset=-13.0)
    section("cradle", 0, (107, 275, 820, 692), top, 6.1, c="#af532c", xy=True, zoffset=-10.80)
    leader((554, 355), 685, 333, "托圈朝上")
    leader((444, 673), 688, 660, "缺口对 USB")
    for name in ("rear", "nuts", "screws", "cradle"):
        pt = section(name, 310, (223, 730, 683, 960), (450 - 28.5 * 34, 472), 34, zoffset=0.033)
    leader(pt(26.7, -8.32), 183, 766, "螺母")
    leader(pt(30.25, -10.40), 707, 825, "托高 2.10")
    label(76, 987, "先放螺母，合上托具，握住两件一起翻正再落板。", 22)
    label(76, 1030, "锁好后抽走托具，检查螺尾，贴防掉贴和脚垫。", 22, muted)
    label(950, 194, "02   三片同时起盖", 29, teal, b=0.5)
    label(950, 245, "每个槽配一片。短斜面朝上，平底搭住底座。", 21, muted)
    k = 71
    x0 = 1115 - 40 * k
    for i, (state, qr) in enumerate([(0.0, 0.52), (0.32, 0.0)]):
        y0 = 475 + 314 * i
        for name in ("front", "rear", "lift"):
            pt = section(
                name,
                91 if name != "lift" else 0,
                (980, y0 - 153, 1689, y0 + 139),
                (x0, y0),
                k,
                zoffset=0.052,
                move=(qr, 0) if name == "lift" else (0.0, state) if name == "front" else (0.0, 0.0),
            )
        label(1656, y0 - 119, "接触斜面" if i == 0 else "到达止挡", 21, ink, "rm")
        if not i:
            leader((1124, y0 - 57), 1230, y0 - 119, "浅口高 0.80", ink, 18)
        else:
            leader((1116, y0 - 79), 1220, y0 - 127, "抬起约 0.32", ink, 18)
    label(950, 987, "薄端伸入至多 0.92，三片交替推进，碰到止挡即停。", 22)
    label(950, 1030, "沿轴向继续提盖，遇阻退回，不扭盖、不深撬。", 22, muted)
    end("tools.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path)
    ap.add_argument("mesh", type=Path)
    args = ap.parse_args()
    frame = args.scene
    meta = json.loads((frame / "scene.json").read_text())
    lock = json.loads((OUT / "motion.json").read_text())
    for name, v in lock["scene_hashes"]["vent"].items():
        if sha256((frame / (name + ".stl")).read_bytes()).hexdigest() != v:
            raise ValueError(name)
    PRE.mkdir(exist_ok=True)
    mount()
    foam()
    fit(args.mesh, lock["contact"])
    tools()
