"""仅重绘两张图并校核随文 CSV。依赖 Pillow 和中文字体，非温度求解器。"""

import csv
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONT = os.getenv("CJK_FONT", "Hiragino Sans GB.ttc")
S = 2
FORE = "#f0f5fc"
MUTED = "#afc2d4"
TEAL = "#68e1da"
GOLD = "#ffcc80"
BG = "#0b1927"
GRID = "#30475d"
W = 1680
H = 940


def rows(k):
    with (ROOT / "data" / (k + ".csv")).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def length(v):
    return int(round(v * S))


@lru_cache(None)
def font(n, bold):
    return ImageFont.truetype(
        FONT,
        length(n),
        index=2 if bold and FONT.endswith("Hiragino Sans GB.ttc") else 0,
    )


def label(x, y, msg, size=26, color=FORE, heavy=False, anchor="lm"):
    line = font(size, heavy)
    pos = (length(x), length(y))
    pad = int(heavy and not FONT.endswith("Hiragino Sans GB.ttc"))
    box = draw.textbbox(pos, msg, font=line, anchor=anchor, stroke_width=pad)
    assert 0 <= box[0] and box[2] < W * S and 0 < box[1] and box[3] < H * S, (msg, box)
    draw.text(pos, msg, font=line, anchor=anchor, fill=color, stroke_width=pad)


def rule(x1, y1, x2, y2, color=GRID, width=2):
    draw.line(list(map(length, (x1, y1, x2, y2))), fill=color, width=length(width))


def dot(x, y, r, shade):
    draw.ellipse(list(map(length, (x - r, y - r, x + r, y + r))), fill=shade)


def frame(title, sub):
    global im, draw
    im = Image.new("RGB", (W * S, H * S), BG)
    draw = ImageDraw.Draw(im)
    label(60, 50, "LIGHT RING     /     热仿真     /     PCB  v0.6.2", 23, TEAL, True)
    label(
        1620,
        50,
        "直径 80 mm  PETG 旧壳     ·     计算结果，未经实测",
        23,
        MUTED,
        False,
        "rm",
    )
    label(57, 121, title, 50, FORE, True)
    label(60, 188, sub, 28, MUTED)
    rule(60, 233, 1620, 233)


def save(name):
    im.resize((W, H), Image.Resampling.LANCZOS).save(
        ROOT / (name + ".png"), optimize=True
    )


def tint(temp):
    colors = ["234483", "197eac", "02b7b4", "78d78c", "ffe067", "ff8e36", "de4550"]
    t = max(0, min(5.9999, (temp - 24) / 4))
    i = int(t)
    a = bytes.fromhex(colors[i])
    b = bytes.fromhex(colors[i + 1])
    return tuple(round(u + (v - u) * (t - i)) for u, v in zip(a, b))


def heat():
    frame(
        "中亮和充电，主板哪里最热？",
        "25 ℃ 环境  ·  L4 背面铜层  ·  从灯面看，USB-C 朝下  ·  白圈标出该时刻最热的网格",
    )
    data = rows("maps")
    assert len(data) == 4400
    for j, (key, title, tip) in enumerate(
        [
            ("medium_300", "电池中亮   /   5 分钟", "medium"),
            ("medium_1800", "电池中亮   /   30 分钟", "medium"),
            ("usb_120", "边充边亮   /   2 分钟", "usb"),
        ]
    ):
        cx = 305 + j * 535
        cy = 515
        label(cx, 284, title, 32, FORE, True, "mm")
        for row in data:
            x, y = float(row["x_mm"]), float(row["y_mm"])
            dx, dy = length(cx + (x - 0.5) * 5), length(cy - (y + 0.5) * 5)
            draw.rectangle(
                (dx, dy, dx + 5 * S - 1, dy + 5 * S - 1), fill=tint(int(row[key]) / 100)
            )
        peak = max(data, key=lambda r: int(r[key]))
        dx = cx + float(peak["x_mm"]) * 5
        dy = cy - float(peak["y_mm"]) * 5
        dot(dx, dy, 12, BG)
        dot(dx, dy, 10, "white")
        dot(dx, dy, 6, BG)
        dot(dx, dy, 3.5, tint(int(peak[key]) / 100))
        sec = key.split("_")[-1]
        st = hist[tip, sec]
        assert abs(int(peak[key]) / 100 - float(st["L4_C"])) < 0.0051
        label(cx, 750, f"{float(st['L4_C']):.1f} ℃", 46, FORE, True, "mm")
        label(cx, 807, f"电芯局部  {float(st['cell_C']):.1f} ℃", 27, MUTED, False, "mm")
    for px in range(length(1110)):
        draw.line(
            (length(273) + px, length(861), length(273) + px, length(875)),
            fill=tint(24 + 24 * px / length(1110)),
        )
    for n in range(7):
        label(273 + 1110 * n / 6, 903, str(24 + n * 4), 23, MUTED, False, "mm")
    label(1430, 870, "℃", 25, MUTED)
    save("thermal")


