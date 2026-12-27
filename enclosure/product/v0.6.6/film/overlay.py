"""Fixed typesetting and camera-tracked leaders for each shot."""

from functools import lru_cache
from PIL import Image, ImageDraw
from gfx import H, W, txt, font, tick, arrow, radial, MINT, ICE, SUB, GOLD, INK, CYAN
from script import SHOTS, GROUPS, STARTS
from assembly import LOCK_ORDER, PICKS, TABS, CUTS

LAV = "#C2ADFF"
RED = "#FFA281"
BLUE = "#83C5FF"
PAPER = "#091825"
MID = "#203A4A"
GRAY = "#8DAFBE"
ACCENTS = (MINT, LAV, MINT, GOLD, LAV, BLUE, MINT, RED)
FONT = "bold"


def fit(text, width, size, face=FONT):
    while size > 18 and font(size, face).getlength(text) > width:
        size -= 1
    return size


def spot(d, p, r, c):
    for width, color in ((7, PAPER), (3, c)):
        tick(d, p, r, color, width)
    x, y = p
    d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=c)


def dot(d, p, r, c, stroke=None):
    x, y = p
    d.ellipse((x - r, y - r, x + r, y + r), fill=c, outline=stroke, width=2)


def badge(d, p, n, active=False, color=GOLD, r=21):
    x, y = p
    dot(d, (x, y), r + 2, PAPER)
    dot(d, (x, y), r, color if active else INK, color)
    txt(d, (x, y - 1), str(n), round(r * 1.3), PAPER if active else ICE, "din", "mm")


def pointer(d, p, q, c, w=4):
    arrow(d, p, q, PAPER, w + 4, 19)
    arrow(d, p, q, c, w, 16)


def plaque(d, xy, text, c=MINT, anchor="mm", size=26):
    x, y = xy
    w = round(font(size, FONT).getlength(text)) + 36
    left = x - w / 2 if anchor == "mm" else (x - w if anchor == "rm" else x)
    d.rounded_rectangle((left, y - 26, left + w, y + 26), 11, fill=PAPER, outline=c, width=2)
    txt(d, (left + w / 2, y - 1), text, size, ICE, FONT, "mm")


def leader(d, p, name, x, y, c, side):
    """x is the label's outside edge. Route from there towards the part."""
    w = round(font(26, FONT).getlength(name)) + 36
    left = x if side == "left" else x - w
    assert left >= 532 and left + w <= 1900 and 36 <= y <= 902, (name, left, left + w, y)
    edge = left + w if side == "left" else left
    knee = (edge + (19 if side == "left" else -19), y)
    for line, width in ((PAPER, 7), (c, 2)):
        d.line((p, knee, (edge, y)), fill=line, width=width, joint="curve")
    spot(d, p, 11, c)
    plaque(d, (left, y), name, c, "lm")


def dimension(d, a, b, x, text, c=GOLD, delta=0):
    """Projected Z limits. Arrows point inwards on the outside of small gaps."""
    (_, u), (_, v) = sorted((a, b), key=lambda p: p[1])
    for xx, y in (a, b):
        d.line(((xx, y), (x + 10 if x > xx else x - 10, y)), PAPER, 5)
        d.line(((xx, y), (x + 10 if x > xx else x - 10, y)), c, 2)
    if v - u > 96:
        d.line(((x, u + 7), (x, v - 7)), c, 3)
        pointer(d, (x, u + 39), (x, u), c, 3)
        pointer(d, (x, v - 39), (x, v), c, 3)
    else:
        pointer(d, (x, u - 41), (x, u), c, 3)
        pointer(d, (x, v + 41), (x, v), c, 3)
    mid = (u + v) * 0.5
    sign = 1 if x > (a[0] + b[0]) * 0.5 else -1
    d.line(((x, mid), (x + 16 * sign, mid + delta)), c, 2)
    plaque(d, (x + 16 * sign, mid + delta), text, c, "lm" if sign > 0 else "rm")


