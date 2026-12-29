# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""Read back assembled STLs and production data, or screen a dry-fit worksheet."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import numpy as np
import trimesh

import edgepads as ep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v0.6.3"))
import clearances as c  # noqa: E402

GERBER = c.EDA / "release/LightRing-v0.6.10-Gerber.zip"
CPL = c.EDA / "verification/placements.csv"
FLOAT = 1e-9
XY = 0.20
ANGLE = 0.50
MIN_R = 36.10
PCB_TIED = (
    "parts",
    "solder_mask_openings",
    "top_mask_openings",
    "rt2",
    "via_lands",
    "bottom_legend",
)
RES = 50  # samples per degree
PHI = np.arange(360 * RES) / RES
COS, SIN = np.cos(np.radians(PHI)), np.sin(np.radians(PHI))


def require(flag, message):
    if not flag:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rounded(values):
    return {k: round(float(v), 6) for k, v in values.items()}


def top_mask(text):
    """Bound each rotated top opening by its circumscribed circle."""
    require("%FSLAX45Y45*%" in text and "%MOMM*%" in text, "Review top mask units")
    radii = {}
    for key, kind, dims in re.findall(r"%ADD(\d+)(\w+),([^*]+)\*%", text):
        d = list(map(float, dims.split("X")))
        if kind == "RoundRect":
            radius = d[0] / 2 + max(math.hypot(*d[1:3]), math.hypot(*d[3:]))
        elif kind in ("Rect", "R", "O", "C"):
            radius = math.hypot(*d[:2]) / 2
        else:
            raise ValueError(f"Review top opening {kind}")
        radii[key] = radius
    pads = []
    for line in text.splitlines():
        if sel := re.fullmatch(r"G54D(\d+)\*", line):
            r = radii[sel[1]]
        elif flash := re.fullmatch(r"G01X(\d+)Y(-\d+)D03\*", line):
            pads.append((int(flash[1]) / 1e5 - 100, int(flash[2]) / 1e5 + 100, 0, 0, r))
    require(
        len(pads) == text.count("D03*") == 479 and "D01*" not in text,
        "Review top mask flashes",
    )
    return pads


def service_tool():
    """Temporary guided tool envelope across a measured slot, not an installed layer."""
    radial, tangential, tracking = 0.40, 0.60, 0.08
    # Euclidean sweep of tool corners, including drift and polar curvature.
    drift = math.hypot(XY, XY)
    arc_end = ANGLE + math.degrees(
        math.asin((drift + 0.20 + tracking + tangential / 2) / MIN_R)
    )
    clearance = 0.80 / 2 - radial / 2 - tracking - tangential**2 / (8 * MIN_R)
    local_end = ANGLE + math.degrees(math.asin((tracking + tangential / 2) / MIN_R))
    local_r = ep.BOARD_R - 0.05 + clearance
    min_r = local_r - drift
    require(local_end <= 1.20 and local_r >= 37.05, "Recheck PCB-guided clearances")
    depth = ep.BOARD_T + 0.10 + ep.HEEL + 0.05 + 0.15 + 0.05
    require(
        arc_end <= 1.90 and clearance > 0.10 and min_r >= 36.75 and depth + 0.30 < 3.12,
        "Revise tool envelope",
    )
    return rounded(
        dict(
            radial_mm=radial,
            tangential_mm=tangential,
            tracking_mm=tracking,
            required_end_guard_deg=arc_end,
            required_local_end_deg=local_end,
            pcb_local_guard_deg=1.20,
            pcb_local_inner_mm=37.05,
            section_guard_deg=1.90,
            board_or_wall_gap_min_mm=clearance,
            board_depth_max_mm=depth,
            depth_plus_registration_mm=depth + 0.30,
        )
    )


