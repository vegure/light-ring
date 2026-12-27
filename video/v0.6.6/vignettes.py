"""Three miniature stage sets for Light Ring. Millimetres, +Z up, viewer on -Y.

All geometry is built in memory. Materials are (sRGB hex, metal, roughness,
emission). A named mesh is one rigid material group. pose() returns only the
visible groups and uses 4x4 matrices applied to column vectors.
"""

from functools import lru_cache
from math import cos, sin, pi, radians

import numpy as np


def _t(x=0, y=0, z=0):
    m = np.eye(4)
    m[:3, 3] = x, y, z
    return m


def _s(x, y=None, z=None):
    return np.diag((x, x if y is None else y, x if z is None else z, 1))


def _rot(axis, deg):
    a, b = (axis + 1) % 3, (axis + 2) % 3
    m = np.eye(4)
    m[a, a] = m[b, b] = cos(radians(deg))
    m[b, a] = sin(radians(deg))
    m[a, b] = -m[b, a]
    return m


def _frame(x=0, y=0, z=0, *, tilt=0, roll=0, yaw=0, scale=1):
    return _t(x, y, z) @ _rot(2, yaw) @ _rot(1, roll) @ _rot(0, -tilt) @ _s(scale)


def _curve(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def _pulse(t, at, width):
    return _curve(at - width, at, t) * (1 - _curve(at, at + width, t))


def _turns(n):
    return np.arange(n) * (2 * pi / n)


def _skin(rings, low=None, high=None, *, periodic=False):
    """Closed loft with a sewn seam and pole fans. Enforce positive volume."""
    points = np.array(rings, dtype=float)
    if periodic:
        points = np.concatenate((points, points[:1]))
    q = np.roll(points, -1, axis=1)
    faces = [
        np.stack(p, axis=-2).reshape(-1, 3, 3)
        for p in ((points[:-1], q[:-1], points[1:]), (q[:-1], q[1:], points[1:]))
    ]
    if not periodic:
        for i, end in [(0, low), (-1, high)]:
            a, b = (q[i], points[i]) if i == 0 else (points[i], q[i])
            c = np.broadcast_to(a.mean(0) if end is None else end, a.shape)
            faces.append(np.stack((c, a, b), axis=1))
    tri = np.concatenate(faces)
    if np.sum(np.cross(tri[:, 0], tri[:, 1]) * tri[:, 2]) < 0:
        tri = tri[:, ::-1]
    return tri


def _ball(c, r, n=20, h=None):
    a = _turns(n)
    t = np.linspace(-pi / 2, pi / 2, (h or n // 2) + 1)[1:-1, None]
    rings = np.stack(np.broadcast_arrays(np.cos(a) * np.cos(t), np.sin(a) * np.cos(t), np.sin(t)), -1)
    return np.asarray(c) + _skin(rings, (0, 0, -1), (0, 0, 1)) * r


def _bend(tri, axis, deg, offset=(0, 0, 0)):
    return tri @ _rot(axis, deg)[:3, :3].T + offset


def _bezier(pts, n):
    t = np.linspace(0, 1, n)[:, None]
    p = np.array(pts, dtype=float)[None]
    for _ in pts[1:]:
        p = p[:, :-1] * (1 - t[:, None]) + p[:, 1:] * t[:, None]
    return p[:, 0]


def _sections(path, radius, n, closed):
    """Parallel transport around a path, with hemispherical end caps."""
    p = np.asarray(path, float)
    g = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    g /= np.linalg.norm(g, axis=1, keepdims=True)
    d = np.eye(3)[np.argmin(np.abs(g[0]))]
    dirs = []
    for tangent in g:
        d = d - tangent * np.dot(tangent, d)
        d /= np.linalg.norm(d)
        dirs.append(d)
    a = _turns(n)[:, None]
    normals = np.array(dirs)[:, None, :] * np.cos(a) + np.cross(g, dirs)[:, None, :] * np.sin(a)
    r = np.broadcast_to(radius, (len(p),))
    rings = p[:, None, :] + r[:, None, None] * normals
    if closed:
        return rings, None, None

    def cap(i, side):
        a = np.arange(1, 4)[:, None, None] * pi / 8
        return p[i] + r[i] * (np.cos(a) * normals[i] + side * np.sin(a) * g[i])

    return (
        np.concatenate((cap(0, -1)[::-1], rings, cap(-1, 1))),
        p[0] - r[0] * g[0],
        p[-1] + r[-1] * g[-1],
    )


def _tube(path, radius, n=10, *, closed=False):
    return _skin(*_sections(path, radius, n, closed), periodic=closed)


def _line(points, r, steps=9, sides=9):
    return _tube(_bezier(points, steps), r, sides)


def _puff(lobes, tip, root, depth):
    """Rounded candy star, without a centre crease or sharp tips."""
    a = _turns(lobes * 20) + pi / 2
    # Alternating rounded valleys and tips. Fade out the fluting toward the face.
    edges = ((1 + np.cos((a - pi / 2) * lobes)) / 2) ** 1.35
    v = np.linspace(0, pi, 35)[1:-1, None]
    r = np.sin(v) * (root + (tip - root) * np.sin(v) ** 2.2 * edges)
    return _skin(
        np.stack(np.broadcast_arrays(r * np.cos(a), -depth * np.cos(v), r * np.sin(a)), -1),
        (0, -depth, 0),
        (0, depth, 0),
    )


# A material also sets the enamel/fabric finish independently of colour.
INK = ("321E32", 0.02, 0.35, 0.035)
SHINE = ("FFF9DF", 0.02, 0.27, 0.55)
BLUSH = ("FF8066", 0.0, 0.68, 0.08)
HONEY = ("FFBF3A", 0.07, 0.42, 0.39)
MINT = ("83E7E7", 0.15, 0.26, 0.80)
GOLD = ("FFD16A", 0.18, 0.29, 0.88)
PEACH = ("FFE3AE", 0.0, 0.70, 0.05)
FUR = ("ED8940", 0.0, 0.74, 0.045)
STRIPE = ("AD4829", 0.0, 0.72, 0.04)
NOSE = ("B44F4B", 0.04, 0.43, 0.06)


class _Parts:
    def __init__(self):
        self.parts = {}

    def add(self, name, material, *tris):
        if name in self.parts:
            raise ValueError(name)
        self.parts[name] = (np.ascontiguousarray(np.concatenate(tris), dtype=np.float32), *material)


_STAR_EYES = (-1.58, 1.58)


def _stars(m):
    # The same little visitor is carried over from the riddle to the next scene.
    m.add("sun", HONEY, _puff(5, 7.22, 4.14, 2.84))
    for i in range(len(_STAR_EYES)):
        m.add("look" + str(i), INK, _ball((0, 0, 0), (0.415, 0.285, 0.625)))
        m.add("glint" + str(i), SHINE, _ball((-0.104, -0.25, 0.19), 0.118, 12))
        m.add("wink" + str(i), INK, _line([(-0.43, 0, 0.06), (0, -0.07, -0.31), (0.43, 0, 0.06)], 0.117))
    m.add(
        "cheeks",
        BLUSH,
        *[
            _bend(_ball((0, 0, 0), (0.635, 0.116, 0.375)), 2, sign * 23, (2.56 * sign, -2.36, -0.55))
            for sign in (-1, 1)
        ],
    )
    m.add(
        "grin",
        INK,
        _line(
            [(-0.64, -2.796, -0.56), (-0.30, -2.79, -1.16), (0.30, -2.79, -1.16), (0.64, -2.796, -0.56)],
            0.113,
            13,
        ),
    )
    for i in range(9):
        material = (MINT, GOLD, SHINE)[i % 3]
        if i < 5:
            geo = _puff(4, 1.02, 0.42, 0.298) * [0.81, 1, 1.16]
        else:
            geo = _ball((0, 0, 0), 0.32, 12)
        m.add("light" + str(i), material, geo)


def _moon(m):
    # Rounded lune between two intersecting circular arcs. The poles are shared
    # by all sections, avoiding an overlapping Boolean cut at the horns.
    u = np.linspace(-1, 1, 73)[1:-1, None]
    a = radians(112)
    inner = 4.93
    end = np.array([-9 * cos(a), 0, 9 * sin(a)])
    r = np.hypot(inner - end[0], end[2])
    b = np.arctan2(end[2], inner - end[0])
    x0, z0 = -9 * np.cos(a * u), 9 * np.sin(a * u)
    x1, z1 = inner - r * np.cos(b * u), r * np.sin(b * u)
    angle = _turns(36)
    q = (1 + np.cos(angle)) / 2
    xyz = np.stack(
        [x0 * q + x1 * (1 - q), 2.49 * np.sin(angle) * np.cos(u * pi / 2) ** 0.82, z0 * q + z1 * (1 - q)],
        axis=-1,
    )
    m.add("lune", ("9CDFEA", 0.11, 0.39, 0.29), _skin(xyz, (end[0], 0, -end[2]), end))
    m.add(
        "moon_lash",
        ("263654", 0.01, 0.48, 0.08),
        _line([(-7.01, -2.34, 0.39), (-6.15, -2.83, -0.56), (-5.30, -2.36, 0.48)], 0.138),
        _line([(-6.83, -2.357, 0.26), (-7.19, -2.26, 0.19)], 0.112, 3),
    )
    m.add("moon_rose", BLUSH, _ball((-6.38, -2.405, -0.95), (0.68, 0.14, 0.36)))
    # A tiny bank of pale blue clouds, with deliberately uneven lobes.
    m.add(
        "mist",
        ("B9C9FF", 0, 0.65, 0.13),
        _ball((0, 0, -0.31), (5.25, 1.1, 0.97), 24),
        _ball((-2.65, 0, 0.1), (1.85, 1.02, 1.4)),
        _ball((-0.54, 0.2, 0.61), (2.24, 1.35, 2.04)),
        _ball((1.69, 0.06, 0.22), (1.73, 1.02, 1.55)),
        _ball((3.25, 0, 0.03), (1.44, 0.84, 1.06)),
    )


def _pocket(m):
    # A scooped front hem on a hollow bag, including the rolled-over lining.
    a = _turns(92)
    sag = 0.92 * np.sin(a)

    def row(x, y, z, drop=1):
        return np.stack((x * np.cos(a), y * np.sin(a), z + drop * sag), -1)

    def seam(x, y, z, radius):
        return _tube(row(x, y, z), radius, closed=True)

    # Outer shell upward, inner shell downward. The centre stays open.
    outside = [
        row(1.35, 1, -10.25, 0),
        row(4.6, 2.67, -9.8, 0),
        row(7.8, 3.61, -8.8, 0.1),
        row(9.42, 4.1, -7.45, 0.25),
        row(10.09, 4.57, -6.05, 0.43),
        row(10.46, 4.78, -3.21, 0.82),
        row(10.60, 4.83, -0.4),
    ]
    m.add(
        "pouch",
        ("4763A1", 0, 0.85, 0.052),
        _skin(
            outside
            + [
                row(10.38, 4.55, 0.09),
                row(9.92, 4.22, 0.1),
                row(9.63, 4.1, -0.17),
                row(9.37, 4.0, -5.68, 0.25),
                row(8.62, 3.64, -7.18, 0),
                row(5.0, 2.73, -8.66, 0),
                row(1.0, 0.95, -9.23, 0),
            ]
        ),
    )
    m.add(
        "cuff",
        ("7C99D4", 0.03, 0.69, 0.060),
        _skin(
            [
                row(10.47, 4.78, -1.48),
                row(10.72, 5.00, -1.36),
                row(10.91, 5.13, -1.07),
                row(10.94, 5.16, -0.04),
                row(10.81, 5.02, 0.26),
                row(10.55, 4.72, 0.44),
                row(9.99, 4.25, 0.43),
                row(9.62, 4.02, 0.26),
                row(9.53, 3.98, -0.19),
                row(9.63, 4.10, -1.21),
                row(9.82, 4.26, -1.45),
            ],
            periodic=True,
        ),
    )
    m.add(
        "edge", ("A4D6F0", 0, 0.6, 0.11), seam(10.78, 5.04, 0.225, 0.113), seam(10.78, 5.04, -1.26, 0.096)
    )
    thread = []
    for f in np.linspace(-1.34, 1.34, 21):

        def along(u):
            return (11 * sin(u), -5.20 * cos(u), -0.55 - 0.92 * cos(u))

        w = 0.026 + 0.014 * abs(sin(f))
        thread.append(_tube([along(f - w), along(f + w)], 0.088, 6))
    # Project each stitch onto the actual outer panels. Space the dashes
    # by arclength, including around the two bottom corners.
    uv = _bezier([[5.28, 0.798], [4.04, 0.80], [2.5, 0.86], [2.0, 0.8], [1.67, 0.60], [1.54, 0]], 95)
    arc = []
    for idx, x in uv:
        k, v = int(idx), np.arccos(x) * len(a) / (2 * pi)
        i = len(a) - 1 - int(v)
        ring = outside[k] + (outside[k + 1] - outside[k]) * (idx - k)
        arc.append(ring[i] + (ring[i + 1] - ring[i]) * (len(a) - v - i))
    arc = np.array(arc)
    dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(arc, axis=0), axis=1))]
    for sign in (-1, 1):
        for d in np.linspace(0, dist[-1] - 0.67, 12):
            xyz = np.array([np.interp([d, d + 0.26, d + 0.52], dist, w) for w in arc.T]).T
            thread.append(_tube(xyz * [sign, 1, 1] + [0, -0.058, -0.027], 0.092, 8))
    m.add("stitches", ("FFE5AA", 0.0, 0.72, 0.13), *thread)
    # Raised enamel star stud with a double metal rim on the front flap.
    m.add(
        "badge",
        ("D78B42", 0.59, 0.28, 0.06),
        _bend(_ball((0, 0, 0), (2.23, 0.59, 2.23), 28), 0, -8, (0, -4.53, -5.53)),
    )
    m.add(
        "enamel",
        ("1D3856", 0.17, 0.3, 0.045),
        _bend(_ball((0, 0, 0), (1.88, 0.48, 1.88), 28), 0, -8, (0, -4.77, -5.51)),
    )
    m.add("pin", HONEY, _bend(_puff(4, 1.43, 0.56, 0.26), 0, -8, (0, -5.21, -5.44)))
    # Two little mittens visible when the star pulls itself up.
    for i, sign in enumerate((-1, 1)):
        m.add(
            "mitten" + str(i),
            HONEY,
            _ball((0, -5.17, -0.36), (0.96, 0.75, 0.72)),
            _line(
                [
                    (0, -5.0, -0.19),
                    (0.36 * sign, -3.95, 0.21),
                    (0.07 * sign, -2.4, 0.38),
                    (-0.2 * sign, -0.93, 1.77),
                ],
                0.532,
                11,
                14,
            ),
        )