def draw_map(d, s, mode, value=None, active=None):
    cx, cy, r = 154, 645, 93

    def pt(a, rr):
        x, y, _ = radial(a, rr * r / 40, 0)
        return cx + x, cy - y

    tick(d, (cx, cy), r, "#51738A", 3)
    tick(d, (cx, cy), r * 0.92, MID, 2)
    for radius in [15, 24, 34]:
        tick(d, (cx, cy), r * radius / 40, MID, 1)
    d.rounded_rectangle([cx - 11, cy + r - 9, cx + 11, cy + r + 4], 3, fill=PAPER, outline=GRAY, width=2)
    txt(d, (cx, cy + r + 22), "USB-C", 18, GRAY, "caps", "mm")
    if mode == "section":
        theta = CUTS[value][0]
        col = {"bolt": GOLD, "foam": BLUE, "slot": RED, "hook": MINT, "sound": CYAN}[value]
        for x, y in s.holes.values():
            dot(d, (cx + x * r / 40, cy - y * r / 40), 5, GOLD)
        for x, y in s.data["lock"]["foam_centers_mm"]:
            dot(d, (cx + x * r / 40, cy - y * r / 40), 5, BLUE)
        for a in PICKS:
            dot(d, pt(a, 39), 4, RED)
        for a in TABS:
            dot(d, pt(a, 37), 4, MINT)
        d.line(((cx, cy), pt(theta, 45)), col, 3)
        rr = 28.5 if value in ("bolt", "foam", "sound") else 39
        tick(d, pt(theta, rr), 12, ICE, 3)
        txt(d, (288, 614), f"{theta % 360:g}°", 46, ICE, "din")
        txt(d, (288, 679), "灯面方位", 23, GRAY)
    elif mode == "holes":
        pts = [(cx + s.holes[q][0] * r / 40, cy - s.holes[q][1] * r / 40) for q in LOCK_ORDER]
        d.line(pts, "#526B77", 2)
        for i, p in enumerate(pts):
            badge(d, p, i + 1, i == active, GOLD, 14)
        txt(d, (276, 616), value[0], fit(value[0], 197, 26), ICE, FONT)
        txt(d, (276, 676), value[1], fit(value[1], 197, 23), GOLD, FONT)
    elif mode == "parts":
        for a in PICKS:
            dot(d, pt(a, 40), 6, RED)
        for a in TABS:
            dot(d, pt(a, 37), 5, MINT)
        txt(d, (277, 606), "起盖口", 26, RED, FONT)
        txt(d, (277, 653), "91°    233°    334°", 22, ICE, "din")
        txt(d, (277, 696), "暗扣在旁边", 22, MINT, FONT)
    elif mode == "pads":
        for x, y in s.holes.values():
            dot(d, (cx + x * r / 40, cy - y * r / 40), 7, GOLD)
        for x, y in s.data["lock"]["foam_centers_mm"]:
            dot(d, (cx + x * r / 40, cy - y * r / 40), 7, BLUE)
        txt(d, (282, 613), "软垫 × 4", 25, BLUE, FONT)
        txt(d, (282, 674), "螺钉 × 4", 25, GOLD, FONT)


def logo(d, x, y, size=1.0):
    for radius in (7, 14, 21):
        tick(d, (x + 21 * size, y), radius * size, MINT, 3)
    txt(d, (x + 60 * size, y - 1), "LIGHT RING", round(26 * size), ICE, "caps")
    txt(d, (x + 242 * size, y - 1), "v0.6.6", round(27 * size), MINT, "din")


@lru_cache(None)
def panel(idx):
    shot = SHOTS[idx]
    n = shot.group
    c = ACCENTS[n]
    box = Image.new("RGBA", (520, 938), PAPER)
    d = ImageDraw.Draw(box)
    logo(d, 52, 72)
    d.line((52, 126, 467, 126), MID, 2)
    txt(d, (52, 187), f"{n + 1:02}", 42, c, "din")
    txt(d, (111, 189), GROUPS[n][0], 30, SUB, FONT)
    title_size = fit(shot.title, 423, 68)
    txt(d, (47, 276), shot.title, title_size, ICE, FONT)
    d.line((52, 350, 119, 350), c, 6)
    for i, x in enumerate((shot.line1, shot.line2)):
        txt(d, (52, 414 + 52 * i), x, fit(x, 418, 30, "regular"), ICE if i == 0 else SUB)
    d.line((52, 802, 466, 802), MID, 2)
    txt(d, (52, 858), f"{idx + 1:02} / {len(SHOTS)}", 27, ICE, "din")
    txt(
        d,
        (466, 858),
        "装配示意"
        if shot.key not in {"snap", "seat", "float", "squash", "wedge", "free", "off"}
        else "动作回放",
        24,
        GRAY,
        "regular",
        "rm",
    )
    d.rounded_rectangle((52, 899, 466, 903), 2, fill=MID)
    return box