def obstacles():
    """Add covered via lands and bottom legend to the existing board checks."""
    groups = c._obstacles(gerber=GERBER)
    with ZipFile(GERBER) as z:
        drill = z.read("Drill_PTH_Through.DRL").decode("ascii")
        groups["top_mask_openings"] = top_mask(
            z.read("Gerber_TopSolderMaskLayer.GTS").decode("ascii")
        )
        copper = z.read("Gerber_BottomLayer.GBL").decode("ascii")
        text = z.read("Gerber_BottomSilkscreenLayer.GBO").decode("ascii")
    require(
        "T01C0.30000" in drill and "%FSLAX45Y45*%" in text and "%MOMM*%" in text,
        "Review drill and legend format",
    )
    holes = re.findall(r"X([0-9.]+)Y(-[0-9.]+)", drill.split("%")[1].split("T02")[0])
    vias = copper.split("G04 Via Start*")[1].split("G04 Via End*")[0]
    centres = re.findall(r"G01X(\d+)Y(-\d+)D03\*", vias)
    require(
        len(holes) == len(centres) == 643
        and "%ADD32C,0.5*%" in copper
        and re.findall(r"G54D\d+", vias) == ["G54D32"]
        and {(int(x), int(y)) for x, y in centres}
        == {(round(float(x) * 1e5), round(float(y) * 1e5)) for x, y in holes},
        "Recheck via land size, number or coordinates",
    )
    groups["via_lands"] = [
        (float(x) - 100, float(y) + 100, 0, 0, 0.25) for x, y in holes
    ]
    sizes = {k: float(v) / 2 for k, v in re.findall(r"%ADD(\d+)C,([0-9.]+)\*%", text)}
    legend = groups["bottom_legend"] = []
    polygon = None
    x0 = y0 = rad = None
    for line in text.splitlines():
        if line == "G36*":
            polygon = []
        elif line == "G37*":
            xs, ys = zip(*polygon)
            legend.append(
                (
                    (max(xs) + min(xs)) / 2,
                    (max(ys) + min(ys)) / 2,
                    max(xs) - min(xs),
                    max(ys) - min(ys),
                    0,
                )
            )
            polygon = None
        elif select := re.fullmatch(r"G54D(\d+)\*", line):
            rad = sizes[select[1]]
        elif line.startswith(("G01", "G02", "G03")):
            m = re.fullmatch(
                r"G0([13])X(\d+)Y(-\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*", line
            )
            require(m, f"Unexpected legend command {line}")
            x, y = int(m[2]) / 1e5 - 100, int(m[3]) / 1e5 + 100
            if m[6] == "1":
                require(x0 is not None and rad is not None, "Missing stroke origin")
            if polygon is not None:
                require(m[1] == "1", "Expected linear contour")
                polygon.append((x, y))
            elif m[1] == "3":  # bound full circle, including stroke
                dx, dy = int(m[4]) / 1e5, int(m[5]) / 1e5
                legend.append((x0 + dx, y0 + dy, 0, 0, math.hypot(dx, dy) + rad))
            elif m[6] == "1":
                legend.append(
                    ((x + x0) / 2, (y + y0) / 2, abs(x - x0), abs(y - y0), rad)
                )
            elif m[6] == "3":
                legend.append((x, y, 0, 0, rad))
            x0, y0 = x, y
    require(
        polygon is None and text.count("G36*") == 16 and len(legend) > 1000,
        "Review bottom legend regions",
    )
    # The board-tied items may shift ±XY along each axis. Other envelopes
    # include battery play, are shell-fixed or are broad reserved zones.
    for name in PCB_TIED:
        groups[name] = [
            (x, y, w + 2 * XY, h + 2 * XY, r) for x, y, w, h, r in groups[name]
        ]
    return groups


def stl(path):
    dtype = [("normal", "<f4", 3), ("points", "<f4", (3, 3)), ("attr", "<u2")]
    data = np.fromfile(path, dtype=dtype, offset=84)["points"].astype(float)
    require(
        len(data)
        and np.isfinite(data).all()
        and path.stat().st_size == 84 + 50 * len(data),
        f"Expected a binary STL for {path.name}",
    )
    return data


