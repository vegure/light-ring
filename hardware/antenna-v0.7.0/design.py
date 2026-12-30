"""V0.7.0 optional RF assembly. mm, LED-side view; apply no edits to the board or housing."""

import argparse
import csv
from itertools import combinations
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
import json
import math
import re
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.Geom import Geom_BSplineCurve
from OCP.TColgp import TColgp_Array1OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
from OCP.gp import gp_Pnt
from scipy.interpolate import BSpline

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STEP = ROOT / "enclosure/product/v0.6.10/output/step/light-ring-closed.step"
EDA = ROOT / "hardware/lceda/verification"
FLOOR = -8.60
PITCH = 29.0
T = math.radians(PITCH)
C, S = math.cos(T), math.sin(T)
A = np.array((-4.5, 20.9, -3.45))  # U6 mating axis / cable height estimate
U = np.array((-math.cos(math.radians(19)), -math.sin(math.radians(19)), 0.0))
RADIUS = 0.405
FPC = np.array((26.12, 2.20, -3.86))  # inboard edge, middle of its length, bonded face
WIDTH = np.array((C, 0, -S))
NORM = np.array((S, 0, C))
E = FPC + WIDTH + 0.65 * NORM + [0, 3.30, 0]  # braid cutback estimated from vendor figure
PAD_AT = (5.0, 6.9, 9.4, 11.0)