def timeline():
    frame(
        "睡眠后，电芯还会继续升温",
        "25 ℃ 环境  ·  电池中亮  ·  电芯三层中最热的一格  ·  右图按持续交互 30 分钟累计",
    )
    label(60, 297, "电芯局部温度    /    ℃", 30, FORE, True)
    label(1010, 297, "整机产生的热量去了哪里？", 30, FORE, True)

    def x(t):
        return 120 + t / 1800 * 776

    def y(v):
        return 732 - (v - 25) * 22

    for deg in (25, 30, 35, 40):
        rule(120, y(deg), 896, y(deg))
        label(91, y(deg), str(deg), 23, MUTED, False, "rm")
    for m in range(0, 31, 5):
        label(x(m * 60), 772, str(m), 23, MUTED, False, "mm")
    for t in range(374, 726, 15):
        rule(x(300), t, x(300), t + 7, MUTED, 2)
    label(x(300) + 20, 366, "静置 5 分钟后休眠", 23, TEAL)
    for k, col in (("idle", TEAL), ("medium", GOLD)):
        pts = [(120, 732)] + [
            (x(float(t)), y(float(v["cell_C"]))) for (c, t), v in hist.items() if c == k
        ]
        draw.line(
            [(length(a), length(b)) for a, b in pts],
            fill=col,
            width=length(5),
            joint="curve",
        )
        m = summary[k]
        dot(x(float(m["cell_peak_s"])), y(float(m["cell_max_C"])), 8, col)
    high = float(summary["medium"]["cell_max_C"])
    peak = float(summary["idle"]["cell_max_C"])
    when = int(summary["idle"]["cell_peak_s"])
    assert hist["idle", "300"]["level"] == "off"
    label(881, 369, f"{high:.1f} ℃", 30, GOLD, True, "rm")
    label(417, 565, f"峰值 {peak:.1f} ℃", 29, TEAL, True)
    rule(400, 582, x(when) + 8, y(peak) - 10, TEAL)
    label(417, 604, f"休眠后第 {when - 300} 秒", 23, MUTED)
    label(896, 843, "时间  /  分钟", 23, MUTED, False, "rm")
    for i, (name, col) in enumerate([("持续交互", GOLD), ("静置", TEAL)]):
        a = 70 + 218 * i
        rule(a, 845, a + 41, 845, col, 5)
        label(a + 58, 845, name, 25)
    rule(960, 283, 960, 868)
    q = energy["medium"]
    total = float(q["heat_J"])
    label(1010, 375, f"{total:,.0f} J", 51, GOLD, True)
    label(
        1607,
        381,
        f"平均发热 {total / float(q['duration_s']):.3f} W",
        25,
        MUTED,
        False,
        "rm",
    )
    for i, (name, key) in enumerate(
        [
            ("前盖散出", "loss_front_J"),
            ("后盖散出", "loss_rear_J"),
            ("外周散出", "loss_rim_J"),
            ("机内储热增加", "stored_J"),
        ]
    ):
        v = float(q[key])
        b = 457 + 91 * i
        label(1010, b, name, 25)
        label(1604, b, f"{v:.1f} J    {v / total * 100:.1f}%", 25, FORE, True, "rm")
        rule(1011, b + 33, 1605, b + 33, GRID, 12)
        rule(1011, b + 33, 1011 + 594 * v / total, b + 33, TEAL if i < 3 else GOLD, 12)
    label(
        1010,
        845,
        f"电芯储热 {float(q['cell_stored_J']):.0f} J 已包含在机内储热中。",
        24,
        MUTED,
    )
    save("balance")


summary = {v["id"]: v for v in rows("summary")}
hist = {(v["id"], v["t_s"]): v for v in rows("history")}
energy = {v["id"]: v for v in rows("heat_paths")}
if __name__ == "__main__":
    for k, a in energy.items():

        def val(n):
            return float(a[n + "_J"])

        assert (
            abs(
                val("heat")
                - sum(val(z) for z in ("loss_front", "loss_rear", "loss_rim", "stored"))
            )
            < 0.001
        )
        assert (
            abs(
                val("cell_stored")
                - val("cell")
                - val("cell_from_pcb")
                - val("cell_from_pcm")
                - val("cell_from_probes")
                + val("cell_to_rear")
            )
            < 0.001
        )
    for item in rows("sources"):
        generated = float(item["heat_mW"])
        components = sum(
            float(v) for k, v in item.items() if k not in ("id", "heat_mW")
        )
        assert abs(generated - components) < 1e-4
        assert abs(generated - float(summary[item["id"]]["mean_heat_W"]) * 1000) < 1e-4
    assert len(energy) == 17
    heat()
    timeline()