def sector_max(tri, a, b):
    """Largest projected radius, using triangle vertices and both radial cuts."""
    xy = tri[:, :, :2]
    points = []
    keep = np.ones(xy.shape[:2], dtype=bool)
    for phi, sign in ((a, 1), (b, -1)):
        s, co = math.sin(math.radians(phi)), math.cos(math.radians(phi))
        d = (co * xy[:, :, 1] - s * xy[:, :, 0]) * sign
        keep &= d >= 0
        other = np.roll(d, 1, axis=1)
        cut = other * d < 0
        p, q = xy[cut], np.roll(xy, 1, axis=1)[cut]
        hit = p + (d[cut] / (d[cut] - other[cut]))[:, None] * (q - p)
        points.append(hit[hit[:, 0] * co + hit[:, 1] * s >= 0])
    points.append(xy[keep])
    return float(np.linalg.norm(np.concatenate(points), axis=1).max(initial=0))


def section(tri, z, threshold=35.5, *, far=False):
    """At a given Z, sample the first or last crossing beyond the chosen radius."""
    t = tri[(tri[:, :, 2].min(1) <= z) & (tri[:, :, 2].max(1) > z)]
    u = np.roll(t, 1, axis=1)
    cut = (t[:, :, 2] > z) != (u[:, :, 2] > z)
    p, q = t[cut], u[cut]
    xy = (
        p[:, :2]
        + (q[:, :2] - p[:, :2]) * ((z - p[:, 2]) / (q[:, 2] - p[:, 2]))[:, None]
    )
    seg = xy.reshape(-1, 2, 2)
    a, b = seg[np.linalg.norm(seg, axis=2).max(1) > threshold].transpose(1, 0, 2)
    alpha, beta = [np.degrees(np.arctan2(x[:, 1], x[:, 0])) for x in (a, b)]
    beta = alpha + (beta - alpha + 180) % 360 - 180
    left = np.ceil(np.minimum(alpha, beta) * RES - 1e-7).astype(int)
    right = np.floor(np.maximum(alpha, beta) * RES + 1e-7).astype(int)
    count = right - left + 1
    idx = np.repeat(np.arange(len(a)), count)
    ray = (
        np.repeat(left + count - count.cumsum(), count) + np.arange(count.sum())
    ) % len(PHI)
    dx, dy = (b - a)[idx].T
    with np.errstate(divide="ignore", invalid="ignore"):
        r = (a[idx, 0] * dy - a[idx, 1] * dx) / (COS[ray] * dy - SIN[ray] * dx)
    good = (r > threshold) & np.isfinite(r)
    out = np.full_like(PHI, -np.inf if far else np.inf)
    reduce = np.maximum if far else np.minimum
    reduce.at(out, ray[good], r[good])
    return out


def scan(scene):
    # Check throughout the assembled and installation envelope, including
    # ±0.30 mm axial shift and the far side of each board seating plane.
    z = np.unique(np.r_[np.arange(-3.1199, 0, 0.02), -1.60001, -1.59999, -0.00001])
    rings = {}
    for k in ("pcb", "rear", "front"):
        tri = stl(scene / f"{k}.stl")
        if k == "rear":
            require(tri[:, :, 2].max() < 0.0001, "Review open base access above PCB")
        rings[k] = np.array([section(tri, h) for h in z])
    return z, rings


def shape_check(path, solid, a, b, nominal):
    require(
        solid.isValid()
        and len(solid.Solids()) == 1
        and abs(solid.Volume() - nominal["total_uL"]) < 1e-7,
        f"CAD profile {path.stem}",
    )
    polar = math.degrees(math.atan2(solid.Center().y, solid.Center().x)) % 360
    require(abs(polar - (a + b) / 2) < 1e-6, f"Rotated interface {path.stem}")
    areas = [f.Area() for f in solid.Faces()]
    for key in ("wall_mm2", "back_mm2", "edge_mm2"):
        require(
            min(abs(v - nominal[key]) for v in areas) < 1e-6,
            f"Contact face {key} in {path.stem}",
        )
    mesh = trimesh.load_mesh(path)
    require(mesh.is_volume and mesh.body_count == 1, f"Non-solid mesh {path.stem}")
    delta = 100 * (float(mesh.volume) / nominal["total_uL"] - 1)
    require(abs(delta) < 0.5, f"STL volume changed {path.stem}")
    xyz = mesh.vertices
    ang = np.degrees(np.arctan2(xyz[:, 1], xyz[:, 0])) % 360
    rz = np.c_[np.hypot(*xyz[:, :2].T), xyz[:, 2]]
    error = np.linalg.norm(rz[:, None, :] - np.array(ep.profile())[None, :, :], axis=2)
    require(
        abs(ang.min() - a) < 1e-4
        and abs(ang.max() - b) < 1e-4
        and error.min(1).max() < 1e-4
        and error.min(0).max() < 1e-4,
        f"Profile or angle changed {path.stem}",
    )
    return round(delta, 6)


