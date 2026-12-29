"""Native PCB and Gerber circular strokes. Units are mm, mathematical Y-up."""

from dataclasses import dataclass
import math
import re

# The 4.5 Gerber grid is 10 nm. A finer chord tolerance bounds the
# centreline tessellation error separately from precision of the exported I/J.
SAG_MM = 0.000001
GRID_MM = 1e-5
ARC_CMD = re.compile(r"G0([23])X(-?\d+)Y(-?\d+)I(-?\d+)J(-?\d+)D01\*")


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def invert(p):
    return p[0], -p[1]


@dataclass(frozen=True)
class Arc:
    start: tuple
    end: tuple
    center: tuple
    sweep: float

    @property
    def radius(self):
        return math.dist(self.start, self.center)

    @property
    def radial_error(self):
        return abs(self.radius - math.dist(self.end, self.center))

    @property
    def length(self):
        return self.radius * abs(self.sweep)

    def at(self, t):
        a = self.sweep * t
        dx = self.start[0] - self.center[0]
        dy = self.start[1] - self.center[1]
        return (
            self.center[0] + dx * math.cos(a) - dy * math.sin(a),
            self.center[1] + dx * math.sin(a) + dy * math.cos(a),
        )

    def points(self):
        r = self.radius
        check(r > 0 and abs(self.sweep) > 0 and abs(self.sweep) <= math.tau, self)
        step = min(math.pi / 12, 4 * math.asin(math.sqrt(min(1, SAG_MM / (2 * r)))))
        n = max(2, math.ceil(abs(self.sweep) / step))
        check(n <= 200000, ("unreasonable arc", self))
        # Retain exact Gerber D01 endpoint, including grid rounding.
        return [self.start, *(self.at(i / n) for i in range(1, n)), self.end]

    def reverse(self):
        return Arc(self.end, self.start, self.center, -self.sweep)


def gerber_arc(s, prev):
    """G75 multi-quadrant, signed start-relative I,J. Require full 4.5 commands."""
    m = ARC_CMD.fullmatch(s)
    check(m is not None and prev is not None, ("unsupported interpolation", s, prev))
    mode, x, y, i, j = map(int, m.groups())
    end = x / 1e5, y / 1e5
    center = prev[0] + i / 1e5, prev[1] + j / 1e5
    check((i or j) and end != center, ("degenerate Gerber arc", s))

    def arg(p):
        return math.atan2(p[1] - center[1], p[0] - center[0])

    sign = -1 if mode == 2 else 1
    sweep = sign * (
        (sign * (arg(end) - arg(prev))) % math.tau if end != prev else math.tau
    )
    a = Arc(prev, end, center, sweep)
    check(
        0 < abs(sweep) and a.radial_error < 0.0000301,
        ("arc radius inconsistent", s, a, a.radial_error),
    )
    return a


def by_sweep(p, q, sweep):
    """Reconstruct true centre from a signed native angle (radians), never from the chord alone."""
    check(p != q and 0 < abs(sweep) < math.tau, ("invalid signed sweep", p, q, sweep))
    factor = 0.5 / math.tan(sweep / 2)
    x, y = p
    u, v = q
    center = ((x + u) / 2 - (v - y) * factor, (y + v) / 2 + (u - x) * factor)
    a = Arc(p, q, center, sweep)
    check(math.dist(a.at(1), q) < 1e-8, ("bad native arc", a))
    return a