def _fur_spot(radii, u, v, du, dv, offset=0.053):
    """Tiny coloured shell following a spherical latitude/longitude chart."""
    lat = _ball((0, 0, 0), (du, 0.013, dv), 22)
    x, depth, z = np.moveaxis(lat, -1, 0)
    turn = u + x
    height = v + z
    n = np.stack([np.sin(turn), -np.cos(turn) * np.cos(height), np.cos(turn) * np.sin(height)], axis=-1)
    return (n * (np.array(radii) + offset + depth[..., None] * 6))[:, ::-1]


def _ear(m, i, sign):
    # Rounded triangular ear; the dark apricot lining is domed rather than flat.
    a = _turns(32)

    def piece(x, y, h):
        def row(k, dx, dy, w, d):
            return np.stack([sign * dx + w * np.cos(a) + x, dy + d * np.sin(a) + y, 0 * a + h * k], -1)

        return _skin(
            [
                row(-0.34, -0.62, 0, 1.18 * h / 5, 0.97 * h / 5),
                row(-0.21, -0.38, 0, 2.16 * h / 5, 1.32 * h / 5),
                row(-0.065, -0.18, 0, 2.48 * h / 5, 1.52 * h / 5),
                row(0.07, 0, 0, 2.48 * h / 5, 1.54 * h / 5),
                row(0.32, 0.38 * h / 5, 0, 2.22 * h / 5, 1.48 * h / 5),
                row(0.83, 1.21 * h / 5, 0.12, 0.91 * h / 5, 0.74 * h / 5),
                row(0.96, 1.29 * h / 5, 0.13, 0.47 * h / 5, 0.46 * h / 5),
            ],
            (x - sign * 0.66, y, -0.38 * h),
            (x + sign * 1.28 * h / 5, y + 0.12, h),
        )

    m.add("ear" + str(i), FUR, piece(0, 0, 5.78))
    m.add("petal" + str(i), ("F37468", 0, 0.61, 0.10), piece(0.49 * sign, -0.87, 3.96) + [0, 0, 0.48])