def handling(scene, fixtures, meta, meshes):
    """Check receiver registration and the tape and cell datums."""
    fixtures = fixtures or scene.parent / "fixtures"
    path = fixtures / "receiver.stl"
    receiver = stl(path)
    rear = stl(scene / "rear.stl")
    tape = meshes["cell_bond"]

    def zlo(t):
        return float(t[:, :, 2].min())

    def zhi(t):
        return float(t[:, :, 2].max())

    def outer(t):
        return float(np.linalg.norm(t[:, :, :2], axis=2).max())

    def close(actual, expected, label):
        require(
            abs(actual - expected) < 0.0001, f"Check {label}: {actual} vs {expected}"
        )

    # All radii and depths below are measured back from the component meshes.
    # The printed tools have a different origin/orientation and must fail here.
    datum = zlo(rear)
    close(datum, -12.0, "outside datum")
    close(zlo(tape), -8.6, "thermal adhesive base")
    close(
        zhi(tape) - zlo(tape),
        meta["params"]["cell_bond_mm"],
        "thermal adhesive thickness",
    )
    close(zhi(tape), zlo(meshes["battery"]), "battery contact")
    close(outer(receiver), 32.05, "PCB receiver OD")
    close(zlo(receiver), -1, "receiver pilot")
    close(zhi(receiver), 6.4, "receiver orientation")
    # Four bearing faces on the PCB datum, with two offset pilots. Also
    # reject an apparently centred jig whose opening or seat has changed.
    pads = receiver[(abs(receiver[:, :, 2]) < 0.0001).all(axis=1), :, :2].reshape(-1, 2)
    for x, y in meta["holes"]:
        distance = np.linalg.norm(pads - np.array([x, y]), axis=1)
        local = distance[distance < 3]
        require(len(local) > 2, "Missing PCB receiver foot")
        close(float(local.max()), 2.23, "receiver land OD")
        close(float(local.min()), 0.83 if x * y > 0 else 2.23, "receiver pilot pattern")
    edge_clear = MIN_R - outer(receiver)
    require(edge_clear > 4, "Tool encroaches on side bridge")
    return dict(
        fixtures_sha256={path.name: digest(path)},
        nominal_mm=rounded(
            dict(
                lower_face_z=datum,
                deck_h=zlo(tape) - datum,
                receiver_to_edge_zone=edge_clear,
            )
        ),
        support_contact_mm=dict(receiver_seats=4, receiver_pilots=2),
        scope="接件治具只承托主板。正式粘接后不得靠提板拆出电池。",
    )


