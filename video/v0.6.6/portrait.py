"""Native 9:16 campaign. No crop, pan-and-scan or stretched landscape frames.

The audio is the project's 22–52 s passage. Seconds 10–15.50 use exactly the
same soundtrack time as the lighting input. The last second fades out.
"""

from studio import BOARD
from direction import light, sweep, spread, ease, smoother, polar, blend, bench, games
from typography import Titles, envelope, out, WHITE, TEXT, ICE, AQUA, GOLD, LILAC, ORANGE

SHORT = [
    (0.0, "Light Ring"),
    (2.40, "通风版结构分解"),
    (6.48, "四层主板与灯珠"),
    (8.20, "氛围灯"),
    (10.0, "音乐律动"),
    (15.50, "水平仪"),
    (18.90, "转盘"),
    (22.44, "指南针"),
    (26.04, "Light Ring · v0.6.6"),
]


def portrait(s, t):
    c = s.reset(t)
    if t < 2.40 or t >= 26.04:
        final = t >= 26.04
        p = (t - 26.04) / 3.96 if final else t / 2.4
        s.place()
        s.light("rainbow", t - 22.0 if final else t + 1.0)
        if final:
            u = out(p)
            sweep(
                c,
                -117.0 + 33 * u,
                34 + 16 * u,
                92.0 + 13 * u,
                (0.5, 0.49),
                (0, 0, -1.0),
                roll=-4.0 + 4 * u,
                d=258.0,
            )
            c.fade = 1.0 - ease(t, 29.45, 29.98)
        else:
            u = smoother(p, 0, 0.52)
            sweep(
                c,
                -127.0 + 48 * p,
                25.0 + 20.0 * u,
                46.0 + 60.0 * u,
                (0.5, 0.49),
                (8.0 - 8 * u, -12 + 12 * u, 5 - 6 * u),
                roll=-11.0 + 12.0 * u,
                d=145.0 + 120.0 * u,
            )
            c.fade = 0.56 + 0.44 * ease(t, 0, 0.23)
            c.aperture = 1.75 * (1.0 - u)
        c.studio = 0.054
        light(c, "0D8BDD", "944CFB", (0.056, 0.056), 1, 0.21)
    elif t < 6.48:
        u = t - 2.40
        p = smoother(u, 0.0, 1.61)
        q = smoother(u, 3.61, 4.19)
        drift = ease(u, 1.44, 4.10)
        # Put the registered +Z assembly stack along the full height of the phone.
        sweep(
            c,
            -95 + 14 * p + 13 * drift,
            43 - 24 * p + drift * 2 + 33 * q,
            109.0 + 137.0 * p - 114.0 * q,
            (0.5, 0.505),
            (0, 0, -7.5 * p * (1.0 - q)),
            roll=-6.0 + 6 * p,
            d=272.0 + 1305.0 * p - 1241.0 * q,
        )
        bench(c, 1.10)
        c.lamp = (-0.42, 1.15, 1.17)
        c.shadow_extent = 196.0
        c.key, c.fill = "275EDC", "0F93A8"
        c.power = (0.056, 0.026)
        if u < 0.60:
            f = 1 - ease(u, 0.0, 0.52)
            s.light("rainbow", 3.4 + u)
            c.gain = f
            c.bloom = 0.18 + 0.56 * f
            c.studio = blend(0.066, 1.10, 1.0 - f)
        spread(s, min(1.0, max(0.0, (u - 0.16) / 1.68)))
    elif t < 8.20:
        p = (t - 6.48) / 1.72
        s.set(BOARD)
        bench(c, 1.15)
        c.lamp = (-0.57, 0.78, 1.2)
        c.key, c.fill = "0A85A0", "086584"
        sweep(
            c,
            -63 - 41 * p,
            33 + 41 * ease(p),
            92.0 + 11 * ease(p),
            (0.5, 0.49),
            roll=-8 + 16 * p,
            d=244.0,
        )
        s.light("rainbow", t - 6.48)
        c.raw = 0.22 * ease(p, 0.0, 0.26)
        c.bloom = 0.45
    elif t < 10.0:
        p = (t - 8.20) / 1.8
        s.place()
        s.light("ambient", t - 8.20)
        sweep(c, -110.0 + 26 * p, 41.0 + 16 * p, 102.0 + 7 * p, (0.50, 0.49), d=252.0)
        light(c, "FF8845", "CF743E", (0.036, 0.022), 1, 0.22)
        c.studio = 0.086
        c.bloom = 0.80
    elif t < 15.50:
        p = (t - 10.0) / 5.5
        s.place()
        s.light("music", t - 10.0)
        c.rms = s.amplitude[round((22 + t) * 50)]
        light(c, "9344FC", "EA2879", (0.064, 0.055), 4, 0.15)
        if t < 13.16:
            sweep(c, -125.0 + 60 * p, 49 + 48 * p, 128.0 + 9 * p, (0.50, 0.48), d=283.0)
        else:
            q = ease(t, 13.16, 15.5)
            sweep(
                c,
                -80.0 + 26 * q,
                25.0 + 54 * q,
                97.0 + 31 * q,
                (0.50, 0.49),
                roll=-13.0 + 13 * q,
                d=275.0,
            )
            c.key, c.fill = "09ACFA", "6737F4"
        c.studio = 0.048
        c.bloom = 0.79
    else:
        if t < 18.9:
            sec = 40.1 + (t - 15.5)
        elif t < 22.44:
            sec = 44.0 + (t - 18.9)
        else:
            sec = 48.0 + (t - 22.44)
        games(s, sec)
        c.center = (0.5, 0.49)
        c.span = 111.0 if t < 18.9 else 121.0 if t < 22.44 else 127.0
    return c


