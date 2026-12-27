"""84-second Light Ring campaign. Device axes and origins match studio.py."""

from math import sin, cos, pi, radians
import numpy as np

from studio import (
    BOARD,
    CELL,
    REAR,
    OPTION,
    STANDARD,
    translate as T,
    rot as R,
    scale as S,
)
import vignettes


def clamp(u):
    return max(0.0, min(1.0, u))


def ease(t, a=0.0, b=1.0):
    u = clamp((t - a) / (b - a))
    return u * u * (3.0 - 2.0 * u)


def smoother(t, a=0.0, b=1.0):
    x = clamp((t - a) / (b - a))
    return x * x * x * (10.0 - 15.0 * x + 6.0 * x * x)


def blend(a, b, p):
    return a + (b - a) * p


def a2(p0, p1, p):
    return tuple(blend(a, b, p) for a, b in zip(p0, p1))


def polar(r, angle, z):
    return (r * cos(radians(angle)), r * sin(radians(angle)), z)


def sweep(c, az, el, span, center=(0.684, 0.48), aim=(0, 0, 0), roll=0, d=256):
    c.az, c.el, c.span, c.center, c.aim, c.roll, c.distance = az, el, span, center, aim, roll, d


def light(c, primary, secondary, intensity=(0.05, 0.03), style=1, reflection=0.13):
    c.key, c.fill, c.power, c.style, c.reflect = primary, secondary, intensity, style, reflection


def bench(c, brightness=1.12):
    c.style = 0
    c.reflect = 0
    c.studio = brightness
    c.gain = 1.0
    c.bloom = 0.18


def spread(s, progress):
    """Exploded illustration. Keep board electronics and foil-sensor envelopes together.
    Upper pads stay glued to the ring. The cap is captured INSIDE the front shell.
    The threaded fasteners are translated for display, not torque simulated.
    """
    h = s.data["lock"]

    def z(d, start=0.0, stop=1.0):
        return d * ease(progress, start, stop)

    front = z(156, 0, 0.93)
    travel = max(0.0, min(h["clip_set_mm"] + front, h["clip_peak_mm"], h["clip_clear_lift_mm"] - front))
    s.set("front", T(z=front), flex=h["clip_set_mm"] - travel)
    # Only the seating portion needs to be followed by the foam before separation.
    s.set("button", T(z=z(130, 0.035, 0.95)))
    s.set("tube", T(z=z(118, 0.072, 0.97)))
    upper = z(96, 0.085, 0.955)
    gap = h["foam_thickness_mm"] - h["foam_compressed_mm"]
    upper += min(front, gap) * (1 - ease(progress, 0.12, 0.93))
    s.set("upper", T(z=upper))
    contact = h["upper_base_mm"] + upper
    factor = 1.0 + min(upper, gap) / h["foam_compressed_mm"]
    s.set("cushions", T(z=contact) @ S(1, 1, factor) @ T(z=-h["upper_base_mm"]))
    s.set("screws", T(z=z(69, 0.17, 0.915)))
    s.set("baffle", T(z=z(32, 0.25, 0.96)))
    s.set("spacers", T(z=z(15, 0.30, 1)))
    s.set(BOARD)
    s.set(CELL, T(z=z(-35, 0.17, 0.97)))
    s.set("rear", T(z=z(-77, 0.115, 0.97)))
    s.set("nuts", T(z=z(-116, 0.075, 0.94)))
    s.set("retainers", T(z=z(-134, 0.05, 0.94)))
    s.set(REAR[1:5], T(z=z(-161, 0, 0.95)))
    assert set(s.mat) == set(STANDARD)


def exploded(s, t):
    # 8.8-16.15. Move from a top view to a large, near-orthographic side view.
    c = s.camera
    unfold = clamp((t - 9.39) / 2.84)
    transition = smoother(t, 8.77, 11.87)
    turn = smoother(t, 8.79, 10.78)
    cut = smoother(t, 15.52, 16.22)
    drift = clamp((t - 11.9) / 4.0)
    d = blend(248.0, 1620.0, transition)
    width = blend(189.0, 389.0, ease(unfold, 0, 0.91)) - 7.5 * drift
    el = blend(51.0, 19.0, turn) + drift * 1.8
    az = blend(-91.0, -78.0, turn) + drift * 11.0
    roll = blend(-8.0, -91.0, turn) + drift * 2.0
    sweep(c, az, el, blend(width, 112, cut), (0.5, 0.507), (0.0, 0.0, -7.5 * transition), roll, d)
    bench(c, 1.14)
    c.lamp = (-0.61, 0.78, 1.46)
    c.shadow_extent = 192
    c.key, c.fill = "275DD4", "1398B9"
    c.power = (0.053, 0.024)
    spread(s, unfold)
    if t < 9.6:
        f = 1 - ease(t, 8.92, 9.49)
        s.cue(t)
        c.gain = f
        c.bloom = 0.19 + 0.61 * f
        c.studio = blend(0.089, 1.14, 1.0 - f)