def geometry(scene, fixtures=None):
    meta = json.loads((scene / "scene.json").read_text())
    require(
        meta["variant"] == "closed"
        and not meta["vents"]
        and meta["pcb_version"] == "0.6.10"
        and meta["thickness"] == ep.BOARD_T,
        "Expected the closed base with PCB v0.6.10",
    )
    require(
        meta["mechanical_version"] == "0.6.10"
        and {p.stem for p in scene.glob("edge_*.stl")} == set(ep.NAMES),
        "Expected all four v0.6.10 interface meshes",
    )
    require(
        [tuple(pair) for pair in meta["edge_angles_deg"]] == list(ep.ARCS),
        "Scene angle mismatch",
    )
    source = [GERBER, CPL, *sorted(scene.glob("*.stl"))]
    groups = obstacles()
    z, rings = scan(scene)
    mounted = z > -ep.BOARD_T
    clear = (
        (np.abs(rings["rear"] - ep.WALL_R).max(axis=0) < 0.01)
        & (rings["front"].min(axis=0) > ep.WALL_R + 0.50)
        & (np.abs(rings["pcb"][mounted] - ep.BOARD_R).max(axis=0) < 0.01)
    )
    obstruction = PHI[~clear]
    bodies = ep.assembly()
    projection = {
        p.stem: stl(p)
        for p in sorted(scene.glob("*.stl"))
        if p.stem not in ("rear", "front", "pcb", *ep.NAMES)
    }
    require(
        {"electronics", "leds", "pads", "rt2_j7", "battery", "baffle", "screws"}
        <= projection.keys(),
        "The full board scene is required",
    )
    # Full six-wire assembly replaces the historical terminal reservations.
    # A disc enclosing each lead over its entire dressed length includes the
    # seam projection in *every* orientation, even where the wire is below it.
    wires = [f"lead_j{i}" for i in (2, 3, 4, 5, 13, 14)]
    require(set(wires) <= projection.keys(), "Expected the routed six-wire harness")
    radii = [np.linalg.norm(projection[k][:, :, :2], axis=2).max() for k in wires]
    groups["battery_wiring"] = [(0, 0, 0, 0, float(r) + 0.50) for r in radii]
    # Replace three obsolete end rails by the actual four short stops.
    # Two side rails remain in their original positions.
    require(
        len(meta["stops_xy"]) == 4
        and {p.stem for p in scene.glob("*.stl")} == set(meta["colors"]),
        "Expected the complete closed assembly",
    )
    groups["rails"] = groups["rails"][:2] + [
        (x, y, 3.5, 1.6, 0) for x, y in meta["stops_xy"]
    ]
    moving = (
        "cell_bond",
        "battery",
        "ntc_10k",
        "ntc_100k",
        "insulator",
        *wires,
    )
    require(set(moving) <= projection.keys(), "Incomplete cell assembly")
    support = handling(scene, fixtures, meta, projection)
    # Project the whole unpowered, unbonded assembly for the insertion check.
    traveling = {k: projection[k] for k in moving}
    projection = {k: v for k, v in projection.items() if v[:, :, 2].max() >= -3.12}
    rows = {}
    for key, (a, b) in zip(ep.NAMES, ep.ARCS):
        nominal = ep.quantities(a, b)
        path = scene / f"{key}.stl"
        row = rows[key] = dict(deg=[a, b], nominal=rounded(nominal))
        row["mesh_volume_error_pct"] = shape_check(path, bodies[key], a, b, nominal)
        # Include placement, tool sweep and wall/board registration. This
        # sector must offer a plain cylinder without any tab, seat or guide.
        window = (PHI >= a - 1.90) & (PHI <= b + 1.90)
        wall = rings["rear"][:, window]
        pcb = rings["pcb"][mounted][:, window]
        require(clear[window].all(), f"Wall or lock obstruction {key}")
        left = obstruction[obstruction < a].max(initial=-1 / RES) + 1 / RES
        right = obstruction[obstruction > b].min(initial=360.0) - 1 / RES
        row["sampled_clear_interval_deg"] = [
            round(float(left), 2),
            round(float(right), 2),
        ]
        gap = wall[mounted] - pcb
        row["stl_radial_mm"] = rounded(
            dict(
                wall_min=wall.min(),
                wall_max=wall.max(),
                pcb_min=pcb.min(),
                pcb_max=pcb.max(),
                gap_min=gap.min(),
                gap_max=gap.max(),
            )
        )
        extents = {
            k: sector_max(v, a - ANGLE, b + ANGLE) for k, v in projection.items()
        }
        nearest = max(extents, key=extents.get)
        require(
            extents[nearest] < MIN_R - math.hypot(XY, XY),
            f"{key} access blocked by {nearest}",
        )
        row["projected_outermost"] = [nearest, round(extents[nearest], 5)]
        sector = ((a + b) / 2, (b - a) / 2 + ANGLE, MIN_R, 38.50)
        gaps = {k: c._gap(sector, v) for k, v in groups.items()}
        # Include the adhesive, cell, sensors and leads.
        # 1 mm guided lateral budget costs < 1.64° near R35.1, inside
        # the extra 4° minus the 1.90° housing registration guard.
        swept = max(sector_max(t, a - 4, b + 4) for t in traveling.values())
        gaps["moving_group"] = math.floor((MIN_R - swept - 1.0) * 1000) / 1000
        require(min(gaps.values()) >= 0.10, f"Keep-out {key} {gaps}")
        row["guarded_clearance_mm"] = gaps
        corridor = ((a + b) / 2, (b - a) / 2 + 1.90, 36.75, 38.50)
        # The stop follows the *board*, not the housing. Applying the housing
        # offset to the tool and to the board would double-count translation.
        # Keep the original ±.20 per-axis box margin even in board coordinates.
        local = ((a + b) / 2, (b - a) / 2 + 1.20, 37.05, 38.50)
        tool_gaps = {
            k: c._gap(local if k in PCB_TIED else corridor, v)
            for k, v in groups.items()
        }
        reach = {k: sector_max(v, a - 1.90, b + 1.90) for k, v in projection.items()}
        worst = max(reach, key=reach.get)
        tool_gaps["projected_solids"] = (
            math.floor((36.75 - reach[worst] - math.hypot(XY, XY)) * 1000) / 1000
        )
        require(
            min(tool_gaps.values()) >= 0.10,
            f"Check guided release path {key} {tool_gaps}",
        )
        row["tool_xy_clearance_mm"] = tool_gaps
    return dict(
        mechanical_version=meta["mechanical_version"],
        pcb_version=meta["pcb_version"],
        variant=meta["variant"],
        source_sha256={p.name: digest(p) for p in source},
        sample=dict(
            angle_step_deg=1 / RES,
            z_step_mm=0.02,
            z_limits_mm=[z.min(), z.max()],
            guard_wall_deg=1.90,
            guard_board_deg=ANGLE,
            guard_min_r_mm=MIN_R,
            guard_xy_each_axis_mm=XY,
            projections=len(projection),
        ),
        counts={k: len(v) for k, v in groups.items()},
        service_tool=service_tool(),
        handling=support,
        guided_insertion_group=dict(
            lateral_budget_mm=1.0,
            end_guard_deg=4.0,
            projected_parts=moving,
        ),
        segments=rows,
        total=rounded(ep.quantities(0, sum(b - a for a, b in ep.ARCS))),
        limits="装配名义几何与投影筛查。未验证材料润湿、成形、拆除、绝缘、温度或实物。",
    )