# Cubic B-spline poles, knots every unit on 0..15. First & last legs are straight.
# Length variation moves the two inner folds and the tape positions. Preserve
# both launch directions, the 10.75 mm final straight, and the solder relief.
def route(mm):
    with (HERE / "poles.csv").open() as f:
        table = list(csv.DictReader(f))
    middle = [[float(row[f"x{mm}"]), float(row[f"y{mm}"]), float(row["z"])] for row in table]
    knots = np.r_[np.zeros(3), np.arange(16), np.repeat(15, 3)]
    controls = [A + 4.2 * U, A + 6.25 * U, *middle, E + [0, 13.65, 0], E + [0, 10.75, 0]]
    return BSpline(knots, np.array(controls), 3)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fixed():
    """Read the immutable total assembly as individual named groups."""
    with (EDA / "placements.csv").open() as f:
        cpl = {r["Reference"]: r for r in csv.DictReader(f)}
    u = cpl["U6"]
    require(u["MPN"] == "ESP32-S3-MINI-1U-N8" and u["Side"] == "Bottom", "wrong module")
    x, y = float(u["X_mm"]) - 100, float(u["Y_mm"]) + 100
    # Pin 1 left/below, pin 16 left/above. This is a reflection in Y.
    with (EDA / "independent-d/pads.csv").open() as f:
        pads = {r[1]: [float(r[4]) - 100, float(r[5]) + 100] for r in csv.reader(f) if r[0] == "U6"}
    require(
        np.allclose([pads["1"], pads["16"], pads["31"]], [[-7, 21.05], [-5.95, 34], [7, 32.95]]),
        "check board reflection",
    )
    require(np.allclose(A[:2], [x - 7.7 + 3.2, y - 7.7 + 1.6]), "socket axis")
    products = re.findall(r"= PRODUCT\('([^']+)'", STEP.read_text())
    assembly = cq.importers.importStep(str(STEP)).val()
    (group,) = list(assembly)
    require(products[3::2] == [p + "_part" for p in products[2::2]], "STEP group names")
    parts = dict(zip(products[2::2], list(group), strict=True))
    mesh_paths = sorted((ROOT / "assembly-mesh/scene").glob("*.stl"))
    require(
        set(parts) == {p.stem for p in mesh_paths} and len(parts) == 47 and len(group.Solids()) == 879,
        "STEP group count",
    )
    # All coordinates inherited from parent assembly. Confirm STL/STEP registration by bounds.
    for p in mesh_paths:
        stl = np.memmap(
            p, dtype=[("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("rgb", "<u2")], mode="r", offset=84
        )
        pts = stl["v"].reshape((-1, 3))
        b = parts[p.stem].BoundingBox()
        measured = np.r_[pts.min(axis=0), pts.max(axis=0)]
        expected = [b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax]
        require(np.max(np.abs(measured - expected)) < 0.025, p.stem + " STEP registration")
    b = parts["module"].BoundingBox()
    require(
        np.allclose(
            [b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax], [-7.7, 7.7, 19.3, 34.7, -4.90, -1.60]
        ),
        "U6 bounds",
    )
    # The 3.30 mm U6 cuboid in the v0.6.10 viewer covers the socket itself.
    # Replace ONLY the socket corner in memory. Extra cuboid height elsewhere retained.
    parts["module"] = parts["module"].cut(cq.Solid.makeBox(5.1, 3.4, 3.60, (-8, 19, -6)))
    return parts


def curve_metrics(line, mm):
    t = np.linspace(0, 15, 15001)
    pts = line(t)
    v = line(t, 1)
    speed = np.linalg.norm(v, axis=1)
    rad = speed**3 / np.linalg.norm(np.cross(v, line(t, 2)), axis=1)
    require(rad.min() > 4.30, "coax radius")
    pts = np.vstack([A, pts, E])
    length = np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
    require(abs(length - mm) < 0.01, "cable length")
    return dict(
        length_mm=round(length, 4),
        min_sampled_radius_mm=round(rad.min(), 4),
        radius_samples=len(t),
        socket_axis=A.round(4).tolist(),
        termination_mm=E.round(4).tolist(),
    )


def sweep(line):
    """Use the exact same cubic B-spline for the B-rep and curvature check."""
    poles = TColgp_Array1OfPnt(1, len(line.c))
    knots = TColStd_Array1OfReal(1, 16)
    multiplicities = TColStd_Array1OfInteger(1, 16)
    for i, p in enumerate(line.c):
        poles.SetValue(i + 1, gp_Pnt(*p))
    for i in range(16):
        knots.SetValue(i + 1, float(i))
        multiplicities.SetValue(i + 1, 4 if i in (0, 15) else 1)
    spline = cq.Edge(
        BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(poles, knots, multiplicities, 3, False)).Edge()
    )
    # Start at 3.0, as the first 3 mm are included in the plug envelope.
    start = tuple(A + 3.0 * U)
    edges = [
        cq.Edge.makeLine(start, tuple(line.c[0])),
        spline,
        cq.Edge.makeLine(tuple(line.c[-1]), tuple(E)),
    ]
    wire = cq.Wire.assembleEdges(edges)
    profile = cq.Wire.makeCircle(RADIUS, start, tuple(U))
    tube = cq.Solid.sweep(profile, [], wire)
    mass = GProp_GProps()
    BRepGProp.VolumeProperties_s(tube.wrapped, mass, 1e-6)
    require(
        tube.isValid() and abs(mass.Mass() - wire.Length() * math.pi * RADIUS**2) < 0.001, "coax sweep"
    )
    return tube


def block(x, y, z, dx, dy, dz):
    return cq.Solid.makeBox(dx, dy, dz, (x, y, z))


def datum(line, t):
    p = line(t)
    dx, dy = line(t, 1)[:2]
    return p, math.degrees(math.atan2(dy, dx))


def make(line):
    """Each body is a purchase or cutting envelope; yellow tapes are occupied volume limits."""
    parts = {}
    # Max 2.15 wide connector, keepouts to 2.20 wide and 1.60 tall, 3 mm from axis.
    pivot = (*A[:2], 0)
    b = block(A[0], A[1] - 0.65, -4.0, 3, 1.3, 1.6).rotate(pivot, (*A[:2], 1), 199)
    parts["plug"] = cq.Solid.makeCylinder(1.10, 1.60, (*A[:2], -4)).fuse(b)
    parts["coax"] = sweep(line)
    parts["radiator"] = (
        block(0, -12.5, 0, 9, 25, 0.245).rotate((0, 0, 0), (0, 1, 0), PITCH).translate(tuple(FPC))
    )
    # Cable axis runs at h=.650 above the bonded back of a .245 stack.
    parts["joint"] = (
        block(0.1, -0.7, 0.245, 2.10, 4.0, 1.15)
        .rotate((0, 0, 0), (0, 1, 0), PITCH)
        .translate(tuple(FPC))
    )
    # Dielectric slope. 9472LE underneath, FPC adhesive included in the radiator.
    pts = profile()
    (x1, base), (x2, _), (_, z2), _ = pts
    parts["saddle"] = cq.Workplane("XZ", origin=(0, 11, 0)).polyline(pts).close().extrude(18).val()
    parts["bond"] = block(x1, -7, FLOOR, x2 - x1, 18, 0.132)
    require(z2 - base > 0.60, "saddle thin edge")
    for i, t in enumerate(PAD_AT, 1):
        p, deg = datum(line, t)
        require(abs(p[2] - RADIUS - FLOOR - 1.1) < 1e-5, "support level")

        def oriented(z0, h):
            return (
                block(-1, -2.5, z0, 2, 5, h)
                .rotate((0, 0, 0), (0, 0, 1), deg)
                .translate((p[0], p[1], 0))
            )

        parts["support" + str(i)] = oriented(FLOOR, 1.1)
        # A 2x5 footprint, 0.98 above the foam, including a recess for cable.
        parts["wrap" + str(i)] = oriented(FLOOR + 1.1, 0.98).cut(parts["coax"])
    for k, v in parts.items():
        require(v.isValid() and len(v.Solids()) == 1, k + " invalid")
    return parts


def bbox(obj):
    b = obj.BoundingBox()
    return [(b.xmin, b.xmax), (b.ymin, b.ymax), (b.zmin, b.zmax)]


def verify(old, extra, line, mm):
    """Envelopes that do not touch by construction must leave a finite gap."""
    results = curve_metrics(line, mm)
    bound = {k: bbox(v) for k, v in (old | extra).items()}
    count = dict(nominal_pairs=0, internal_pairs=0, exact_distances=0, contact_booleans=0)
    contact = {("plug", "module"), ("bond", "rear"), *((f"support{i}", "rear") for i in range(1, 5))}
    internal_contacts = {
        ("plug", "coax"),
        ("coax", "joint"),
        ("coax", "radiator"),
        ("radiator", "joint"),
        ("radiator", "saddle"),
        ("saddle", "bond"),
    }
    for i in range(1, 5):
        internal_contacts.update(
            [("coax", f"support{i}"), ("coax", f"wrap{i}"), (f"support{i}", f"wrap{i}")]
        )
    near = {}

    def pair(k, o, j, p, internal=False):
        low = math.sqrt(sum(max(x - b, a - y, 0) ** 2 for (x, y), (a, b) in zip(bound[k], bound[j])))
        count["internal_pairs" if internal else "nominal_pairs"] += 1
        if low > 1.25 and (k, j) not in {("radiator", "electronics"), ("radiator", "lead_j2")}:
            return
        gap = o.distance(p)
        count["exact_distances"] += 1
        if (k, j) in (internal_contacts if internal else contact):
            require(gap < 1e-5, f"broken contact {k}/{j}: {gap}")
            common = sum(abs(s.Volume()) for s in o.intersect(p).Solids())
            require(common < 1e-5, f"interference {k}/{j}: {common}")
            count["contact_booleans"] += 1
        else:
            require(gap > 1e-4, f"unexpected contact {k}/{j}")
            if not internal and gap < 1.7:
                near[f"{k}/{j}"] = round(gap, 4)

    for k, o in extra.items():
        for j, p in old.items():
            pair(k, o, j, p)
    for (k, o), (j, p) in combinations(extra.items(), 2):
        pair(k, o, j, p, True)
    require(count["contact_booleans"] == len(contact) + len(internal_contacts), "contact count")
    # Reserve ±0.50 mm X/Y for the battery envelope, do not let it grow into RF fixtures.
    pack = block(-28.25, -17.1, -8.45, 54.0, 35.0, 6.6)
    pack_gaps = {k: round(obj.distance(pack), 4) for k, obj in extra.items()}
    require(min(pack_gaps.values()) > 0.35, "battery envelope")
    # Horizontal pull tabs + vertical exits from v0.6.10/design.py::shim_zones.
    slots = cq.Compound.makeCompound(
        [
            block(-20.50, 5.25, -2.25, 57.35, 1.10, 0.65),
            block(36.85, 5.25, -2.25, 0.44, 1.10, 14.25),
            block(-36.85, -6.35, -2.25, 57.35, 1.10, 0.65),
            block(-37.29, -6.35, -2.25, 0.44, 1.10, 14.25),
        ]
    )
    pull_gap = min(obj.distance(slots) for obj in extra.values())
    require(pull_gap > 0.30, "RF1 collides with assembly aids")
    # Same conservative envelopes as the reference STEP, explicitly keyed to CPL.
    component_gaps = {}
    with (EDA / "placements.csv").open() as f:
        for row in csv.DictReader(f):
            if row["Reference"] in {"C10", "C16"}:
                cap = block(float(row["X_mm"]) - 101, float(row["Y_mm"]) + 99.375, -3.05, 2, 1.25, 1.45)
                component_gaps[row["Reference"]] = round(extra["coax"].distance(cap), 4)
    require(
        set(component_gaps) == {"C10", "C16"} and min(component_gaps.values()) > 0.35, "coax / MLCC"
    )
    # Small-angle shifts of the whole radiator only. Independent dry-fit gauges,
    # not a tolerance guarantee on the final assembly or a deformed cable model.
    from itertools import product

    corner = []
    for dx, dz, da in product((-0.10, 0.10), (-0.08, 0.08), (-0.4, 0.4)):
        moved = extra["radiator"].rotate(tuple(FPC), tuple(FPC + [0, 1, 0]), da).translate((dx, 0, dz))
        gap = min(
            moved.distance(obj) for obj in [old["rear"], pack, old["electronics"], old["lead_j3"]]
        )
        corner.append(gap)
    require(min(corner) > 0.15, "FPC gauges")
    require(min(near[k] for k in ("coax/electronics", "radiator/rear")) > 0.35, "C10 / sidewall")
    require(near["coax/module"] > 0.5, "socket height")
    # Confirm the five tape bases rest on full, continuous contact patches.
    for key in ["bond", *(f"support{i}" for i in range(1, 5))]:
        area_probe = extra[key].translate((0, 0, -0.05))
        footprint = 90 if key == "bond" else 10
        measured = sum(abs(s.Volume()) for s in area_probe.intersect(old["rear"]).Solids())
        require(abs(measured - 0.05 * footprint) < 1e-5, key + " adhesion footprint")
    results.update(count)
    results.update(
        old_groups=len(old),
        old_solids=sum(len(o.Solids()) for o in old.values()),
        attachment_groups=len(extra),
        near_mm=near,
        oversize_battery_min_mm=min(pack_gaps.values()),
        shim_path_min_mm=round(pull_gap, 4),
        capacitor_clearance_mm=component_gaps,
        tape_contacts=5,
        radiator_gauge_corners=len(corner),
        radiator_gauge_min_mm=round(min(corner), 4),
    )
    return results


def profile():
    x1, x2 = 28.0, 33.0
    base = FLOOR + 0.132

    def z(x):
        return FPC[2] - (x - FPC[0]) * math.tan(T)

    return [(x1, base), (x2, base), (x2, z(x2)), (x1, z(x1))]


def ordered_styles(text):
    """OCC 7.7 appends colour entities in pointer order. Number the same graph by shape."""
    kind = "MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION"
    base = text.index(kind)
    first = text.rindex("\n", 0, base) + 1
    prefix = text[:first]
    section, end = text[first:].split("ENDSEC;")
    styles = {}
    for row in section.split(";"):
        if row.strip():
            key, expr = row.strip().split(" = ", 1)
            styles[key] = expr
    roots = [i for i, s in styles.items() if s.startswith(kind)]
    require(len(roots) == 14 and root_free(prefix, styles), "unexpected colour graph")
    next_id = min(int(k[1:]) for k in styles)
    ids = {}

    def visit(i):
        if i in styles and i not in ids:
            ids[i] = f"#{next_id + len(ids)}"
            for child in re.findall(r"#\d+", styles[i]):
                visit(child)

    for i in sorted(roots, key=lambda k: int(re.findall(r"#(\d+)", styles[k])[-1])):
        visit(i)
    require(ids.keys() == styles.keys(), "unreachable STEP style")
    rows = []
    for k, v in ids.items():
        expr = re.sub(r"#\d+", lambda m: ids.get(m[0], m[0]), styles[k])
        rows.append(f"{v} = {expr};\n")
    return prefix + "".join(rows) + "ENDSEC;" + end


def root_free(prefix, styles):
    return not styles.keys() & set(re.findall(r"#\d+", prefix))


def solids(path, parts):
    from cadquery.occ_impl.exporters.assembly import exportAssembly

    model = cq.Assembly(name="Light Ring v0.7.0 RF1")
    colors = {
        "radiator": "158875",
        "coax": "EC8137",
        "joint": "C38F45",
        "plug": "CBA053",
        "saddle": "A9BEC3",
        "bond": "68A7AD",
    }
    for k, part in parts.items():
        color = colors.get(k, "C6D9DB" if k.startswith("support") else "B68432")
        col = cq.Color(*(v / 255 for v in bytes.fromhex(color)))
        model.add(part, name=k, color=col)
    require(exportAssembly(model, str(path)), "STEP export")
    # No source paths in the artifact. A fixed timestamp avoids incidental drift.
    txt = path.read_text()
    txt, n = re.subn(r"[12]\d{3}-\d\d-\d\dT\d\d:\d\d:\d\d", "2000-01-01T00:00:00", txt)
    require(n == 1, "STEP timestamp")
    path.write_text("\n".join(line.rstrip() for line in ordered_styles(txt).splitlines()) + "\n")
    replay = cq.importers.importStep(str(path)).val()
    require(replay.isValid() and len(replay.Solids()) == len(parts), "STEP readback")
    (payload,) = list(replay)
    for (k, source), body in zip(parts.items(), list(payload), strict=True):
        require(np.allclose(bbox(body), bbox(source), atol=0.001, rtol=0), k + " STEP bounds")
        for s in [source, body]:
            g = GProp_GProps()
            BRepGProp.VolumeProperties_s(s.wrapped, g, 1e-6)
            if s is source:
                reference = g.Mass()
            else:
                require(abs(g.Mass() - reference) < 0.001, k + " STEP volume")


def draw(out, report, line, mm):
    import drawing

    t = np.linspace(0, 15, 301)
    points = np.vstack((A, line(t), E)).tolist()
    pads = []
    for loc in PAD_AT:
        p, angle = datum(line, loc)
        pads.append((*p[:2], angle))
    suffix = "" if mm == 100 else f"-{mm}"
    with (out / f"route{suffix}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["station", "x_mm", "y_mm", "z_mm", "tape_axis_deg"])
        for i, p in enumerate(points):
            w.writerow(
                [
                    "axis" if i == 0 else "breakout" if i == len(points) - 1 else i,
                    *[f"{v:.6f}" for v in p],
                    "",
                ]
            )
        for i, loc in enumerate(PAD_AT, 1):
            p, angle = datum(line, loc)
            w.writerow([f"T{i}", *[f"{v:.6f}" for v in [*p, angle]]])
    drawing.template(out / f"RF1{suffix}.dxf", points, pads, profile(), FPC, PITCH)
    if mm == 100:
        drawing.diagram(
            out / "RF1.svg",
            points=points,
            pads=pads,
            fpc=FPC,
            port=A,
            joint=E,
            profile=profile(),
            angle=PITCH,
            metrics=report,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Write accessory drawings and geometry to a new directory"
    )
    args = parser.parse_args()
    old = fixed()
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=False)
    for mm in (100, 98, 102):
        line = route(mm)
        parts = make(line)
        report = verify(old, parts, line, mm)
        name = "fit.json" if mm == 100 else f"fit-{mm}.json"
        body = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
        print(
            f"{mm} mm    Rmin {report['min_sampled_radius_mm']:.3f} mm    {report['nominal_pairs'] + report['internal_pairs']} pairs"
        )
        if args.out is not None:
            draw(args.out, report, line, mm)
            if mm == 100:
                solids(args.out / "RF1.step", parts)
            (args.out / name).write_text(body)
        else:
            require(body == (HERE / "output" / name).read_text(), "published fit data changed")


if __name__ == "__main__":
    main()
