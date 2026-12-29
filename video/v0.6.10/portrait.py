"""Native 9:16 campaign. No crop, pan-and-scan or stretched landscape frames.

The audio is the project's 14–42 s passage. Seconds 10–15.50 use exactly the
same soundtrack time as the lighting input. The last second fades out.
"""

from direction import light, sweep, spread, ease, smoother, polar, blend, bench, games, board
from typography import Titles, envelope, out, WHITE, TEXT, ICE, AQUA, GOLD, LILAC, ORANGE

SHORT = [
    (0.0, "Light Ring"),
    (2.40, "封闭底座分解"),
    (5.76, "四层主板与导热件"),
    (7.76, "氛围灯"),
    (10.0, "音乐律动"),
    (15.50, "水平仪"),
    (18.90, "转盘"),
    (22.40, "指南针"),
    (25.4, "Light Ring · v0.6.10"),
]


def portrait(s, t):
    c = s.reset(t)
    if t < 2.40 or t >= 25.4:
        final = t >= 25.4
        p = (t - 25.4) / 2.6 if final else t / 2.4
        s.place()
        s.light("rainbow", t - 21.4 if final else t + 1.0)
        if final:
            u = out(p)
            sweep(
                c,
                -117.0 + 33 * u,
                34 + 16 * u,
                97.0 + 13 * u,
                (0.5, 0.49),
                (0, 0, -1.0),
                roll=-4.0 + 4 * u,
                d=258.0,
            )
            c.fade = 1.0 - ease(t, 27.50, 27.98)
        else:
            u = smoother(p, 0, 0.52)
            sweep(
                c,
                -127.0 + 48 * p,
                25.0 + 20.0 * u,
                48.0 + 63.0 * u,
                (0.5, 0.49),
                (8.0 - 8 * u, -12 + 12 * u, 5 - 6 * u),
                roll=-11.0 + 12.0 * u,
                d=145.0 + 120.0 * u,
            )
            c.fade = 0.56 + 0.44 * ease(t, 0, 0.23)
            c.aperture = 1.75 * (1.0 - u)
        c.studio = 0.054
        light(c, "0D8BDD", "944CFB", (0.056, 0.056), 1, 0.21)
    elif t < 5.76:
        u = t - 2.40
        p = smoother(u, 0.0, 1.61)
        q = smoother(u, 3.10, 3.55)
        drift = ease(u, 1.44, 3.36)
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
    elif t < 7.76:
        # A compact front-to-back move, then a brief hold on the four interfaces.
        u = t - 5.76
        q = 14.2 + 1.26 * u if u < 1.0 else 15.46 + 2.54 * (u - 1.0)
        board(s, q)
        c.center = (.50, .49)
        c.span = 105 + 15 * ease(u, .7, 1.3)
    elif t < 10.0:
        p = (t - 7.76) / 2.24
        s.place()
        s.light("ambient", t - 7.76)
        sweep(c, -110.0 + 26 * p, 41.0 + 16 * p, 102.0 + 7 * p, (0.50, 0.49), d=252.0)
        light(c, "FF8845", "CF743E", (0.036, 0.022), 1, 0.22)
        c.studio = 0.086
        c.bloom = 0.80
    elif t < 15.50:
        p = (t - 10.0) / 5.5
        s.place()
        s.light("music", t - 10.0)
        c.rms = s.amplitude[round((14 + t) * 50)]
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
            sec = 32.1 + (t - 15.5)
        elif t < 22.40:
            sec = 36.0 + (t - 18.9)
        else:
            sec = 40.0 + (t - 22.40)
        games(s, sec)
        c.center = (0.5, 0.49)
        c.span = 111.0 if t < 18.9 else 121.0 if t < 22.40 else 127.0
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
    if t < 2.4 or t >= 25.4:
        final = t >= 25.4
        start, end = (25.4, 28.0) if final else (0.08, 2.4)
        a = envelope(t, start, end, 0.34, 0.24) * s.camera.fade
        b = envelope(t, start + 0.24, end, 0.36, 0.32) * s.camera.fade
        y = 308 + 39 * (1.0 - out((t - start) / 0.67))
        lay.logo(x, y - 126, 47, a, 14 * (t - start))
        lay.type(x, y, "Light Ring", 134, WHITE, a, "logo", -4.0, "c")
        lay.type(x, y + 152, "掌上互动光环", 42, ICE, b, "medium", 4.6, "c")
        lay.type(
            x, 1480, "拿起来，玩点光。" if final else "三圈光，五种玩法", 62, WHITE, b, "medium", 1.0, "c"
        )
        lay.type(x, 1595, "v0.6.10   /   Ø84 mm   /   结构渲染与灯效仿真", 30, TEXT, b, "medium", 0.5, "c")
    elif t < 5.76:
        a = envelope(t, 2.4, 5.62, 0.37, 0.25)
        lay.name(90, 126, 30, a)
        lay.type(977, 126, "v0.6.10    /    封闭底座分解", 31, ICE, a, "medium", 0.5, "r")
        for p in [
            ("front", polar(34.0, 196.0, 7.34), "三点暗扣上盖", True, 3.76, ICE),
            ("upper", polar(28.5, 17.0, 6.32), "隔光上环", False, 3.92, ICE),
            ("screws", (-18.32, -21.83, 2.45), "M2×12 螺钉", True, 3.95, GOLD),
            ("baffle", polar(28.5, 29.0, 3.35), "四耳下架", False, 4.12, ICE),
            ("pcb", polar(35.6, 196.0, 0.0), "四层主板", True, 4.21, AQUA),
            ("insulator", (20.0, 11.0, -2.25), "参考电池", False, 4.33, ICE),
            ("rear", polar(41.4, 191.0, -1.0), "封闭底座", True, 4.46, ICE),
            ("foot_1", (28, 16, -12.45), "低脚垫", False, 4.60, GOLD),
        ]:
            layer(lay, *p[:-1], 5.54, p[-1])
    elif t < 7.76:
        a = envelope(t, 5.76, 7.76, 0.24, 0.22)
        lay.type(x, 334, "76 颗 RGB 灯珠", 82, WHITE, a, "bold", 0, "c")
        lay.type(x, 1474, "四层主板    /    四段绝缘导热件", 41, AQUA, a, "medium", 0.9, "c")
        lay.pads(t, 7.02, 7.76)
    else:
        entries = [
            (7.76, 10.0, "01    AMBIENT", "氛围灯", "摇一摇，换个灯效", GOLD),
            (10.0, 15.50, "02    MUSIC", "音乐律动", "声音越响，亮起的圈越多", LILAC),
            (15.50, 18.90, "03    LEVEL", "水平仪", "光点移向低处，放平变绿", AQUA),
            (18.90, 22.40, "04    SPIN", "谁先来？", "转一下，让光点来选", GOLD),
            (22.40, 25.4, "05    COMPASS", "指南针", "校准后平放，红光指向磁北", ORANGE),
        ]
        start, end, tag, title, copy, h = next(el for el in entries if el[0] <= t < el[1])
        a = envelope(t, start, end, 0.24, 0.21)
        b = envelope(t, start + 0.11, end, 0.25, 0.22)
        y = 341 + 38 * (1 - out((t - start) / 0.47))
        lay.type(x, y - 129, tag, 32, h, a, "latin", 4.25, "c")
        lay.type(x, y, title, 102, WHITE, a, "bold", -0.65, "c")
        lay.type(x, 1492, copy, 45, WHITE, b, "medium", 0.9, "c")
        if start == 10.0:
            lay.osc(x - 182, 1597, t + 14.0, h, b)
        if start == 22.40:
            lay.cardinals(a)
            lay.type(x, 1589, "静态模拟，仅供娱乐", 32, TEXT, b, "normal", 0.55, "c")


def shoot(s, t, draft=False):
    c = portrait(s, t)
    c.samples = 2 if draft else (16 if c.aperture else 7)
    lay = Titles(s.frame(), s, 1080)
    headings(lay)
    s.boxes = lay.boxes
    return lay.finish()