# Engineering screens for initial trials only. Dimensions include uncertainty.
MEASUREMENTS = (
    "start_deg",
    "end_deg",
    "u_deg",
    "gap_min",
    "gap_mean",
    "gap_max",
    "radius",
    "thickness",
    "reveal",
    "lap",
    "heel",
    "rim_setback",
    "clear_deg",
    "u_mm",
)


def fit(path):
    """Calculate material volume from dry measurements, never authorize use."""
    with path.open(encoding="utf-8-sig") as f:
        records = list(csv.DictReader(f))
    require(
        len(records) == 4 and {r.get("name") for r in records} == set(ep.NAMES),
        "必须逐一填写 edge_1 至 edge_4，不可重复或跳段",
    )
    result = {}
    for row in records:
        name = row["name"]
        a, b = ep.ARCS[ep.NAMES.index(name)]
        try:
            values = [float(row[k]) for k in MEASUREMENTS]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{name} 测量记录缺失或非数值") from exc
        require(all(math.isfinite(x) for x in values), f"{name} 数值无效")
        start, end, deg, lo, mean, hi, r, t, e, w, h, rim, clear, u = values
        require(0 < deg and 0 < u, f"{name} 需要测量不确定度正值")
        require(
            max(abs(start - a), abs(end - b)) + deg <= ANGLE + FLOAT,
            f"{name} 超出角度范围",
        )
        require(
            0.80 - FLOAT <= lo - u
            and lo <= mean <= hi
            and hi + u <= 1.20 + FLOAT
            and hi - lo + 2 * u <= 0.15 + FLOAT,
            f"{name} 局部缝宽或变化量超限",
        )
        for label, val, nom, tol in (
            ("半径", r, ep.BOARD_R, 0.05),
            ("板厚", t, ep.BOARD_T, 0.10),
            ("顶面退让", e, ep.REVEAL, 0.05),
            ("搭接宽", w, ep.LAP, 0.05),
            ("搭接厚", h, ep.HEEL, 0.05),
        ):
            require(abs(val - nom) + u <= tol + FLOAT, f"{name} {label}超限")
        require(r - w - 2 * u >= MIN_R - FLOAT, f"{name} 搭接过宽")
        require(
            rim - u >= 0.15 - FLOAT and abs(rim - e) + 2 * u <= 0.30 + FLOAT,
            f"{name} 分型面退让不足或基准不一致",
        )
        require(clear - deg >= 1.25 - FLOAT, f"{name} 两端维修余量不足")
        require(2 * u < 0.05 - FLOAT, f"{name} 板厚和背条厚度测量误差已用尽限深预算")
        q = ep.quantities(start, end, mean, r, t, e, w, h)
        low = ep.quantities(
            start + deg, end - deg, lo - u, r - u, t - u, e + u, w - u, h - u
        )
        high = ep.quantities(
            start - deg, end + deg, hi + u, r + u, t + u, e - u, w + u, h + u
        )
        result[name] = rounded(
            dict(
                back_uL=q["back_uL"],
                side_uL=q["side_uL"],
                total_uL=q["total_uL"],
                volume_min_uL=low["total_uL"],
                volume_max_uL=high["total_uL"],
                tool_depth_mm=t + h + 0.15,
                tool_error_budget_mm=math.floor((0.05 - 2 * u + 1e-12) * 1e5) / 1e5,
            )
        )
    return dict(
        scope="仅估算试样占积和工具限深。上下界为尺寸包络，不可据此多填或放行。",
        segments=result,
    )


