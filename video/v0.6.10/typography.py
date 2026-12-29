"""Camera-tracked typography. Coordinates use a 1920 × 1080 design space."""

from functools import lru_cache
import glob
from math import sin, cos, pi, radians
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from direction import clamp, ease, polar

WHITE = "F8FAFF"
TEXT = "D3DFEB"
DARK = "0A1424"
AQUA = "78EDDB"
ICE = "96DEFF"
GOLD = "FFD28A"
ORANGE = "FF9F81"
LILAC = "CEACFF"
FONTS = Path("/System/Library/Fonts")


def find_sc():
    for path in (
        str(FONTS / "PingFang.ttc"),
        *glob.glob("/System/Library/AssetsV2/*Font*/*/AssetData/PingFang.ttc"),
    ):
        if Path(path).is_file():
            return path
    return str(FONTS / "Hiragino Sans GB.ttc")


SC = find_sc()


@lru_cache(maxsize=128)
def font(face, px):
    if face in ("normal", "medium", "bold", "light"):
        if "PingFang" in SC:
            weight = {"normal": "Regular", "medium": "Medium", "bold": "Semibold", "light": "Light"}[face]
            for n in range(32):
                f = ImageFont.truetype(SC, px, index=n)
                if f.getname() == ("PingFang SC", weight):
                    return f
            raise ValueError(face)
        return ImageFont.truetype(SC, px, index=2 if face == "bold" else 0)
    file, index = {
        "logo": ("Avenir Next.ttc", 0),
        "latin": ("Avenir Next.ttc", 2),
        "small": ("Avenir Next.ttc", 5),
        "book": ("Avenir Next.ttc", 7),
        "number": ("HelveticaNeue.ttc", 1),
        "thin": ("HelveticaNeue.ttc", 7),
        "fig": ("Avenir Next.ttc", 0),
    }[face]
    return ImageFont.truetype(str(FONTS / file), px, index=index)


@lru_cache(maxsize=512)
def rgb(h):
    return tuple(bytes.fromhex(h.strip("#")))


def color(h, a=1.0):
    return (*rgb(h), int(round(clamp(a) * 255)))


def envelope(t, t0, t1, f=0.28, end=0.20):
    return ease(t, t0, t0 + f) * (1.0 - ease(t, t1 - end, t1))


def out(u):
    return 1.0 - (1.0 - clamp(u)) ** 3


@lru_cache(maxsize=450)
def glyphs(msg, face, px, gap):
    f = font(face, px)
    positions = [0]
    if gap:
        for ch in msg:
            positions.append(positions[-1] + f.getlength(ch) + gap)
        w = int(positions[-1] - gap + 0.999)
    else:
        w = int(f.getlength(msg) + 0.999)
    x0, y0, x1, y1 = f.getbbox(msg)
    im = Image.new("L", (max(w, x1) - min(x0, 0) + 2, y1 - y0 + 2))
    draw = ImageDraw.Draw(im)
    if gap:
        for x, ch in zip(positions, msg):
            draw.text((round(x) - min(x0, 0) + 1, 1 - y0), ch, font=f, fill=255)
    else:
        draw.text((1 - min(x0, 0), 1 - y0), msg, font=f, fill=255)
    box = im.getbbox()
    return im.crop(box) if box else im


@lru_cache(maxsize=8)
def shade_map(w, h, side, density):
    x = np.linspace(0, 1, w)
    if side == "left":
        p = np.clip((0.46 - x) / 0.27, 0, 1)
    elif side == "mild":
        p = np.clip((0.47 - x) / 0.25, 0, 1)
    elif side == "bottom":
        p = np.clip((np.linspace(0, 1, h) - 0.64) / 0.34, 0, 1)
    y = (p * p * (3.0 - 2.0 * p) * 255 * density).astype(np.uint8)
    return Image.fromarray(y.reshape((-1, 1) if side == "bottom" else (1, -1))).resize((w, h))