def _kitten(m):
    # Set the paws slightly into the padded cushion, above its contrast piping.
    m.add("pillow", ("308687", 0.01, 0.69, 0.063), _ball((0, 0, -8.37), (15.86, 9.02, 2.29), 60, 24))
    a = _turns(90)
    m.add(
        "piping",
        ("73D5BC", 0.03, 0.57, 0.091),
        _tube(np.stack((15.87 * np.cos(a), 9.02 * np.sin(a), a * 0 - 8.39), -1), 0.21, closed=True),
    )
    body = (8.39, 5.16, 5.11)
    m.add("trunk", FUR, _ball((0, 0, 0), body, 48, 28))
    m.add("back", STRIPE, *[_fur_spot(body, u, 1.31, 0.066, 0.73) for u in (-0.02, 0.24, 0.51)])
    # A folded back leg, and just the tip of the nearer hind paw.
    m.add("haunch", FUR, _ball((7.38, -2.28, -3.04), (3.81, 3.03, 3.63), 32))
    m.add(
        "haunch_marks",
        STRIPE,
        *[
            _fur_spot((3.81, 3.03, 3.63), u, 0.53, 0.117, 0.47) + [7.38, -2.28, -3.04]
            for u in (0.43, 0.88)
        ],
    )
    m.add("heel", PEACH, _ball((5.71, -4.41, -5.59), (2.71, 2.13, 1.55), 24))
    # Use one transported frame for all colour bands of the curled tail.
    path = np.vstack(
        [
            _bezier(pts, 21)[:-1]
            for pts in (
                [(0, 0, 0), (3, -0.22, -0.8), (6.74, -0.25, -0.85), (7.44, -0.14, 3.19)],
                [(7.44, -0.14, 3.19), (8.12, 0.08, 6.55), (6.35, 0.32, 8.30), (4.37, 0.5, 7.87)],
                [(4.37, 0.5, 7.87), (3.43, 0.60, 7.66), (2.82, 0.28, 6.98), (2.78, 0.22, 6.53)],
            )
        ]
    )
    thick = np.linspace(1.37, 1.09, len(path))
    rings, root, tip = _sections(path, thick, 24, False)

    def trim(i):
        # Each stripe rolls down just under the main coat at its two rims.
        p = path[i : i + 5, None, :]
        edge = np.array([-0.011, 0.034, 0.044, 0.034, -0.011])[:, None, None]
        return _skin(p + (rings[i + 3 : i + 8] - p) * (1 + edge))

    m.add("curl", FUR, _skin(rings[:48], root))
    m.add("tail_stripes", STRIPE, *[trim(i) for i in (13, 23, 32)])
    ends = rings[43:].copy()
    ends[:5] = path[40:45, None, :] + (ends[:5] - path[40:45, None, :]) * 1.034
    m.add("tail_tip", PEACH, _skin(ends, high=tip))
    head = (7.10, 4.53, 6.14)
    m.add("face", FUR, _ball((0, 0, 0), head, 60, 38))
    m.add(
        "forehead",
        STRIPE,
        _fur_spot(head, 0, 1.37, 0.079, 0.75),
        *[_fur_spot(head, x, 1.39, 0.077, 0.59) for x in (-0.267, 0.267)],
    )
    for i, sign in enumerate((-1, 1)):
        k = str(i)
        _ear(m, i, sign)
        m.add(
            "tabby" + k,
            STRIPE,
            _fur_spot(head, sign * 1.06, 0.16, 0.254, 0.107),
            _fur_spot(head, sign * 1.062, -0.196, 0.218, 0.11),
        )
        m.add("pink" + k, BLUSH, _fur_spot(head, sign * 0.54, -0.164, 0.139, 0.066))
        m.add("paw" + k, PEACH, _ball((0, 0, 0), (2.29, 2.44, 1.51), 26))
        # Two fine toe divisions follow each paw.
        m.add(
            "toes" + k,
            ("D5946D", 0, 0.78, 0.025),
            *[
                _line([(u, -2.16, -0.68), (u, -2.51, 0.03), (u, -2.27, 0.62)], 0.066, 7, 6)
                for u in (-0.65, 0.65)
            ],
        )
        m.add("leg" + k, FUR, _ball((0, 1.92, 0.41), (1.92, 2.68, 1.81), 24))
        m.add("doze" + k, INK, _line([(-0.923, 0, 0.17), (0, -0.12, -0.61), (0.923, 0, 0.17)], 0.158, 10))
        m.add("wide" + k, INK, _ball((0, 0, 0), (0.659, 0.394, 0.829), 26))
        m.add("eye_spark" + k, SHINE, _ball((-0.14, -0.343, 0.271), 0.172, 12))
        m.add("muzzle" + k, PEACH, _ball((0, 0, 0), (1.74, 0.77, 1.30), 30))
        m.add(
            "whisk" + k,
            ("FFECC4", 0, 0.7, 0.16),
            *[
                _line(
                    [(sign * 2.36, -4.6, z), (sign * 5.7, -4.05, z + 0.54), (sign * 8.07, -3.57, z + dz)],
                    np.linspace(0.092, 0.044, 11),
                    11,
                    7,
                )
                for z, dz in ((-1.65, 0.88), (-2.05, -0.49))
            ],
        )
    m.add("snout", NOSE, _ball((0, -5.29, -0.74), (0.686, 0.418, 0.374), 22))
    m.add(
        "smile",
        INK,
        *[
            _line(
                [
                    (0, -5.256, -1.05),
                    (0.32 * w, -5.31, -1.88),
                    (w, -5.34, -1.97),
                    (w * 1.46, -5.30, -1.42),
                ],
                0.112,
            )
            for w in (-1, 1)
        ],
    )
    m.add("jaw", PEACH, _ball((0, 0, 0), (1.67, 0.995, 1.177), 26))
    m.add("open", ("551E38", 0.0, 0.55, 0.036), _ball((0, 0, 0), (1.139, 0.588, 1.48), 32))
    m.add("tongue", ("FA8085", 0.0, 0.46, 0.089), _ball((0, 0, 0), (0.797, 0.237, 0.496), 22))