def press(t, a, b):
    return 0.14 * ease(t, a - 0.045, a) * (1 - ease(t, b, b + 0.05))


def opening(s, t):
    c = s.camera
    if t < 6.0:
        s.place()
        s.light("rainbow", t)
    else:
        s.place(speaker=True, button=s.cue(t))
    # Start on the diffuser at a shallow angle. Pull away to the lock-up.
    if t < 2.0:
        p = t / 2.0
        q = smoother(p, 0.24, 1.0)
        sweep(
            c,
            -140.0 + 30 * p,
            17.0 + 17 * q,
            38.0 + 144 * q,
            a2((0.51, 0.5), (0.674, 0.481), q),
            a2((11 - 6 * p, -25, 6.3), (0, 0, -1), q),
            -11 + 8 * q,
            d=125 + 92 * q,
        )
        light(c, "0D8BDD", "924CFB", (0.052, 0.062), 1, 0.23)
        c.gain = 0.86 + 0.14 * p
        c.studio = 0.058
        c.fade = 0.27 + 0.73 * ease(t, -0.02, 0.38)
    elif t < 6.0:
        p = (t - 2) / 4
        q = 1.0 - (1.0 - clamp(p)) ** 3
        sweep(
            c,
            -110 + 58 * p,
            34 + 16 * q,
            182.0 - 12 * q,
            (0.674, 0.481),
            aim=(0, 0, -1),
            roll=-3 + 3 * q,
            d=217.0 + 45 * p,
        )
        c.studio = 0.055
        light(c, "0D8BDD", "924CFB", (0.052, 0.062), 1, 0.23)
    elif t >= 7.52:
        p = (t - 7.52) / 1.28
        # Button macro. The switch stroke is an illustrative short travel.
        sweep(
            c,
            -100 + 38 * p,
            38 + 8 * p,
            51 + 32 * p,
            (0.542, 0.51),
            aim=(0.2, -0.5, 7.34),
            roll=9 - 5 * p,
            d=126.0,
        )
        c.studio = 0.119
        c.bloom = 0.51
    else:
        p = (t - 6) / 1.52
        sweep(
            c,
            -103.0 + 28 * p,
            4.7 + 8 * p,
            44.5 + 19 * p,
            (0.55, 0.533),
            aim=(0.0, -36.0, -3.2),
            roll=-6 + 8 * p,
            d=156.0,
        )
        light(c, "109DC6", "3A7AED", (0.087, 0.025), 1, 0.23)
        c.studio = 0.31
        c.lamp = (-0.33, 0.37, 1.0)
        c.bloom = 0.47
        c.shadow_extent = 45
        c.shadow_origin = c.aim


def board(s, t):
    """Macro glide over the front LEDs, then flip over to the U15 side."""
    c = s.camera
    s.set(BOARD)
    bench(c, 1.23)
    light(c, "0A85A0", "084C8F", (0.092, 0.052), 0, 0.0)
    if t < 17.40:
        u = (t - 16.12) / 1.28
        sweep(
            c,
            -76 + 56 * u,
            17 + 12 * u,
            39.0 + 16 * u,
            (0.48, 0.52),
            polar(26.0, -71 + 36 * u, 0.80),
            -16 + 24 * u,
            d=103.0,
        )
        c.lamp = (0.47, 0.74, 1.2)
        c.shadow_extent = 37.0
        c.shadow_origin = c.aim
        s.light("rainbow", t - 16.0)
        c.raw = 0.20 * ease(t, 16.2, 16.55)
        c.bloom = 0.53
    elif t < 20.0:
        u = (t - 17.40) / 2.60
        q = 1.0 - (1 - u) ** 3
        flip = smoother(t, 19.06, 20.04)
        push = smoother(t, 19.57, 20.0)
        sweep(
            c,
            62.0 + 52.0 * u,
            56 + 15 * q - 135.0 * flip,
            blend(160.0 + 12 * u, 40.0, push),
            a2((0.686, 0.48), (0.678, 0.50), push),
            a2((0.0, 0.0, 0.0), (24.0, -22.2, -2.39), push),
            roll=-10 + 24 * u - 21 * flip,
            d=226 - 75 * push,
        )
        c.lamp = (-0.32, 0.42, 1.24)
        s.light("rainbow", t - 16.0)
        c.raw = 0.22 * (1.0 - ease(t, 19.24, 19.77))
        c.bloom = 0.43
    elif t < 22.0:
        u = (t - 20.0) / 2.0
        # Read the actual U15 / J15 / J16 silk in the same orientation as the board bottom.
        sweep(
            c,
            114.0 - 39 * u,
            -64.0 - 10 * u,
            40.0 - 8.0 * u,
            (0.678, 0.50),
            (24, -22.2, -2.39),
            -7 + 6.0 * u,
            d=151.0,
        )
        c.shadow_extent = 37.0
        c.shadow_origin = c.aim
        c.lamp = (-0.47, 0.71, 1.30)
        c.studio = 1.41