class Titles:
    def __init__(self, source, s, ref=1920):
        self.im = Image.new("RGBA", source.size)
        self.d = ImageDraw.Draw(self.im)
        self.s = s
        self.mul = source.width / ref
        self.w = ref
        self.h = source.height / self.mul
        self.source = source
        self.t = s.camera.seconds
        self.boxes = []

    def finish(self):
        return Image.alpha_composite(self.source, self.im)

    def shade(self, side="left", amount=0.84):
        m = shade_map(*self.source.size, side, amount)
        self.source.paste((5, 11, 22, 255), (0, 0, *self.source.size), m)

    def xy(self, p):
        return tuple(round(u * self.mul) for u in p)

    def project(self, name, pt=None):
        return tuple(self.s.project(name, pt) / self.mul)

    def type(self, x, y, msg, px, h=WHITE, a=1.0, face="medium", gap=0, anchor="l"):
        if a < 0.002:
            return 0
        z = self.mul
        mask = glyphs(str(msg), face, round(px * z), round(gap * z, 2))
        w, b = mask.size
        xo = round(x * z - {"c": 0.5, "r": 1.0, "l": 0.0}[anchor] * w)
        yo = round(y * z - b * 0.5)
        self.boxes.append((msg, xo / z, yo / z, (xo + w) / z, (yo + b) / z))
        # A straight-alpha mask avoids premultiplication halos on the final H.264.
        patch = Image.new("RGBA", mask.size, color(h))
        patch.putalpha(mask if a >= 1 else mask.point(lambda v: v * clamp(a)))
        self.im.alpha_composite(patch, dest=(xo, yo))
        return w / z

    def stroke(self, coords, h, a=1.0, thick=1.7):
        if a <= 0.001:
            return
        self.d.line(
            [self.xy(p) for p in coords],
            fill=color(h, a),
            width=max(1, round(thick * self.mul)),
            joint="curve",
        )

    def circle(self, x, y, r, h, a=1.0, thick=0.0):
        if a <= 0.001 or r <= 0.01:
            return
        box = self.xy((x - r, y - r)) + self.xy((x + r, y + r))
        if thick:
            self.d.ellipse(box, outline=color(h, a), width=max(1, round(thick * self.mul)))
        else:
            self.d.ellipse(box, fill=color(h, a))

    def arc(self, x, y, r, t0, t1, h, a=1, thick=2):
        if a <= 0.001 or r <= 0.01 or t0 >= t1:
            return
        box = self.xy((x - r, y - r)) + self.xy((x + r, y + r))
        self.d.arc(box, t0, t1, fill=color(h, a), width=max(1, round(thick * self.mul)))
        for deg in (t0, t1):
            u = radians(deg)
            self.circle(
                x + (r - 0.49 * thick) * cos(u), y + (r - 0.49 * thick) * sin(u), 0.499 * thick, h, a
            )

    def logo(self, x, y, r, a=1.0, spin=0.0):
        for j, (h, ang) in enumerate(((AQUA, -56), ("8EB6FF", 76), ("FF97B8", 186))):
            offset = ang + (1 if j % 2 else -1) * spin
            self.arc(x, y, r * (1.0 - 0.281 * j), offset, offset + 283 - 20 * j, h, a, r * 0.154)

    def name(self, x, y, r, a=1.0):
        self.logo(x + r, y, r, a)
        self.type(x + r * 2.61, y + 1, "Light Ring", r * 1.48, WHITE, a, "logo", -0.036 * r)

    def tag(self, x, y, msg, h, a):
        self.stroke([(x, y), (x + 43, y)], h, a, 3.0)
        self.type(x + 62, y, msg, 25, h, a, "latin", 3.0)

    def block(self, t0, t1, eyebrow, title, line, h=AQUA, x=137, y=493, size=81, detail="", delay=0.0):
        t = self.t
        u = out((t - t0 - delay) / 0.52)
        a = envelope(t, t0 + delay, t1, 0.25, 0.18)
        b = envelope(t, t0 + delay + 0.105, t1, 0.27, 0.21)
        if a == 0:
            return
        self.tag(x + 4, y - 111 + 14 * (1.0 - u), eyebrow, h, a)
        self.type(x, y + 30 * (1.0 - u), title, size, WHITE, a, "bold", -1.0)
        self.type(x + 1, y + 113 + 28 * (1.0 - u), line, 36, TEXT, b, "normal", 0.8)
        if detail:
            self.type(x + 1, y + 177 + 28 * (1.0 - u), detail, 28, h, b, "medium", 0.5)

    def hero(self, begin, end, final=False, still=False):
        t = self.t
        a = envelope(t, begin + 0.05, end, 0.45, 0.29)
        b = envelope(t, begin + 0.34, end, 0.53, 0.34)
        d = out((t - begin) / 0.85)
        if still:
            a = b = d = 1.0
        if final:
            a *= self.s.camera.fade
            b *= self.s.camera.fade
        y = 500 + 25 * (1 - d)
        x = 133.0
        self.logo(x + 32, y - 119, 32, a, 95 * (1.0 - d) + 9 * (t - begin))
        self.type(x + 94, y - 118, "掌上互动光环", 27, ICE, a, "medium", 3.1)
        self.type(x, y + 7, "Light Ring", 121, WHITE, a, "logo", -4.05)
        line = "拿起来，玩点光。" if final else "三圈光，五种玩法"
        self.type(x + 3, y + 150, line, 46, WHITE, b, "normal", 2.3)
        self.type(x + 4, 928, "v0.6.10    /    Ø84 mm", 25, ICE, b, "latin", 0.6)
        self.stroke([(428, 929), (466, 929)], TEXT, b * 0.8, 1.55)
        self.type(494, 928, "结构渲染与灯效仿真", 25, TEXT, b, "normal", 0.6)

    def leader(self, name, point, text, x, y, a, h=AQUA, sz=27):
        if a <= 0.001:
            return
        u, v = self.project(name, point)
        delta = 1.0 if v > y else -1.0
        end = y + delta * 34.0
        elbow = v + delta * min(-25.0, -abs(v - end) * 0.38)
        # Thin two-bend leaders follow the actual moving parts.
        path = [(u, v), (u, elbow), (x, elbow + (end - elbow) * 0.58), (x, end)]
        self.stroke(path, DARK, a * 0.76, 3.5)
        self.stroke(path, h, 0.78 * a, 1.62)
        self.circle(u, v, 6.0, DARK, a * 0.80)
        self.circle(u, v, 4.25, h, a)
        self.circle(x, end, 2.1, h, a)
        self.type(x, y + delta * (1.0 - a) * 10, text, sz, WHITE, a, "medium", 0.25, "c")

    def exploded(self, still=False):
        z = self.t
        a = 1 if still else envelope(z, 9.45, 13.78, 0.34, 0.38)
        if not a:
            return
        self.name(101, 91, 24, a)
        self.type(1812, 91, "v0.6.10   /   Ø84 mm   /   封闭底座分解示意", 27, ICE, a, "medium", 0.8, "r")
        top = 226
        bottom = 861
        labels = [
            ("front", polar(34, 10, 7.34), "三点暗扣上盖", 189, top, ICE),
            ("upper", polar(28.5, 47, 6.49), "隔光上环", 445, top, ICE),
            ("baffle", polar(28.5, 29, 3.35), "四耳下架", 724, top, ICE),
            ("cushions", (*self.s.data["lock"]["foam_centers_mm"][3], 2.69), "四片软垫", 580, top, GOLD),
            ("insulator", (20, 11, -2.25), "603450 参考电池", 1135, top, ICE),
            ("foot_1", (28, 16, -12.45), "低脚垫", 1758, top, ICE),
            ("edge_4", polar(37.98, 332, -1.3), "绝缘导热件", 949, top, AQUA),
            ("button", (-4, -1, 8.33), "透光键帽", 274, bottom, ICE),
            ("screws", (-18.32, -21.83, 2.45), "M2×12 黄铜螺钉", 627, bottom, GOLD),
            ("pcb", polar(35.6, 195, 0.0), "四层主板", 939, bottom, AQUA),
            ("rear", polar(41.4, 191, -1.0), "封闭底座", 1316, bottom, ICE),
        ]
        if still:
            labels.extend(
                [
                    ("tube", (-9.7476, -26.781, 3.05), "导音管", 427, bottom, ICE),
                    ("nuts", (18.32, 21.83, -8.43), "底装六角螺母", 1497, top, GOLD),
                    ("retainers", (-18.3194, 21.8323, -12.0), "防掉贴", 1612, bottom, ICE),
                ]
            )
        for k, (name, pt, text, x, y, h) in enumerate(labels):
            opacity = 1.0 if still else envelope(z, 10.13 + x * 0.00045, 13.60, 0.33, 0.32)
            self.leader(name, pt, text, x, y, opacity, h, 27 if not still else 25)
        self.type(104, 1001, "各层间距已拉开，实际装配请参阅结构说明", 25, TEXT, a, "normal", .45)
        self.type(1811, 1001, "外径 84 mm     /     含键帽与脚垫高 20.84 mm", 25, ICE, a, "medium", .25, "r")

    def osc(self, x, y, t, h, a):
        # The small plot in the margin shows one second of the mix envelope.
        levels = self.s.amplitude
        n = 53
        for j in range(n):
            u = j / (n - 1.0)
            level = levels[min(len(levels) - 1, max(0, round(t * 50) - n + j))]
            leng = (0.12 + min(level, 1.15) * 0.88) * (0.17 + 0.84 * sin(pi * u) ** 1.14)
            r = 2.15 + 29 * leng
            self.stroke([(x + 7 * j, y - r), (x + 7 * j, y + r)], h, a * (0.32 + 0.57 * u), 3.0)
            self.circle(x + 7 * j, y - r, 1.4, h, a * (0.32 + 0.57 * u))
            self.circle(x + 7 * j, y + r, 1.4, h, a * (0.32 + 0.57 * u))


    def hardware(self):
        t = self.t
        if t < 8:
            self.shade("bottom", 0.70)
            if t < 7:
                a = envelope(t, 6, 7, 0.14, 0.12)
                self.type(134, 910, "USB-C", 54, WHITE, a, "latin", 0.25)
            else:
                a = envelope(t, 7, 8, 0.14, 0.12)
                self.type(134, 903, "中心键", 50, WHITE, a, "bold")
                self.type(341, 906, "单击换玩法，双击调亮度", 36, WHITE, a, "medium", .5)
        elif t < 16:
            a = envelope(t, 14, 16, .22, .20)
            x = 134
            self.tag(x, 334, "RGB LED", AQUA, a)
            self.type(x - 5, 510 + 25 * (1 - a), "76", 212, WHITE, a, "fig", -10.0)
            self.type(x + 259, 558 + 25 * (1 - a), "颗灯珠", 52, WHITE, a, "bold")
            self.type(x, 702, "外圈 36    中圈 24    内圈 16", 36, TEXT, a, "medium")
        elif t < 18:
            self.block(16, 18, "PCB   /   4 LAYERS", "四段绝缘导热件", "沿板边连接主板与侧壁", AQUA, size=72)
            self.pads(t, 16.33, 18)
        else:
            self.block(18, 20, "ENCLOSURE", "封闭底座", "四枚低脚垫，离桌 0.5 mm", ICE, size=86)
            # Follow each foot in the plane of its underside, distinct from the retaining films.
            for i, (x, y) in enumerate(self.s.data["feet"]):
                a = envelope(t, 18.18 + .08 * i, 19.91, .28, .25)
                if a > 0:
                    path = []
                    for angle in range(0, 361, 6):
                        r = 4.68 + .61 * (1.0 - a)
                        path.append(self.project(f"foot_{i+1}", (x + r*cos(radians(angle)),
                                                                 y + r*sin(radians(angle)), -12.5)))
                    self.stroke(path, ICE, a * .81, 1.72)

    def pads(self, t, start, end):
        for i, pair in enumerate(self.s.data["edge_angles_deg"]):
            a = envelope(t, start + i * 0.085, end, .25, .21)
            if not a:
                continue
            k = f"edge_{i+1}"
            angle = sum(pair) / 2
            x, y = self.project(k, polar(37.25, angle, -2.40))
            xx, yy = self.project(k, polar(46.75, angle, -2.40))
            self.stroke([(x, y), (xx, yy)], DARK, .83 * a, 4)
            self.stroke([(x, y), (xx, yy)], AQUA, .9 * a, 2)
            self.circle(x, y, 7, DARK, a)
            self.circle(x, y, 5, AQUA, a)
            self.circle(xx, yy, 3.4, AQUA, a)

    def play(self):
        t = self.t
        if 27.7 <= t < 29.34:
            return
        if t < 24:
            self.shade("left", 0.85)
            self.block(20, 24, "01    AMBIENT", "氛围灯", "摇一摇，彩虹换成暖光", GOLD, size=91)
        elif t < 32:
            first = t < 27.7
            a, b = (24, 27.70) if first else (29.34, 32)
            line = "麦克风听见身边的声音" if first else "声音越响，亮起的圈越多"
            self.block(a, b, "02    MUSIC", "音乐律动", line, LILAC if first else ICE, size=90)
            self.osc(140, 744, t, LILAC if first else ICE, envelope(t, a + 0.19, b))
        elif t < 36:
            self.block(32, 36, "03    LEVEL", "水平仪", "光点移向低处，放平变绿", AQUA, size=91)
        elif t < 40:
            self.block(36, 40, "04    SPIN", "谁先来？", "转一下，让光点来选", GOLD, size=91)
        else:
            self.block(40, 44, "05    COMPASS", "指南针", "校准后平放，红光指向磁北",
                       ORANGE, size=91, detail="静态模拟，仅供娱乐")
            self.cardinals(envelope(t, 40, 44, .33, .28))

    def cardinals(self, a):
        for letter, deg in [("N", 90), ("S", -90), ("E", 0), ("W", 180)]:
            u, v = self.s.camera.project(polar(52.2, deg, -12.5)) / self.mul
            self.type(u, v, letter, 29, ORANGE if letter == "N" else ICE, a, "latin", 0, "c")


def overlay(im, s, t, still=None):
    lay = Titles(im, s)
    if t < 6:
        lay.hero(1.90, 6, still=bool(still))
    elif 8 <= t < 14:
        lay.exploded(still=bool(still))
    elif t < 20:
        lay.hardware()
    elif t < 44:
        lay.play()
    else:
        lay.hero(44, 48, final=True)
    s.boxes = lay.boxes
    return lay.finish()