@lru_cache(maxsize=1)
def meshes():
    """Build the shared, immutable-by-convention material groups once per render."""
    m = _Parts()
    for build in (_stars, _moon, _pocket, _kitten):
        build(m)
    return m.parts


def _hold(out, frame, *keys):
    for k in keys:
        out[k] = frame


def _lights(out, t, pattern, power=1):
    for j, (x, y, z, r) in enumerate(pattern):
        p = t * (2.45 + 0.13 * j) + j * 4.39
        size = r * (0.77 + 0.23 * sin(p)) * power
        if size > 0.015:
            out["light" + str(j)] = _frame(
                x, y, z + 0.48 * cos(0.76 * p), roll=13 * sin(0.64 * p), scale=size
            )


def _visitor(out, pose, blink):
    _hold(out, pose, "sun", "grin", "cheeks")
    for j, x in enumerate(_STAR_EYES):
        f = pose @ _frame(x, -2.637, 0.394, yaw=x * 8.2)
        s = str(j)
        if blink < 0.78:
            _hold(out, f @ _s(1, 1, 1 - blink), "look" + s, "glint" + s)
        else:
            _hold(out, f, "wink" + s)


def _riddle(out, t):
    moon = _frame(-7.21, 1.42, 1.17 + 0.47 * sin(t * 1.64), tilt=6, roll=-11 + 4 * sin(t * 1.15), yaw=7)
    _hold(out, moon, "lune", "moon_lash", "moon_rose")
    out["mist"] = _frame(
        -8.24 + 1.06 * cos(t * 0.77), -1.92, -7.58 + 0.36 * sin(1.52 * t), roll=-4, scale=1.12
    )
    # A tiny light comes over the moon's edge, then resolves into a face.
    rise = _curve(2.22, 3.50, t)
    a = _curve(0.2, 2.46, t)
    b = _pulse(t, 3.42, 0.42)
    f = _frame(
        1.9 + 5.5 * a + 0.91 * sin(t * 1.32),
        -0.27 - 1.35 * rise,
        -3.4 + 9.1 * sin(pi * 0.78 * a) - 2.51 * rise + 0.67 * sin(t * 2.02),
        tilt=7,
        yaw=-9 + 7 * sin(t * 1.64),
        roll=-29 + 28 * rise + 7.8 * sin(t * 2.48),
        scale=0.15 + 0.954 * rise + 0.072 * b,
    )
    _visitor(out, f, max(_pulse(t, 4.58, 0.123), _pulse(t, 6.82, 0.135)))
    _lights(
        out,
        t,
        [
            (-15.89, 0, 8.43, 1.17),
            (-1.4, 0.3, 9.92, 0.83),
            (15.63, 1, 5.8, 1.07),
            (1, 1, -8.81, 0.85),
            (14.75, 1, -7.52, 0.72),
            (-16.93, 0, 4.5, 0.62),
            (-4, 2, 7.42, 0.82),
            (10.75, 1, 10.27, 0.89),
            (5.66, 0, -9, 0.58),
        ],
    )


