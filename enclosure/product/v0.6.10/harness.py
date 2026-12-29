"""v0.6.10 insulated power/sensor routes in assembly mm.

Each entry is (outside diameter, tangent polygon, inside-vertex centreline
radii).  A route ends on its own solder envelope, not inside the envelope.
The paths specify the dressed condition, never the cut length or an electrical
rating.  Check the actual SEMITEC leads, splice, strain relief, bend requirements
and 603450 PCM tail against the jig before using a real pack.
"""

import math
import cadquery as cq

TS_X, CE_X = -13.10, 1.10
WIRE_COLOURS = {
    "lead_j2": "DF5242",
    "lead_j3": "30343C",
    "lead_j4": "EA992D",
    "lead_j5": "EFC649",
    "lead_j13": "9B79D8",
    "lead_j14": "65BAD2",
}
OWNER = {
    2: "battery",
    3: "battery",
    4: "ntc_10k",
    5: "ntc_10k",
    13: "ntc_100k",
    14: "ntc_100k",
}
# Joint height includes solder, insulation stop, and the unshown final bond.
JOINT = -3.14
ROUTES = {
    2: (
        0.84,
        [
            (25.25, -11.75, -5.88),
            (28.9, -11.75, -5.88),
            (28.9, -17.79, -5.88),
            (15.50, -17.79, -5.88),
            (9.8, -20.45, -5.88),
            (2.67, -19.34, -5.88),
            (2.67, -19.34, JOINT),
        ],
        [2.65, 2.65, 4, 4, 2.51],
    ),
    3: (
        0.84,
        [
            (25.25, -11.75, -4.55),
            (28.9, -11.75, -4.55),
            (28.9, -17.79, -4.55),
            (13.10, -17.79, -4.55),
            (9.7, -18.36, -5.80),
            (5.75, -18.74, -5.80),
            (5.75, -18.74, JOINT),
        ],
        [2.65, 2.65, 5, 4, 2.50],
    ),
    # SEMITEC 103AT-2, Fig.2 (AT datasheet). 0.5 square pins,
    # pitch 2.54 along Z. 1.00 sweeps include the insulating sleeves.
    4: (
        1.00,
        [
            (-11.0, -17.90, -4.48),
            (-4.51, -17.90, -4.48),
            (-2.60, -19.10, -4.48),
            (-2.60, -19.10, JOINT),
        ],
        [1.85, 1.11],
    ),
    5: (
        1.00,
        [
            (-11.0, -17.90, -7.02),
            (-7.08, -17.90, -7.02),
            (-5.49, -19.42, -7.02),
            (-5.49, -19.42, JOINT),
        ],
        [1.31, 1.28],
    ),
    13: (
        0.35,
        [
            (-0.60, -17.22, -5.75),
            (-10.10, -17.22, -5.75),
            (-10.10, -20.03, -5.75),
            (-12.25, -19.72, -5.75),
            (-12.25, -19.72, JOINT),
        ],
        [0.76, 0.84, 0.99],
    ),
    14: (
        0.35,
        [
            (-0.60, -17.90, -5.75),
            (-7.01, -17.90, -5.75),
            (-8.76, -19.62, -5.75),
            (-8.76, -19.62, JOINT),
        ],
        [1.4, 1.10],
    ),
}


def rounded(vertices, radii):
    """Line/arc centreline, tangent even at out-of-plane transitions."""
    pts = [cq.Vector(v) for v in vertices]
    start = pts[0]
    curves = []
    for a, p, b, r in zip(pts[:-2], pts[1:-1], pts[2:], radii, strict=True):
        u, v = (p - a).normalized(), (b - p).normalized()
        half_angle = u.getAngle(v) * 0.5
        length = r * math.tan(half_angle)
        m = p - u * length
        n = p + v * length
        centre_dir = (v - u).normalized()
        mid = p + centre_dir * (r / math.cos(half_angle) - r)
        if (m - start).dot(u) <= 1.0e-5:
            raise ValueError(f"Adjacent bends run into each other near {p} {m} {start}")
        curves.extend(
            (cq.Edge.makeLine(start, m), cq.Edge.makeThreePointArc(m, mid, n))
        )
        start = n
    if (pts[-1] - start).dot(pts[-1] - pts[-2]) <= 1.0e-5:
        raise ValueError("Overrun at solder end")
    curves.append(cq.Edge.makeLine(start, pts[-1]))
    return cq.Wire.assembleEdges(curves)


def assembly():
    parts, info = {}, {}
    for ref, (od, pts, radii) in ROUTES.items():
        path = rounded(pts, radii)
        tangent = cq.Vector(pts[1]) - cq.Vector(pts[0])
        solid = (
            cq.Workplane(cq.Plane(origin=pts[0], normal=tangent))
            .circle(od / 2)
            .sweep(path)
            .val()
        )
        length = path.Length()
        expected = math.pi * (od / 2) ** 2 * length
        if (
            not solid.isValid()
            or len(solid.Solids()) != 1
            or abs(solid.Volume() - expected) > expected * 1.0e-5
        ):
            raise ValueError(f"Invalid cable J{ref}")
        key = f"lead_j{ref}"
        parts[key] = solid.Solids()[0]
        info[key] = dict(
            outer_mm=od,
            dressed_length_mm=round(length, 4),
            tangent_polygon_mm=pts,
            fillet_radii_mm=radii,
            from_body=OWNER[ref],
            terminal=f"J{ref}",
        )
    return parts, info
