"""Gerber/Excellon subset used only by Light Ring v0.6.10. Requires Shapely 2."""

from arcgeom import gerber_arc
import re
from collections import Counter, defaultdict

from shapely import MultiPoint, Point, Polygon, LineString, box
from shapely.affinity import rotate, translate


def require(test, detail):
    if not test:
        raise ValueError(detail)


def aperture(kind, args):
    if kind == "C":
        return Point(0, 0).buffer(args[0] / 2, quad_segs=48)
    if kind == "O":
        x, y = args
        r = min(args) / 2
        return LineString([(r - x / 2, r - y / 2), (x / 2 - r, y / 2 - r)]).buffer(
            r, quad_segs=48
        )
    if kind in ("R", "Rect"):
        x, y = args[:2]
        return rotate(
            box(-x / 2, -y / 2, x / 2, y / 2), args[2] if len(args) > 2 else 0
        )
    if kind == "RoundRect":
        d, x, y, u, v = args
        return MultiPoint([(x, y), (u, v), (-x, -y), (-u, -v)]).convex_hull.buffer(
            d / 2, quad_segs=48
        )
    if kind == "PolygonMacro1":
        return Polygon(list(zip(args[::2], args[1::2])))
    raise ValueError((kind, args))


def read_layer(path, counts=None):
    text = path.read_text()
    require("%FSLAX45Y45*%" in text and "%MOMM*%" in text and "%LPC" not in text, path)
    tools = {}
    for k, kind, values in re.findall(r"%ADD(\d+)(\w+),?([-0-9.X]*)\*%", text):
        if kind == "PolygonMacro1":
            vals = re.search(r"%AMPolygonMacro1\*4,1,\d+,(.*?)\*%", text)[1]
            args = list(map(float, vals.split(",")[:-1]))
        else:
            args = list(map(float, values.split("X")))
        tools[k] = (aperture(kind, args), args[0] / 2 if kind == "C" else None)
    counts = Counter() if counts is None else counts
    prev = shape = radius = None
    multi = False
    group, parts, region = "", defaultdict(list), None
    for line in text.splitlines():
        if m := re.match(r"G04 (\w+) Start", line):
            group = m[1]
        elif line == "G75*":
            multi = True
        elif line == "G74*":
            raise ValueError("single-quadrant interpolation not supported")
        elif line.startswith(("G02", "G03")):
            require(
                multi and prev is not None, ("G75, initial coordinate required", line)
            )
            arc = gerber_arc(line, prev)
            points = arc.points()
            counts[group + "_" + line[:3]] += 1
            if region is not None:
                require(region and region[-1] == prev, ("arc outside contour", line))
                region.extend(points[1:])
            else:
                require(
                    group in ("Track", "Circle") and radius is not None,
                    ("unexpected arc", group, line),
                )
                # Buffer the real arc centreline, never interpolate with a single chord.
                parts[group].append(LineString(points).buffer(radius, quad_segs=256))
            prev = arc.end
        elif line == "G36*":
            region = []
        elif line == "G37*":
            require(len(region) > 2, "empty contour")
            # Native outlines sometimes retrace a zero-width bridge to a void.
            parts[group].append(Polygon(region).buffer(0))
            region = None
        elif m := re.fullmatch(r"(?:G54)?D(\d+)\*", line):
            shape, radius = tools[m[1]]
        elif m := re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D0([123])\*", line):
            p = (int(m[1]) / 1e5, int(m[2]) / 1e5)
            if region is not None:
                require(
                    m[3] != "3" and (m[3] != "2" or not region),
                    "unexpected contour move",
                )
                region.append(p)
            elif m[3] == "3":
                parts[group].append(translate(shape, *p))
            elif m[3] == "1":
                require(radius is not None, "non-circular trace")
                require(
                    prev is not None and group == "Track",
                    ("unexpected line", group, line),
                )
                counts[group + "_G01"] += 1
                parts[group].append(LineString([prev, p]).buffer(radius, quad_segs=32))
            prev = p
        elif re.search(r"D0[123]\*", line) or line.startswith(("G02", "G03")):
            raise ValueError("unsupported artwork command " + line)
    require(
        region is None
        and set(parts) <= set(["Copper", "Pad", "Track", "Via", "Circle"]),
        list(parts),
    )
    return parts


def holes(file):
    tools = {}
    out = []
    for line in file.read_text().splitlines():
        if m := re.fullmatch(r"T(\d+)C([.\d]+)", line):
            tools[m[1]] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            diameter = tools[m[1]]
        elif line.startswith("X"):
            pts = [
                (float(x), float(y))
                for x, y in re.findall(r"X(-?[.\d]+)Y(-?[.\d]+)", line)
            ]
            require(len(pts) == 1 or (len(pts) == 2 and "G85" in line), line)
            out.append(
                ((Point(pts[0]) if len(pts) == 1 else LineString(pts)), diameter)
            )
    return out
