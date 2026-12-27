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
        self.type(x + 62, y, msg, 20, h, a, "latin", 3.28)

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
        if still or final:
            self.type(x + 4, 928, "v0.6.6", 24, TEXT, b, "latin", 1.0)
            self.stroke([(245, 929), (280, 929)], TEXT, b * 0.8, 1.55)
            self.type(304, 928, "结构渲染与灯效仿真", 23, TEXT, b, "normal", 0.6)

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
        a = 1 if still else envelope(z, 10.14, 15.80, 0.34, 0.38)
        if not a:
            return
        self.name(101, 91, 24, a)
        self.type(1812, 91, "v0.6.6   /   通风版结构分解", 27, ICE, a, "medium", 0.8, "r")
        top = 226
        bottom = 861
        labels = [
            ("front", polar(34, 10, 7.34), "三点暗扣上盖", 189, top, ICE),
            ("upper", polar(28.5, 17, 6.32), "隔光上环", 445, top, ICE),
            ("baffle", polar(28.5, 17, 2.76), "四耳下架", 759, top, ICE),
            ("battery", (20, 11, -3.0), "603450 参考电池", 1122, top, ICE),
            ("nuts", (18.32, 21.83, -8.43), "底装六角螺母", 1497, top, GOLD),
            ("button", (-4, -1, 8.33), "透光键帽", 274, bottom, ICE),
            ("screws", (-18.32, -21.83, 2.45), "M2×12 黄铜螺钉", 627, bottom, GOLD),
            ("pcb", polar(35.6, 195, 0.0), "四层主板", 939, bottom, AQUA),
            ("rear", polar(39.4, 191, -1.0), "通风底座", 1316, bottom, ICE),
        ]
        if still:
            labels.extend(
                [
                    ("tube", (-9.7476, -26.781, 3.05), "导音管", 427, bottom, ICE),
                    ("spacers", (20.1694, 21.8323, 0.5), "绝缘垫圈", 888, top, ICE),
                    ("retainers", (-18.3194, 21.8323, -12.0), "防掉贴", 1612, bottom, ICE),
                    ("foot_1", (28, 16, -13.11), "脚垫", 1758, top, ICE),
                ]
            )
        for k, (name, pt, text, x, y, h) in enumerate(labels):
            opacity = 1.0 if still else envelope(z, 11.35 + x * 0.00047, 15.72, 0.33, 0.32)
            self.leader(name, pt, text, x, y, opacity, h, 27 if not still else 25)
        if still:
            self.type(104, 1006, "隔光上环下方的四片软垫与下架平座接触。", 24, TEXT, 1, "normal")
            self.type(1811, 1006, "结构分解图    /    装配间距已拉开", 23, TEXT, 1, "normal", 0.2, "r")

    def keypulse(self, t0, hold=0, h=AQUA):
        t = self.t
        x, y = self.project("button", (0.0, 0.0, 8.34))
        radius_x, radius_y = self.project("button", (9.0, 0.0, 8.34))
        r = ((radius_x - x) ** 2 + (radius_y - y) ** 2) ** 0.5
        for j in range(2):
            u = (t - t0 - 0.12 * j) / 0.63
            if 0 <= u < 1.0:
                self.circle(x, y, (0.10 + 0.43 * out(u)) * r, h, (1.0 - u) ** 1.15, 3.0 - 1.1 * u)
        if hold:
            amt = envelope(t, t0, t0 + hold, 0.09, 0.1)
            self.circle(x, y, 0.07 * r, h, amt)
            self.arc(x, y, 0.32 * r, -90, -90 + 360 * clamp((t - t0) / 0.5), h, amt, 3.0)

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
        if 17.4 <= t < 20:
            a = envelope(t, 17.42, 19.67, 0.26, 0.18)
            q = out((t - 17.42) / 0.54)
            x = 138
            self.tag(x, 351, "RGB LED", AQUA, a)
            self.type(x - 6, 520 + 37 * (1.0 - q), "76", 209, WHITE, a, "fig", -10.0)
            self.type(x + 256, 565 + 28 * (1.0 - q), "颗灯珠", 50, WHITE, a, "bold")
            self.type(x + 1, 704, "外圈 36    中圈 24    内圈 16", 34, TEXT, a, "medium")
        elif 20.0 <= t < 22.0:
            self.shade("mild", 0.61)
            self.block(20.0, 22.0, "AUDIO", "板载功放", "MAX98357A", AQUA, y=496, size=79)
            a = envelope(t, 20.19, 21.94, 0.25, 0.20)
            x, y = self.project("power_amp", (24, -22.2, -2.39))
            self.arc(x, y, 135, -140, 20, AQUA, a * 0.85, 2)
            self.arc(x, y, 135, 40, 200, AQUA, a * 0.85, 2)
            self.stroke([(x - 131, y + 26), (x - 198, y + 54), (x - 240, y + 54)], AQUA, a, 2)
            self.type(x - 264, y + 53, "U15", 30, AQUA, a, "latin", 0.8, "r")
        elif 22.0 <= t < 24.40:
            self.shade("left", 0.92)
            self.block(22.0, 24.4, "SPEAKER", "选装扬声器", "8 Ω   /   额定 1 W", GOLD, size=74)
        elif 24.40 <= t < 26:
            self.block(24.40, 26.0, "SPEAKER", "五道出音槽", "搭配扬声器版后盖", ICE, size=75, y=502)
        elif 26.0 <= t < 28.0:
            a = envelope(t, 26.0, 28.0, 0.16, 0.21)
            self.tag(140, 320, "SOUND ON", AQUA, a)
            for i, (txt, sec) in enumerate((("单击换玩法", 26.44), ("双击调亮度", 27.37))):
                y = 473.0 + 163.0 * i
                fade = envelope(t, 26.0 + 0.50 * i, 28.0, 0.185, 0.15)
                b = ease(t, sec - 0.05, sec + 0.08)
                light = WHITE if i or t < 27.28 else TEXT
                self.type(141, y, txt, 63, light, fade, "medium")
                self.circle(546, y, 8, AQUA, fade * (0.19 + 0.81 * b))
                if 0.0 < t - sec < 0.36:
                    u = (t - sec) / 0.36
                    self.circle(546, y, 10 + 34 * u, AQUA, (1.0 - u) ** 1.2, 3.0)
            for a0 in (26.0, 27.02, 27.23):
                self.keypulse(a0)
            self.type(143, 879, "需选装扬声器并启用音效固件", 25, TEXT, a, "normal", 1.0)

    def games(self):
        t = self.t
        if t < 32.0:
            self.shade("left", 0.82)
            self.block(28, 32, "01    AMBIENT", "慢慢呼吸", "摇一摇，换个灯效", GOLD, y=521, size=79)
        elif t < 35.7:
            self.block(32, 35.7, "02    MUSIC", "看见节拍", "麦克风捕捉身边的声音", LILAC, y=472, size=79)
            self.osc(143, 736, t, "EB94FE", envelope(t, 32.16, 35.65))
        elif 37.33 <= t < 40.0:
            self.block(
                37.33, 40.0, "02    MUSIC", "从里到外", "声音越响，亮起的圈越多", ICE, y=470, size=79
            )
            self.osc(143, 736, t, "75C4FE", envelope(t, 37.4, 39.97))
        elif 40.0 <= t < 44.0:
            self.block(
                40.0, 44.0, "03    LEVEL", "找到水平", "光点移向低处，放平变绿", AQUA, y=468, size=79
            )
            a = envelope(t, 40.08, 43.92)
            tilt = self.s.field.pose("level", t - 40)[0]
            dot = "98F5A5" if tilt < 2.865 else AQUA
            angle = tilt * pi / 180.0
            x, y = 306, 754
            self.stroke([(x - 159, y), (x + 159, y)], AQUA, 0.38 * a, 1.5)
            self.stroke(
                [
                    (x - 145 * cos(angle), y - 145 * sin(angle)),
                    (x + 145 * cos(angle), y + 145 * sin(angle)),
                ],
                dot,
                a,
                3.1,
            )
            self.circle(x, y, 9, dot, a)
            self.type(x + 183, y, "接近水平" if tilt < 2.865 else "倾斜中", 26, dot, a, "medium", 1.0)
        elif 44.0 <= t < 48.0:
            self.block(44.0, 48.0, "04    SPIN", "谁先来？", "转一下，让光点来选", GOLD, y=492, size=81)
        elif 48.0 <= t < 51.60:
            self.block(
                48.0, 51.6, "05    COMPASS", "转身找北", "转动机身，红光指向磁北", ORANGE, y=477, size=79
            )
            a = envelope(t, 48.0, 51.60)
            self.type(141, 863, "校准后使用，仅供娱乐", 25, TEXT, a, "normal", 0.8)
            for label, deg in zip("NESW", (90, 0, -90, 180)):
                x, y = self.s.camera.project(polar(51.4, deg, -14.5)) / self.mul
                self.type(x, y, label, 28, ORANGE if label == "N" else TEXT, a, "latin", 0, "c")

    def voice(self):
        t = self.t
        if t < 56.0:
            a = envelope(t, 51.6, 56.0, 0.19, 0.17)
            self.tag(141, 295, "PUSH TO TALK", AQUA, a)
            self.type(137, 411, "按键对话", 82, WHITE, a, "bold")
            self.type(141, 551, "点一下，再按住中心键", 40, TEXT, a, "medium")
            text, h = (
                ("氛围模式", ICE)
                if t < 52.50
                else ("青灯亮起再说，松手发送", AQUA)
                if t < 55.1
                else ("已发送，等待回答", GOLD)
            )
            self.type(141, 643, text, 36, h, a, "medium")
            self.keypulse(51.8)
            self.keypulse(51.99, 3.08)
            self.type(141, 865, "需选装扬声器，启用语音固件", 26, TEXT, a, "normal", 0.8)
            self.type(141, 912, "并连接 Wi-Fi 与自建 HTTPS 网关", 26, TEXT, a, "normal", 0.8)
        else:
            n = int((t - 56.0) // 8)
            sec = t - 56.0 - 8.0 * n
            tag, title, h, question, reply = (
                (
                    "RIDDLE",
                    "星空猜谜",
                    GOLD,
                    "给我出个谜语吧！",
                    ("白天躲起来，晚上眨眼睛。", "你猜，这是什么？"),
                ),
                (
                    "STORY",
                    "故事接龙",
                    LILAC,
                    "一颗星星掉进了我的口袋……",
                    ("它小声说，", "能借我一点光吗？", "我有点怕黑。"),
                ),
                (
                    "PARTY",
                    "聚会挑战",
                    ORANGE,
                    "轮到我了，出个题吧！",
                    ("演一只没睡醒的猫，", "不许说喵哦！"),
                ),
            )[n]
            a = envelope(sec, 0.0, 8.0, 0.28, 0.21)
            b = envelope(sec, 0.16, 8.0, 0.32, 0.23)
            u = out(sec / 0.52)
            x = 141.0
            self.tag(x, 184, tag, h, a)
            self.type(x - 4, 300 + 26 * (1 - u), title, 81, WHITE, a, "bold")
            self.type(x, 456, "你", 26, AQUA, b, "medium")
            self.type(x, 521, question, 41, WHITE, b, "normal", 0.15)
            if sec > 2.28:
                y = 660
                a2 = envelope(sec, 2.28, 8.0, 0.18, 0.21)
                self.type(x, y, "AI", 28, ICE, a2, "latin", 1.1)
                for i in range(14):
                    row = int(t * 50)
                    amp = self.s.amplitude[max(0, row + i - 12)]
                    k = 2 + min(15.0, amp * 18) * sin((i + 0.5) * pi / 14)
                    self.stroke([(x + 54 + 6 * i, y - k), (x + 54 + 6 * i, y + k)], ICE, 0.92 * a2, 2.5)
                for j, row in enumerate(reply):
                    start = ((2.3, 4.81), (2.3, 3.66, 5.53), (2.3, 4.36))[n][j]
                    vis = envelope(sec, start, 8.0, 0.21, 0.18)
                    self.type(
                        x,
                        y + 64 + j * 62 + 14 * (1.0 - out((sec - start) / 0.39)),
                        row,
                        41,
                        WHITE,
                        vis,
                        "medium",
                        0.32,
                    )
            else:
                for j in range(3):
                    y = 663 + 4 * cos(9 * sec + j * 1.4)
                    self.circle(x + 7 + 21 * j, y, 4.5, AQUA if sec < 1.80 else GOLD, b)
            self.type(x, 963, "选装语音  ·  预设对话演示", 25, TEXT, a * 0.85, "normal", 0.78)


def overlay(im, s, t, still=None):
    lay = Titles(im, s)
    if still == "cover":
        lay.hero(2.0, 6.0, still=True)
    elif still == "exploded" or 8.80 <= t < 16.12:
        lay.exploded(still == "exploded")
    elif 2.0 <= t < 6.0:
        lay.hero(2.0, 6.0)
    elif 6.0 <= t < 7.52:
        a = envelope(t, 6.0, 7.52, 0.17, 0.2)
        lay.type(132, 883, "USB-C 充电", 40, WHITE, a, "medium", 0.3)
    elif 7.52 <= t < 8.8:
        lay.keypulse(8.45)
    elif 16.12 <= t < 28:
        lay.hardware()
    elif 28 <= t < 51.60:
        lay.games()
    elif 51.60 <= t < 80.0:
        lay.voice()
    elif t >= 80.0:
        lay.hero(80.0, 84.0, final=True)
    s.boxes = lay.boxes
    return lay.finish()