@lru_cache(None)
def subtitles(idx, step):
    shot = SHOTS[idx]
    bar = Image.new("RGB", (W, H - 938), "#06111B")
    d = ImageDraw.Draw(bar)
    txt(d, (59, 70), "›", 58, ACCENTS[shot.group], "caps", "mm")
    cap = shot.cues[step][1]
    size = fit(cap, 1730, 38)
    txt(d, (106, 70), cap, size, ICE, FONT)
    return bar


class Notes:
    """The drawing list is transient; pin all moving callouts before each render."""

    def __init__(self, s, i, t):
        self.s = s
        self.i = i
        self.shot = SHOTS[i]
        self.t = t
        self.calls = []
        self.m = None
        self.lines = []
        self.value = None

    def draw(self, fn, *args):
        self.calls.append((fn, args))

    def pin(self, p, name, x, y, c=MINT, side=None):
        xy = self.s.project(p)
        self.draw(leader, xy, name, x, y, c, side or ("left" if x < 1180 else "right"))

    def arrow(self, a, b, c=GOLD):
        self.draw(pointer, self.s.project(a), self.s.project(b), c)

    def dim(self, a, b, x, text, c=GOLD, delta=0):
        self.draw(dimension, self.s.project(a), self.s.project(b), x, text, c, delta)

    def ring(self, p, r=19, c=GOLD):
        xy = self.s.project(p)
        self.draw(tick, xy, r + 1, PAPER, 6)
        self.draw(tick, xy, r, c, 3)

    def count(self, p, k, hot=True, color=GOLD):
        self.draw(badge, self.s.project(p), k, hot, color)

    def note(self, title, row="", color=MINT):
        self.lines = (title, row, color)

    def metric(self, title, value, color=GOLD):
        self.value = (title, value, color)

    def map(self, *settings):
        self.m = settings

    def finish(self, img):
        img.paste(panel(self.i), (0, 0))
        d = ImageDraw.Draw(img)
        n = self.shot.group
        c = ACCENTS[n]
        ratio = min(1.0, self.t / self.shot.sec)
        d.rounded_rectangle((52, 899, 52 + 414 * ratio, 903), 2, fill=c)
        if self.m:
            draw_map(d, self.s, *self.m)
        elif self.lines:
            title, row, col = self.lines
            d.rounded_rectangle((51, 563, 468, 735), 20, fill="#102738")
            txt(d, (74, 615), title, fit(title, 376, 29), col, FONT)
            txt(d, (74, 682), row, fit(row, 376, 27, "regular"), ICE)
        if self.value:
            title, value, col = self.value
            if self.m:
                d.rectangle((267, 558, 505, 747), fill=PAPER)
                txt(d, (277, 608), title, fit(title, 211, 25), SUB, FONT)
                txt(d, (277, 673), value, fit(value, 214, 37), col, FONT)
            else:
                txt(d, (52, 610), title, 26, SUB)
                txt(d, (52, 683), value, fit(value, 413, 45), col, FONT)
        for f, a in self.calls:
            f(d, *a)
        img.paste(subtitles(self.i, int(self.t >= self.shot.cues[1][0])), (0, 938))
        for g in range(len(GROUPS)):
            x = 240 * g
            d.rectangle((x, 938, x + 234, 943), fill=MID if g >= n else "#6B8794")
        start = STARTS[next(i for i, x in enumerate(SHOTS) if x.group == n)]
        end = STARTS[next((i for i, x in enumerate(SHOTS) if x.group == n + 1), len(SHOTS))]
        x = n * 240
        d.rectangle(
            (x, 938, round(x + 234 * (STARTS[self.i] + self.t - start) / (end - start)), 943), fill=c
        )
        return img