def _story(out, t):
    fall = _curve(0.82, 1.92, t)
    up = _curve(2.44, 3.65, t)
    hint = _pulse(t, 2.26, 0.22)
    bop = _pulse(t, 1.928, 0.31)
    spring = _pulse(t, 2.18, 0.27)
    # Match the rim and its lining as they absorb the falling star.
    bag = _frame(0, 0, -0.23 - 0.68 * bop + 0.17 * spring, roll=1.17 * sin(1.64 * t) + 2 * bop)
    bag = bag @ _s(0.87 + 0.043 * bop, 0.955 + 0.027 * bop, 1.012 - 0.055 * bop)
    _hold(out, bag, "pouch", "cuff", "edge", "stitches", "badge", "enamel", "pin")
    x = 4.6 * (1 - fall) + 1.05 * sin(2.46 * t) * (1 - up) + 0.59 * sin(2.2 * t) * up
    z = (
        6.26
        + 0.85 * sin(3.5 * t) * (1 - fall)
        - 11.21 * fall
        + 0.54 * hint
        + 8.81 * up
        + 0.63 * _pulse(t, 3.6, 0.52)
    )
    size = 0.543 + 0.403 * up
    p = _frame(
        x,
        0,
        z + 0.17 * sin(3 * t),
        tilt=6,
        yaw=8.75 * sin(1.67 * t),
        scale=size,
        roll=-15 + 32 * fall - 15 * up + 6 * sin(2.95 * t),
    )
    squint = max(
        _pulse(t, 1.62, 0.37),
        _pulse(t, 3.82, 0.16),
        _pulse(t, 5.69, 0.19),
        _pulse(t, 5.97, 0.15),
        _pulse(t, 7.41, 0.167),
    )
    _visitor(out, p, squint)
    # Reach from the rising star first, then curl each paw over the hem.
    for i, sign in enumerate((-1, 1)):
        k = _curve(2.97 + i * 0.14, 3.45 + i * 0.14, t)
        if k > 0.015:
            elbow = np.linalg.solve(bag, p @ [sign * 2.51, -1.12, -2.38, 1])[:3]
            dst = np.array([sign * 3.15, -0.93, 1.77])
            anchor = (1 - k) * elbow + k * dst + [0, 0, 4.16 * k * (1 - k)]
            out["mitten" + str(i)] = bag @ _t(*anchor) @ _s(k) @ _t(0.2 * sign, 0.93, -1.77)
    _lights(
        out,
        t,
        [
            (-13.3, 0.3, 5.63, 1.38),
            (14.1, 0, 1.8, 0.92),
            (-5.3, 1, 9.93, 0.88),
            (-15.4, 0.5, -1.9, 0.8),
            (11.28, 0.25, 7.47, 1.05),
            (16.3, 2, -4, 0.74),
            (13.51, 1, 5.61, 0.76),
            (-8.0, 2, 8.1, 0.58),
            (-16.17, 0.3, 2.78, 0.76),
        ],
    )