def speaker(s, t):
    c = s.camera
    bench(c, 1.16)
    light(c, "476EE2", "079CA3", (0.048, 0.05), 0, 0.0)
    if t < 24.40:
        # No simulated loose leads passing through the board. Final seated geometry only.
        s.set(CELL + OPTION + REAR[1:] + ["rear_s"])
        p = (t - 22.0) / 2.4
        sweep(
            c,
            -128 + 46 * p,
            60 + 21 * p,
            48.0 + 14.0 * p,
            (0.693, 0.458),
            (30.8, -2.0, -5.3),
            -5 + 5 * p,
            d=154,
        )
        c.lamp = (0.4, 0.5, 1.4)
        c.shadow_extent = 57
        c.shadow_origin = c.aim
    elif t < 26.0:
        s.place(speaker=True)
        p = (t - 24.4) / 1.6
        sweep(
            c,
            101.0 - 31 * p,
            -54 + 15 * p,
            39.0 + 23.0 * p,
            (0.674, 0.51),
            (32.0, 0.0, -11.84),
            -10 + 6 * p,
            d=158,
        )
        c.lamp = (-1.21, 0.68, 1.04)
        c.studio = 1.65
        c.shadow_extent = 57
        c.shadow_origin = c.aim
    else:
        s.place(speaker=True, button=s.cue(t))
        p = (t - 26.0) / 2.0
        sweep(
            c, -110 + 21 * p, 54.0 + 14 * p, 174.0 + 14 * p, (0.691, 0.49), aim=(0.0, 0.0, 1.0), d=280.0
        )
        light(c, "4E59EA", "0BA99B", (0.083, 0.048), 1, 0.18)
        c.studio = 0.09
        c.bloom = 0.56


def ambient(s, t):
    c = s.camera
    p = (t - 28.0) / 4.0
    s.place()
    s.light("ambient", t - 28)
    sweep(
        c, -98 + 10 * p, 49.0 + 14 * p, 202.0 - 18 * p, (0.638, 0.508), (0, 0, 1.0), -3.0 + 3.0 * p, 302.0
    )
    light(c, "E6933E", "F5B68E", (0.063, 0.04), 2, 0.058)
    c.studio = 0.16
    c.lamp = (0.43, 0.83, 1.26)
    c.shadow_extent = 122.0
    c.bloom = 0.76
    s.set([":journal", ":pages", ":ivory", ":diagram", ":draft"], T(-101, 21, -14.5) @ R(-13))
    s.set([":shaft", ":wood", ":graphite", ":brass", ":rubber"], T(-62, 21, -4.74) @ R(-13))
    s.set([":cup", ":rim", ":coffee", ":foam"], T(62.0, 54.0, -14.5) @ R(-133))


def music(s, t):
    c = s.camera
    t -= 32.0
    s.place()
    s.light("music", t)
    c.rms = s.amplitude[round((32 + t) * 50)]
    light(c, "9450FF", "EF2684", (0.076, 0.045), 4, 0.17)
    c.studio = 0.052
    c.bloom = 0.79
    if t < 3.70:
        p = t / 3.7
        sweep(c, -117.0 + 42 * p, 44 + 21 * p, 196.0 + 15 * p, (0.668, 0.49), d=280)
    elif t < 5.33:
        p = (t - 3.70) / 1.63
        sweep(
            c,
            -84.0 + 53 * p,
            20.0 + 21 * p,
            92.0 + 43 * p,
            (0.51, 0.51),
            (4.0, -5.0, 3.0),
            -14.0 + 21 * p,
            d=182,
        )
    else:
        p = (t - 5.33) / 2.67
        sweep(c, -73 + 44 * p, 67.0 + 21 * p, 220.0 - 9 * p, (0.663, 0.50), d=316.0)
        c.key, c.fill = "05A8E8", "843FE9"
        c.reflect = 0.041