def layout(scene):
    """Draw dimensioned silhouettes from the same angles and radial profile."""
    meta = json.loads((scene / "scene.json").read_text())

    def xy(angle, r):
        deg = math.radians(angle)
        return f"{315 + r * math.cos(deg):.2f},{320 - r * math.sin(deg):.2f}"

    parts = []
    for x, y in meta["leds"]:
        parts.append(
            f'<circle cx="{315 + 5 * x:.2f}" cy="{320 - 5 * y:.2f}" r="3.2" fill="#9cbdb6"/>'
        )
    for x, y in meta["holes"]:
        parts.append(
            f'<circle cx="{315 + 5 * x:.2f}" cy="{320 - 5 * y:.2f}" r="6" fill="#fff" stroke="#456773" stroke-width="2"/>'
        )
    for i, (a, b) in enumerate(ep.ARCS, 1):
        ang = (a + b) / 2
        tx, ty = xy(ang, 273 if i == 1 else 255).split(",")
        parts.append(
            f'<path d="M{xy(a, 185.5)} A185.5,185.5 0 0 0 {xy(b, 185.5)}" fill="none" stroke="#d65324" stroke-width="9"/>'
        )
        parts.append(
            f'<path d="M{xy(ang, 190)} L{xy(ang, 224)}" stroke="#d65324" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{tx}" y="{float(ty) - 2:.2f}" class="id">0{i}</text><text x="{tx}" y="{float(ty) + 23:.2f}">{a}–{b}°</text>'
        )
    section = " ".join(
        f"{894 + (r - 37) * 110:.2f},{190 - z * 110:.2f}" for r, z in ep.profile()
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1260" height="615" viewBox="0 0 1260 615" role="img">
<title>Light Ring v0.6.10 封闭版四段侧桥</title>
<desc>从灯面看，USB 向下。橙色表示板后搭接和侧边填充的总包络。单位毫米。</desc>
<style>
text{{fill:#163749;font:19px "PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;text-anchor:middle}}
.title{{text-anchor:start;font-size:24px;font-weight:600}}
.id{{font-size:22px;fill:#b43b18;font-weight:700}}
.small{{font-size:17px;fill:#426170}}
.dim{{stroke:#476372;stroke-width:1.4;fill:none}}
</style>
<rect width="1260" height="615" rx="10" fill="#faf9f4"/>
<path d="M629 30V584" stroke="#cfdad9"/>
<text x="36" y="49" class="title">四段位置 · 灯面朝上</text>
<text x="666" y="49" class="title">径向剖面 · 名义装入尺寸</text>
<text x="1172" y="49" class="small">单位 mm</text>
<circle cx="315" cy="320" r="210" fill="#8fa3ac"/>
<circle cx="315" cy="320" r="190" fill="#faf9f4"/>
<circle cx="315" cy="320" r="185" fill="#e1ece7"/>
{"".join(parts)}
<path d="M286 320H509 M315 307V337" stroke="#66858c" stroke-dasharray="6 5"/>
<text x="536" y="326">0°</text>
<path d="M360 311A46 46 0 0 0 326 275" fill="none" stroke="#0c6c63" stroke-width="2"/>
<path d="M320 274L334 271L332 281Z" fill="#0c6c63"/>
<text x="295" y="303" class="small">逆时针计角</text>
<text x="315" y="364">PCB  Ø74</text>
<rect x="293" y="489" width="44" height="42" fill="#243e51" rx="4"/>
<text x="315" y="557">USB-C</text>
<rect x="703" y="190" width="191" height="176" fill="#cbdfd6" stroke="#426b60" stroke-width="1.3"/>
<text x="798" y="270">PCB</text><text x="798" y="298" class="small">厚 1.60</text>
<rect x="1004" y="190" width="79" height="314" fill="#8fa3ac"/>
<text x="1044" y="297">侧</text><text x="1044" y="324">壁</text>
<polygon points="{section}" fill="#d65324"/>
<path class="dim" d="M894 185V122 M1004 185V122 M894 145H1004 M888 151l12 -12 M998 151l12 -12
 M806 460V515 M894 459V515 M806 495H894 M800 501l12 -12 M888 501l12 -12
 M1087 190H1110 M1087 223H1110 M1087 366H1110 M1087 454H1110"/>
<path d="M894 185V157 M1004 185V157 M894 366V465 M1004 223H1083 M1004 366H1083 M1004 454H1083" stroke="#faf9f4" stroke-width="1.5" stroke-dasharray="5 4"/>
<text x="949" y="111">侧缝 1.00</text>
<text x="850" y="540">搭接 0.80</text>
<text x="1162" y="196">Z 0.00</text>
<text x="1162" y="229">−0.30</text>
<text x="1162" y="372">−1.60</text>
<text x="1162" y="460">−2.40</text>
<text x="743" y="405" class="small">背条厚</text><text x="743" y="429">0.80</text>
<text x="315" y="591" class="small">角度以 PCB 板心为准，禁止对着背面照抄</text>
<text x="939" y="591" class="small">橙色为可移除绝缘导热料，按干装实测配量，不打印</text>
</svg>
"""


def write_outputs(scene, dest, fixtures=None):
    report = geometry(scene, fixtures)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "edge-layout.svg").write_text(layout(scene), encoding="utf-8")
    (dest / "edge-check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    with (dest / "edge-dose.csv").open("w", encoding="utf-8-sig", newline="") as f:
        file = csv.writer(f, lineterminator="\n")
        file.writerow(["name", "start_deg", "end_deg", "gap_mm", *report["total"]])
        for g in (0.8, 1.0, 1.2):
            for k, (a, b) in zip(ep.NAMES, ep.ARCS):
                file.writerow([k, a, b, g, *rounded(ep.quantities(a, b, g)).values()])
    with (dest / "edge-measure.csv").open("w", encoding="utf-8-sig", newline="") as f:
        file = csv.writer(f, lineterminator="\n")
        file.writerow(["name", *MEASUREMENTS])
        for k in ep.NAMES:
            file.writerow([k, *([""] * len(MEASUREMENTS))])
    return report["total"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "scene", type=Path, nargs="?", help="complete v0.6.10 closed assembly scene"
    )
    parser.add_argument(
        "--fit",
        type=Path,
        help="read a COPY of edge-measure.csv with all values filled in",
    )
    parser.add_argument("--output", type=Path, default=HERE / "output")
    parser.add_argument(
        "--fixtures",
        type=Path,
        help="assembly-coordinate fixtures directory, default next to scene",
    )
    args = parser.parse_args()
    if bool(args.scene) == bool(args.fit):
        parser.error("provide either a scene directory or --fit CSV")
    try:
        summary = (
            fit(args.fit)
            if args.fit
            else write_outputs(args.scene, args.output, args.fixtures)
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