def _cat(out, t):
    breath = sin(2.54 * t)
    stretch = _curve(2.25, 3.55, t) * (1 - _curve(4.03, 5.18, t))
    peek = _curve(3.04, 3.79, t) * (1 - _curve(6.22, 6.85, t))
    mew = max(_pulse(t, 5.56, 0.43), 0.66 * _pulse(t, 5.99, 0.25))
    opening = max(0.0, peek * (1 - stretch * 0.72) - _pulse(t, 4.63, 0.145) - 0.81 * mew)
    _hold(out, np.eye(4), "pillow", "piping", "haunch", "haunch_marks", "heel")
    _hold(
        out,
        _t(2.85, 1.36, -2.36 + 0.12 * breath + 0.42 * stretch)
        @ _s(1, 1, 1 + 0.032 * breath + 0.105 * stretch),
        "trunk",
        "back",
    )
    tail = _frame(
        7.37,
        1.63,
        -2.5,
        roll=-3 + 9 * sin(t * 2.15) - 9 * stretch,
        yaw=11 * sin(2.25 * t),
        tilt=7 * cos(1.71 * t),
    )
    _hold(out, tail, "curl", "tail_tip", "tail_stripes")
    # A relaxed paw slides forward as the shoulders stretch. Both return
    # to the pillow, while the eyes and ears react independently to the mew.
    for j, sign in enumerate((-1, 1)):
        side = str(j)
        paw = _frame(
            -3.22 + sign * (3.95 + 0.8 * stretch),
            -5.02 - 1.62 * stretch,
            -5.47 - 0.41 * stretch - 0.115 * peek + 0.10 * sign,
            yaw=sign * (8.3 + 7.4 * stretch),
        )
        _hold(out, paw, "paw" + side, "leg" + side, "toes" + side)

    head = _frame(
        -4.27 - 0.72 * stretch,
        -1.42 - 0.83 * stretch,
        -1.17 + 0.122 * breath + 0.76 * peek + 0.7 * mew,
        tilt=6.4 + 6 * peek + 5.2 * mew,
        roll=-6.9 + 8.47 * peek + 3.54 * sin(1.37 * t),
        yaw=5.71 * cos(1.74 * t) - 3,
    )
    _hold(out, head, "face", "forehead", "snout", "tabby0", "tabby1", "pink0", "pink1")
    for i, sign in enumerate((-1, 1)):
        k = str(i)
        twitch = _pulse(t, 1.4 + i * 0.25, 0.162) + _pulse(t, 5.41 + i * 0.24, 0.19)
        ear = head @ _frame(
            4.03 * sign, 0.04, 3.44, roll=sign * (4 + 9 * twitch - 4 * peek), yaw=-sign * 12
        )
        _hold(out, ear, "ear" + k, "petal" + k)
        eye = head @ _frame(2.84 * sign, -4.121, 0.21, yaw=sign * 16)
        if opening > 0.32:
            _hold(out, eye @ _s(1, 1, opening), "wide" + k, "eye_spark" + k)
        else:
            _hold(out, eye, "doze" + k)
        _hold(out, head @ _t((1.06 + 0.33 * mew) * sign, -4.419, -1.48 + 0.21 * mew), "muzzle" + k)
        _hold(out, head @ _rot(1, -sign * (2 * breath + 3.5 * mew)), "whisk" + k)
    _hold(out, head @ _t(0, -3.98, -2.02 - 1.16 * mew), "jaw")
    if mew > 0.067:
        _hold(
            out,
            head @ _t(0, -4.995, -1.34 - 1.13 * mew) @ _s(0.86 + 0.14 * mew, 1, 0.08 + 0.92 * mew),
            "open",
        )
        _hold(out, head @ _t(0, -5.51, -1.32 - 1.84 * mew) @ _s(1, 1, mew), "tongue")
    else:
        _hold(out, head, "smile")
    _lights(
        out,
        t,
        [
            (-15.61, 0, 5.86, 0.99),
            (4.92, 1.8, 7.82, 1.03),
            (16.48, 1, 7.55, 0.75),
            (-1.86, 1, 9.92, 0.63),
            (-14.67, 0.2, -0.84, 0.49),
            (7, 1, 5.14, 0.89),
            (-12.54, 1, 8.44, 0.73),
            (15.66, 2, -4.9, 0.68),
            (-16.83, 0.5, 2.53, 0.62),
        ],
        0.69 + 0.36 * peek,
    )


def pose(kind, t):
    """Return the visible transforms for riddle, story or cat at local time 0 ≤ t < 8 s."""
    parts = {}
    {"riddle": _riddle, "story": _story, "cat": _cat}[kind](parts, t)
    # Ease in behind the dialogue titles. The camera is free to orbit the set.
    reveal = _curve(0.0, 0.55, t)
    stage = _frame(0, 0, -1.45 * (1 - reveal), scale=0.82 + 0.18 * reveal)
    return {name: np.asarray(stage @ frame, np.float32) for name, frame in parts.items()}
