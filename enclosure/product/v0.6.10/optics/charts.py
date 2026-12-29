"""Figures for the print and screen report. Pixel smoothing is for display only."""
from functools import lru_cache
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from report import FRAMES, R, RINGS
from simulate import FULL, N_SCAN

PAPER, INK, TEAL, SUB, RULE = "#f4f7f5", "#102f3c", "#006e68", "#486473", "#b9cdcc"
DARK, MINT, FAINT, PALE = "#0b202c", "#79eddb", "#bad0d5", "#e0f0ec"
WARM, BLUE = "#a23b1b", "#3465a2"
WIDTH = 2080
WEIGHTS = np.exp(-.5*(np.arange(-10, 11)/2.4)**2)
WEIGHTS /= WEIGHTS.sum()


@lru_cache(None)
def font(size, heavy=False, digit=False):
    mac = Path("/System/Library/Fonts")
    cjk = os.getenv("CJK_FONT")
    if not cjk and digit and (mac/"Avenir Next.ttc").is_file():
        return ImageFont.truetype(str(mac/"Avenir Next.ttc"), size, index=2 if heavy else 5)
    if not cjk and (mac/"Hiragino Sans GB.ttc").is_file():
        return ImageFont.truetype(str(mac/"Hiragino Sans GB.ttc"), size, index=2 if heavy else 0)
    for path in [cjk, "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "C:/Windows/Fonts/msyh.ttc"]:
        if path and Path(path).is_file():
            return ImageFont.truetype(path, size)
    raise ValueError("Set CJK_FONT to a Chinese TrueType font")


def text(g, x, y, msg, size, color=INK, *, align="l", bold=False, num=False):
    g.text((x, y), msg, fill=color, anchor=align+"m", font=font(size, bold, num))


def heading(height, title, context, dark=False):
    fg, tint, muted = ("white", MINT, FAINT) if dark else (INK, TEAL, SUB)
    page = Image.new("RGB", (WIDTH, height), DARK if dark else PAPER)
    g = ImageDraw.Draw(page)
    text(g, 72, 66, "Light Ring  v0.6.10", 34, tint, bold=True, num=True)
    text(g, 407, 66, "光学仿真", 30, tint)
    text(g, 70, 154, title, 59, fg, bold=True)
    text(g, WIDTH-72, 153, context, 31, muted, align="r")
    g.line((72, 228, WIDTH-72, 228), fill="#34505a" if dark else RULE, width=2)
    return page, g


def project(cone, rgb, n):
    # 0.60 mm Gaussian, symmetric boundary. Same response for all wavelengths.
    raw = np.einsum("ic,ijk->jkc", rgb.astype(float), cone)/n
    for axis in (0, 1):
        inp = np.pad(raw, [(10, 10) if k == axis else (0, 0) for k in range(3)], mode="symmetric")
        raw = np.apply_along_axis(lambda v: np.convolve(v, WEIGHTS, "valid"), axis, inp)
    value = np.maximum(0, -np.expm1(-235*raw)-.002)
    rgb = np.where(value <= .0031308, 12.92*value, 1.055*value**(1/2.4)-.055)
    rgb *= np.clip((42-R)*4+.5, 0, 1)[:, :, None]
    return Image.fromarray(np.uint8(np.rint(rgb*255)))


def face(page, image, x, y, size):
    r = size//2
    mask = Image.new("L", (size, size))
    ImageDraw.Draw(mask).ellipse((0, 0, size-1, size-1), fill=255)
    page.paste(image.resize(mask.size, Image.Resampling.LANCZOS), (x-r, y-r), mask)
    g = ImageDraw.Draw(page)
    g.ellipse((x-r-3, y-r-3, x+r+2, y+r+2), outline="#52717d", width=2)
    g.rounded_rectangle((x-19, y+r+9, x+19, y+r+14), 3, fill="#84a2ae")


def effects(d, out):
    page, g = heading(978, "扩散参考下的四种灯效", "固定曝光      法线 30° 内      USB-C 朝下", True)
    labels = ("中亮彩虹", "三色分圈", "中圈白光", "单灯检测")
    sub = ("固件第 1 秒", "对照输入", "校准显示", "D137 绿光")
    for k, name in enumerate(FRAMES):
        x = 308 + 488*k
        img = project(d["cone"], d["frames"][name], FULL["nominal"][1])
        face(page, img, x, 509, 424)
        text(g, x, 816, labels[k], 42, "white", bold=True, align="m")
        text(g, x, 884, sub[k], 30, FAINT, align="m")
    page.save(out/"effects.png")


def transfer(d, out):
    page, g = heading(1394, "单圈点亮后，光落在哪里", "扩散参考　每行以该圈的正面出光为 100%")
    xs = (168, 435, 778, 1121, 1464, 1832)
    for x, label in zip(xs, ("光源", "外圈", "中圈", "内圈", "中心按键", "相邻圈合计")):
        text(g, x, 302, label, 32, SUB, align="m")
    for j, (row, title) in enumerate(zip(d["transfer"][:3], ("外圈", "中圈", "内圈"))):
        y = 394+109*j
        text(g, xs[0], y, title, 35, INK, bold=True, align="m")
        for i, val in enumerate(row[4:9]):
            x = xs[i+1]
            same, near = i == j, abs(i-j) == 1 and i < 3
            if i < 4:
                color = TEAL if same else PALE if near else "#eaf0f0"
                g.rounded_rectangle((x-164, y-47, x+164, y+47), 10, fill=color)
            ink = "white" if same else WARM if i == 4 else TEAL if near else SUB
            value = f"{val:.2f}%" if val >= .005 else "<0.01%"
            text(g, x, y, value, 43 if i == 4 else 39, ink, align="m", bold=same or i == 4, num=True)
    g.line((72, 716, WIDTH-72, 716), fill=RULE, width=2)
    text(g, 72, 788, "外圈亮带的周向起伏", 43, INK, bold=True)
    for x, title, color in ((1160, "主带   R32.5–35.5", TEAL), (1622, "内缘   R30–32", WARM)):
        g.line((x, 788, x+62, 788), fill=color, width=7)
        text(g, x+84, 788, title, 31, color)
    xx = lambda a: 207+1740*a/360
    yy = lambda value: 1232-(value-70)*6.9
    for pct in (80, 90, 100, 110, 120):
        y = yy(pct)
        g.line((xx(0), y, xx(360), y), fill="#779898" if pct == 100 else RULE, width=3 if pct == 100 else 1)
        text(g, 176, y, f"{pct}%", 27, SUB, align="r", num=True)
    for a in range(0, 361, 45):
        text(g, xx(a), 1256, f"{a}°", 27, SUB, align="m", num=True)
    for label, color in (("edge", WARM), ("outer", TEAL)):
        values = d["profiles"]["nominal", label][:, 3]
        pts = [(xx(5*k), yy(pct)) for k, pct in enumerate(np.r_[values, values[0]])]
        g.line(pts, fill=color, width=6, joint="curve")
    edge = d["profiles"]["nominal", "edge"][:, 3]
    for a, label, dx in ((250, "导音管", -27), (270, "USB-C", 27)):
        x, y = xx(a), yy(edge[a//5])
        g.ellipse((x-10, y-10, x+10, y+10), fill=WARM)
        text(g, x+dx, y+8 if dx < 0 else y-17,
             f"{label}  {a}°    {edge[a//5]:.1f}%", 29, WARM, align="r" if dx < 0 else "l", bold=True)
    text(g, 72, 1331, "每 5° 统计一次，按窗口面积校正。100% 为该带全周平均亮度。右侧为 0°，逆时针为正。", 29, SUB)
    page.save(out/"transfer.png")


def materials(d, out):
    page, g = heading(1414, "透光率接近，串光仍会不同", "三种材料假设      三色分圈      固定曝光", True)
    cols = (("nominal", "扩散参考"), ("pass_a", "高透 A"), ("pass_b", "高透 B"))
    rows = (("1.50 mm 平片总透射", "total"), ("平片未散射直通", "direct"),
            ("整机正面出光率", "front_pct"), ("中圈入相邻圈", "middle_adjacent_pct"))
    for j, (label, _) in enumerate(rows):
        y = 848+103*j
        g.line((72, y-50, WIDTH-72, y-50), fill="#34505a", width=2)
        text(g, 75, y, label, 34, FAINT)
    for j, (k, name) in enumerate(cols):
        cx = 765+466*j
        text(g, cx, 311, name, 40, "white", bold=True, align="m")
        weights = np.array([d["frames"]["bands"][s.start] for s in RINGS])
        img = project(d["maps"][k][:, 1], weights, N_SCAN if k != "nominal" else FULL[k][1])
        face(page, img, cx, 555, 362)
        for i, (_, key) in enumerate(rows):
            y = 848+i*103
            slab = d["coupons"][k, 1.5]
            if key == "total":
                value = slab[-2]
            elif key == "direct":
                value = 100*slab[5]/slab[0]
            else:
                value = d["summary"][k][key]
            text(g, cx, y, f"{value:.2f}%", 44, MINT if i == 3 else "white",
                 align="m", bold=True, num=True)
    g.line((72, 1216, WIDTH-72, 1216), fill="#34505a", width=2)
    text(g, 72, 1288, "平片按法向入射计算。整机出光按 76 颗灯等量发光计算，串光按单独点亮中圈时的正面出光计算。", 28, FAINT)
    text(g, 72, 1350, "嘉立创未说明宣传透光率对应的厚度和配光。A、B 仅为高透试算，三组都需要同批试片标定。", 28, FAINT)
    page.save(out/"materials.png")


def tolerance(d, out):
    page, g = heading(1456, "尺寸偏差如何改变中圈串光", "SLA 单项扰动      其余条件固定")
    text(g, 73, 304, "变化尺寸", 35, INK, bold=True)
    text(g, 610, 304, "扩散参考", 35, TEAL, bold=True)
    text(g, 1357, 304, "高透 B", 35, BLUE, bold=True)
    rows = (("上盖主厚", "1.50", ("cover_thin", "cover_thick")),
            ("内环槽深", "0.70", ("groove_shallow", "groove_deep")),
            ("内壁顶面 Z", "6.22", ("wall_low", "wall_high")),
            ("内壁厚度", "1.00", ("wall_thin", "wall_thick")))
    for i, (name, center, _) in enumerate(rows):
        y = 496+190*i
        g.line((72, y-96, WIDTH-72, y-96), fill=RULE, width=2)
        text(g, 76, y-27, name, 35, INK, bold=True)
        text(g, 76, y+31, f"名义 {center} mm", 28, SUB)
        for j, sign in enumerate(("−", "+")):
            text(g, 525, y+72*j-36, f"{sign}0.20 mm", 29, SUB, align="r", num=True)
    for q, (prefix, case, color) in enumerate((("", "nominal", TEAL), ("pass_b_", "pass_b", BLUE))):
        left = 612+q*747
        x = lambda v: left+v*48
        center = d["summary"][case]["middle_adjacent_pct"]
        text(g, left+625, 304, f"名义 {center:.2f}%", 31, color, align="r")
        for pct in (0, 2, 4, 6, 8, 10):
            text(g, x(pct), 365, f"{pct}%", 25, SUB, align="m", num=True)
        for i, (_, _, group) in enumerate(rows):
            y = 496+i*190
            g.line((x(center), y-81, x(center), y+81), fill=color, width=2)
            for j, test in enumerate(group):
                val = d["summary"][prefix+test]["middle_adjacent_pct"]
                cy = y+72*j-36
                g.line((x(0), cy, x(10), cy), fill="#d8e4e3", width=8)
                g.line((x(0), cy, x(val), cy), fill=color, width=8)
                g.ellipse((x(val)-11, cy-11, x(val)+11, cy+11), fill=color)
                text(g, left+625, cy, f"{val:.2f}%", 34, color, align="r", bold=True, num=True)
    g.line((72, 1171, WIDTH-72, 1171), fill=RULE, width=2)
    text(g, 72, 1240, "竖线为各材料假设的名义值。中圈串光取其正面出光落入内、外两圈的比例。Z 以主板灯面为零。", 29, SUB)
    text(g, 72, 1318, "上盖偏薄或内环槽偏深 0.20 mm 时，槽底只余 0.60 mm，低于 0.80 mm 的局部薄壁要求。", 31, WARM, bold=True)
    text(g, 72, 1390, "偏差幅度取自嘉立创 100 mm 内树脂一般公差，仅用于识别敏感尺寸，不表示验收限或良率。", 29, SUB)
    page.save(out/"tolerance.png")


def charts(d, out):
    out.mkdir(exist_ok=True, parents=True)
    effects(d, out)
    transfer(d, out)
    materials(d, out)
    tolerance(d, out)