def layer(lay, part, anchor, txt, left, t0, t1, h):
    a = envelope(lay.t, t0, t1, 0.24, 0.22)
    if a < 0.01:
        return
    u, v = lay.project(part, anchor)
    x = 96 if left else 985
    edge = 327 if left else 757
    y = v + (89 if part == "front" else -30 if left else 30)
    direction = 1 if left else -1
    end = x + direction * 12
    path = [(u, v), (edge, y), (end, y)]
    lay.stroke(path, "0C1223", a * 0.85, 4.0)
    lay.stroke(path, h, a * 0.84, 2.0)
    lay.circle(u, v, 7.4, "0C1223", a)
    lay.circle(u, v, 5.6, h, a)
    lay.type(end, y - 37, txt, 33, WHITE, a, "medium", 0.1, "l" if left else "r")


def headings(lay):
    t = lay.t
    s = lay.s
    x = 540
    if t < 2.4 or t >= 26.04:
        final = t >= 26.04
        start, end = (26.04, 30.0) if final else (0.08, 2.4)
        a = envelope(t, start, end, 0.34, 0.24) * s.camera.fade
        b = envelope(t, start + 0.24, end, 0.36, 0.32) * s.camera.fade
        y = 308 + 39 * (1.0 - out((t - start) / 0.67))
        lay.logo(x, y - 126, 47, a, 14 * (t - start))
        lay.type(x, y, "Light Ring", 134, WHITE, a, "logo", -4.0, "c")
        lay.type(x, y + 152, "掌上互动光环", 42, ICE, b, "medium", 4.6, "c")
        lay.type(
            x, 1480, "拿起来，玩点光。" if final else "三圈光，五种玩法", 62, WHITE, b, "medium", 1.0, "c"
        )
        if final:
            lay.type(x, 1595, "v0.6.6   /   结构渲染与灯效仿真", 29, TEXT, b, "medium", 0.5, "c")
    elif t < 6.48:
        a = envelope(t, 2.4, 6.42, 0.37, 0.33)
        lay.name(90, 126, 30, a)
        lay.type(977, 126, "v0.6.6    /    通风版分解", 31, ICE, a, "medium", 0.5, "r")
        for p in [
            ("front", polar(34.0, 196.0, 7.34), "暗扣上盖", True, 3.76, ICE),
            ("upper", polar(28.5, 17.0, 6.32), "隔光上环", False, 3.92, ICE),
            ("screws", (-18.32, -21.83, 2.45), "M2×12 螺钉", True, 4.13, GOLD),
            ("baffle", polar(28.5, 17.0, 2.76), "四耳下架", False, 4.31, ICE),
            ("pcb", polar(35.6, 196.0, 0.0), "四层主板", True, 4.49, AQUA),
            ("battery", (20.0, 11.0, -3.0), "参考电池", False, 4.66, ICE),
            ("rear", polar(39.4, 191.0, -1.0), "通风底座", True, 4.82, ICE),
            ("nuts", (18.32, 21.83, -8.43), "底装螺母", False, 4.95, GOLD),
        ]:
            layer(lay, *p[:-1], 6.15, p[-1])
    elif t < 8.20:
        a = envelope(t, 6.48, 8.20, 0.24, 0.22)
        lay.type(x, 334, "76 颗 RGB 灯珠", 82, WHITE, a, "bold", 0, "c")
        lay.type(x, 1474, "外圈 36    中圈 24    内圈 16", 41, AQUA, a, "medium", 0.9, "c")
    else:
        entries = [
            (8.20, 10.0, "01    AMBIENT", "慢慢呼吸", "摇一摇，换个灯效", GOLD),
            (10.0, 15.50, "02    MUSIC", "看见节拍", "声音越响，亮起的圈越多", LILAC),
            (15.50, 18.90, "03    LEVEL", "找到水平", "光点移向低处，放平变绿", AQUA),
            (18.90, 22.44, "04    SPIN", "谁先来？", "转一下，让光点来选", GOLD),
            (22.44, 26.04, "05    COMPASS", "转身找北", "转动机身，红光指向磁北", ORANGE),
        ]
        start, end, tag, title, copy, h = next(el for el in entries if el[0] <= t < el[1])
        a = envelope(t, start, end, 0.24, 0.21)
        b = envelope(t, start + 0.11, end, 0.25, 0.22)
        y = 341 + 38 * (1 - out((t - start) / 0.47))
        lay.type(x, y - 129, tag, 32, h, a, "latin", 4.25, "c")
        lay.type(x, y, title, 102, WHITE, a, "bold", -0.65, "c")
        lay.type(x, 1492, copy, 45, WHITE, b, "medium", 0.9, "c")
        if start == 10.0:
            lay.osc(x - 182, 1597, t + 22.0, h, b)
        if start == 22.44:
            for letter, deg in [("N", 90), ("S", -90), ("E", 0), ("W", 180)]:
                u, v = s.camera.project(polar(52.2, deg, -14.5)) / lay.mul
                lay.type(u, v, letter, 31, ORANGE if letter == "N" else ICE, a, "latin", 0, "c")
            lay.type(x, 1589, "校准后使用，仅供娱乐", 32, TEXT, b, "normal", 0.55, "c")


def shoot(s, t, draft=False):
    c = portrait(s, t)
    c.samples = 2 if draft else (16 if c.aperture else 7)
    lay = Titles(s.frame(), s, 1080)
    headings(lay)
    s.boxes = lay.boxes
    return lay.finish()
