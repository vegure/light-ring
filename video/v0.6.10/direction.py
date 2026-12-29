"""48-second closed Light Ring film. Device axes and origins match studio.py."""

from math import sin, cos, pi, radians
import numpy as np

from studio import (
    BOARD,
    CELL,
    REAR,
    EDGE,
    STANDARD,
    translate as T,
    rot as R,
    scale as S,
)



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
    s.set(BOARD + EDGE)
    s.set(CELL, T(z=z(-35, 0.17, 0.97)))
    s.set("rear", T(z=z(-77, 0.115, 0.97)))
    s.set("nuts", T(z=z(-116, 0.075, 0.94)))
    s.set("retainers", T(z=z(-134, 0.05, 0.94)))
    s.set(REAR[1:5], T(z=z(-161, 0, 0.95)))
    assert set(s.mat) == set(STANDARD)


def exploded(s, t):
    """Rotate the actual Z stack onto the long axis before the macro cut."""
    c = s.camera
    p = clamp((t - 8.18) / 2.44)
    turn = smoother(t, 7.98, 9.52)
    pull = smoother(t, 8.03, 10.45)
    drift = clamp((t - 10.3) / 3.7)
    zoom = smoother(t, 13.46, 14.22)
    span = blend(178, 389, ease(p, 0, 0.91)) - 8 * drift
    sweep(c, -99 + 18 * turn + 15 * drift, 51 - 32 * turn + drift * 1.8,
          blend(span, 125, zoom), (0.5, 0.508), (0, 0, -7.5 * pull),
          -6 - 85 * turn + 2 * drift, blend(246, 1620, pull))
    bench(c, 1.14)
    c.lamp = (-0.61, 0.78, 1.46)
    c.shadow_extent = 192
    c.key, c.fill = "275DD4", "1398B9"
    c.power = (0.053, 0.024)
    spread(s, p)
    if t < 8.46:
        f = 1 - ease(t, 8.00, 8.42)
        s.light("rainbow", t)
        c.gain = f
        c.bloom = 0.19 + 0.61 * f
        c.studio = blend(0.089, 1.14, 1.0 - f)


def opening(s, t):
    c = s.camera
    s.place()
    s.light("rainbow", t)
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
        light(c, "0088C8", "6A62F8", (0.052, 0.062), 1, 0.23)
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
        light(c, "0088C8", "6A62F8", (0.052, 0.062), 1, 0.23)
    elif t >= 7.0:
        p = t - 7.0
        # Raised central button viewed from the light side.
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
        p = t - 6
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
    """Sweep across the 76 lenses, turn the PCB and isolate the four edge interfaces."""
    c = s.camera
    bench(c, 1.13)
    light(c, "0A85A0", "084C8F", (0.08, 0.045), 0, 0.0)
    s.set(BOARD + EDGE)
    c.lamp = (-0.45, 0.61, 1.25)
    p = clamp((t - 14) / 2)
    turn = smoother(t, 15.54, 16.44)
    u = clamp((t - 16.40) / 1.60)
    sweep(c, -93 + 37 * p + 17 * u, 46 + 22 * ease(p, 0, 0.60) - 136 * turn - 7 * u,
          148 + 25 * ease(p, 0, 0.5) + 10 * turn - 5 * u, (0.688, 0.493),
          (0, 0, -0.7), -11 + 15 * p - 7 * u, d=252.0)
    if t < 16.0:
        s.light("rainbow", t - 14.0)
        c.raw = 0.22 * (1.0 - ease(t, 15.56, 16.0))
        c.bloom = 0.40
    else:
        c.edge_gain = 0.96 * ease(t, 16.08, 16.42)
        c.bloom = 0.32


def back(s, t):
    c = s.camera
    s.place()
    bench(c, 1.37)
    light(c, "1774C1", "0AAAA0", (0.068, 0.047), 0, 0)
    p = (t - 18) / 2
    sweep(c, -40 - 42 * p, -62 + 32 * ease(p), 187 - 16 * p, (0.685, 0.49),
          (0, 0, -4.3), -4 + 7 * p, d=265)
    c.lamp = (-0.75, 0.53, 1.1)


def ambient(s, t):
    c = s.camera
    p = (t - 20.0) / 4.0
    s.place()
    s.light("ambient", t - 20)
    sweep(
        c, -98 + 10 * p, 49.0 + 14 * p, 202.0 - 18 * p, (0.638, 0.508), (0, 0, 1.0), -3.0 + 3.0 * p, 302.0
    )
    light(c, "E6933E", "F5B68E", (0.063, 0.04), 2, 0.058)
    c.studio = 0.16
    c.lamp = (0.43, 0.83, 1.26)
    c.shadow_extent = 122.0
    c.bloom = 0.76
    s.set([":journal", ":pages", ":ivory", ":diagram", ":draft"], T(-101, 21, -12.5) @ R(-13))
    s.set([":shaft", ":wood", ":graphite", ":brass", ":rubber"], T(-62, 21, -2.74) @ R(-13))
    s.set([":cup", ":rim", ":coffee", ":foam"], T(62.0, 54.0, -12.5) @ R(-133))


def music(s, t):
    c = s.camera
    t -= 24.0
    s.place()
    s.light("music", t)
    c.rms = s.amplitude[round((24 + t) * 50)]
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
    scene = int((t - 32) / 4)
    mode = ("level", "flick", "compass")[scene]
    local = t - 32.0 - 4 * scene
    p = local / 4.0
    tilt, yaw, _ = s.light(mode, local)
    if mode == "level":
        # Lift the tilted edge about its support so the back stays above the table.
        a = radians(tilt)
        x, z = s.contact_profile.T
        rise = float(np.max(x * sin(a) - z * cos(a))) - 12.5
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


def finale(s, t):
    c = s.camera
    p = (t - 44.0) / 4.0
    q = 1.0 - (1.0 - p) ** 3
    s.place()
    s.light("rainbow", t - 40)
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
    c.fade = 1.0 - ease(t, 47.5, 48.0)


def direct(s, t):
    c = s.reset(t)
    chapters = ((8, opening), (14, exploded), (18, board), (20, back),
                (24, ambient), (32, music), (44, games), (48, finale))
    fn = next(fn for end, fn in chapters if t < end)
    fn(s, t)
    if fn in (opening, finale, games, music, ambient):
        c.span *= 1.05
    for a, b, aperture in (
        (0.0, 2.0, 2.15), (6.0, 7.0, 2.9), (7.0, 8.0, 2.85),
        (20.0, 24.0, 4.7), (27.70, 29.33, 1.72)
    ):
        if a <= t < b:
            c.aperture = aperture * (1.0 - smoother(t, 1.16, 1.95) if t < 2 else 1.0)
            break
    return c