def games(s, t):
    c = s.camera
    scene = int((t - 40) / 4)
    mode = ("level", "flick", "compass")[scene]
    local = t - 40.0 - 4 * scene
    p = local / 4.0
    tilt, yaw, _ = s.light(mode, local)
    if mode == "level":
        # Lift the tilted edge about its support so the back stays above the table.
        a = radians(tilt)
        x, z = s.contact_profile.T
        rise = float(np.max(x * sin(a) - z * cos(a))) - 14.5
        s.place(T(z=rise) @ R(tilt, 1))
        sweep(c, -87.0 - 3 * p, 44.0 + 27 * ease(p), 185.0 + 0.8 * p, (0.679, 0.49), (0, 0, rise), d=301)
        light(c, "25D7B9", "4480C6", (0.051, 0.023), 3, 0.107)
        c.contact = blend(1.0, 0.33, tilt / 34.0)
    elif mode == "flick":
        s.place(R(yaw))
        sweep(c, -90, 51 + 26 * ease(local, 0.08, 2.83), 198.0 - 12 * p, (0.68, 0.494), d=334.0)
        light(c, "EF9655", "A85E8D", (0.031, 0.025), 5, 0.09)
    else:
        s.place(R(yaw))
        sweep(c, -90, 88.0 + 2 * ease(p), 222.0 - 5.0 * p, (0.682, 0.505), d=418.0)
        light(c, "40B8BD", "3C6C8D", (0.035, 0.032), 6, 0.0)
    c.studio = 0.067
    c.bloom = 0.89


def interaction(s, t):
    c = s.camera
    # Start from the normal ambient mode. In compass, voice is deliberately disabled.
    if t < 56.0:
        p = (t - 51.6) / 4.4
        q = ease(p)
        sweep(c, -105.0 + 22 * p, 60.0 + 17 * q, 173.0 + 19 * q, (0.690, 0.496), d=297)
        light(c, "395CEB", "0C989B", (0.071, 0.045), 1, 0.11)
        s.place(speaker=True, button=s.cue(t))
        c.bloom = 0.94
    else:
        s.light("voice", t - 52.0)
        n = int((t - 56.0) // 8)
        kind = ("riddle", "story", "cat")[n]
        u = t - 56.0 - 8.0 * n
        p = u / 8.0
        key, fill = (("2752CF", "624DEA"), ("7647DA", "B1348A"), ("C2435B", "EF934C"))[n]
        light(c, key, fill, (0.078, 0.046), 7, 0.20)
        sweep(
            c,
            -99.0 + 18 * p,
            20.0 + 1.75 * sin(pi * p),
            202.0 - 9.0 * ease(p),
            (0.688, 0.696),
            aim=(0, 0, 0),
            d=318.0,
        )
        c.studio = 0.088
        c.toy = 1.09 / c.studio
        c.bloom = 0.64
        c.lamp = (-0.50, 0.68, 1.0)
        s.place(speaker=True, button=press(u, 0.0, 1.77))
        placement = T(x=0, y=0, z=38.5 + 0.45 * cos(u * 1.68)) @ S(1.48)
        for name, mat in vignettes.pose(kind, u).items():
            s.set("@" + name, placement @ mat, nocast=True)


def finale(s, t):
    c = s.camera
    p = (t - 80.0) / 4.0
    q = 1.0 - (1.0 - p) ** 3
    s.place()
    s.light("rainbow", t - 76)
    sweep(
        c,
        -114.0 + 36 * q,
        42.0 + 6 * q,
        153.0 + 19 * q,
        (0.671, 0.478),
        (0, 0, -0.9),
        -4.0 + 5 * q,
        d=262.0,
    )
    light(c, "1B97DA", "AC3DFC", (0.057, 0.056), 1, 0.20)
    c.studio = 0.057
    c.bloom = 0.78
    c.fade = 1.0 - ease(t, 83.42, 83.98)


def scene_at(t):
    for end, fn in (
        (8.80, opening),
        (16.12, exploded),
        (22.0, board),
        (28.0, speaker),
        (32.0, ambient),
        (40.0, music),
        (51.60, games),
        (80.0, interaction),
        (84.001, finale),
    ):
        if t < end:
            return fn
    raise ValueError(t)


def direct(s, t):
    c = s.reset(t)
    fn = scene_at(t)
    fn(s, t)
    # Radius of the optical aperture in scene mm. Focus is locked to c.aim.
    for a, b, aperture in (
        (0.0, 2.0, 2.4),
        (6.0, 7.52, 3.45),
        (7.52, 8.8, 3.75),
        (16.12, 17.4, 1.04),
        (20.0, 22.0, 4.8),
        (22.0, 24.40, 4.8),
        (24.4, 26.0, 5.3),
        (28.0, 32.0, 5.4),
        (35.70, 37.33, 2.22),
    ):
        if a <= t < b:
            c.aperture = aperture * (1.0 - smoother(t, 1.16, 1.95) if t < 2 else 1.0)
            break
    return c
