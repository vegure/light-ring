# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Read real bed-oriented triangles. Verify critical sections with independent rays.

STEP files provide an independent volume and envelope comparison only.
Local section lengths use STL triangles, independent of CAD and preview. Sections are local
witnesses. Precision checks here concern tessellation, not process tolerances.
"""

import json
import math
from pathlib import Path
from hashlib import sha256

import cadquery as cq
import numpy as np
import trimesh as tm

OUT = Path(__file__).resolve().parent / "output"
FORMAL = ("front", "button", "baffle", "upper", "rear-vent")
TOOLS = ("cradle", "lift")
HOLES = (
    (18.3194, 21.8323),
    (-18.3194, 21.8323),
    (-18.3194, -21.8323),
    (18.3194, -21.8323),
)
SLOTS = (100, 242, 343)
PADS = (19.93, 109.93, 199.93, 289.93)
S = {}


def require(test, key):
    if not test:
        raise ValueError(key)


def value(x, target, tol=0.006):
    require(abs(x - target) <= tol, f"section {x}, expected {target} ± {tol}")
    return round(float(x), 6)


def measure(tri, p, d):
    # Two-sided Möller–Trumbore. Collapse coincident facet hits.
    a, e, g = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    v = np.asarray(p) - a
    h = np.cross(d, g)
    det = np.einsum("ij,ij->i", e, h)
    k = np.abs(det) > 1.0e-11
    t = np.einsum("ij,ij->i", v[k], h[k]) / det[k]
    q = np.cross(v[k], e[k])
    w = np.einsum("ij,j->i", q, np.asarray(d)) / det[k]
    dd = np.einsum("ij,ij->i", q, g[k]) / det[k]
    hits = dd[(t > -1.0e-9) & (w > -1.0e-9) & (w + t < 1 + 1.0e-9) & (dd > 0)]
    return np.unique(np.round(hits, 6))


def vec(a, flip=False):
    a = np.radians(a)
    return np.array([np.cos(a), -np.sin(a) if flip else np.sin(a), 0.0])


def section(key, a, z, lateral=0.0):
    f = key == "front"
    return measure(S[key], np.array([0, 0, z]) + vec(a + 90, f) * lateral, vec(a, f))


def side(key, a, r, z):
    f = key == "front"
    return measure(S[key], vec(a, f) * r + [0, 0, z], vec(a + 90, f))


def up(key, xy):
    return measure(S[key], [*xy[:2], -1.0], [0, 0, 1]) - 1.0


def span(key, xy, z, a=90, n=0):
    return sum(measure(S[key], [*xy, z], i * vec(a))[n] for i in (-1, 1))


def load_meshes():
    inventory = {}
    for name, folder in (("checks", "stl"), ("aids", "tools"), ("adjust", "adjust")):
        lock = json.loads((OUT / (name + ".json")).read_text())
        for f in sorted((OUT / folder).glob("*.stl")):
            key = f.stem
            h = sha256(f.read_bytes()).hexdigest()
            require(
                lock["files_sha256"][("stl/" if name == "checks" else "") + f.name]
                == h,
                str(f),
            )
            mesh = tm.load_mesh(f)
            require(
                mesh.body_count == 1
                and mesh.is_watertight
                and mesh.is_volume
                and mesh.is_winding_consistent
                and np.isfinite(mesh.vertices).all(),
                key,
            )
            require(
                abs(mesh.bounds[0, 2]) < 1.0e-5
                and len(mesh.split(only_watertight=False)) == 1,
                key + " closed shell",
            )
            if key in FORMAL + TOOLS:
                S[key] = np.array(mesh.triangles)
            if name == "checks":
                rec = lock["printed"][key]["stl"]
            elif name == "aids":
                rec = (lock["pieces"] | lock["optional_buttons"])[key]["stl"]
            else:
                rec = lock["variants"][key]["stl"]
            require(len(mesh.faces) == rec["faces"], key + " faces")
            step = (
                OUT / "step" / (key + ".step")
                if name == "checks"
                else f.with_suffix(".step")
            )
            step_sha = sha256(step.read_bytes()).hexdigest()
            require(
                lock["files_sha256"][("step/" if name == "checks" else "") + step.name]
                == step_sha,
                key + " STEP hash",
            )
            parts = cq.importers.importStep(str(step)).solids().vals()
            require(len(parts) == 1 and parts[0].isValid(), key + " single STEP solid")
            solid = parts[0]
            vol_ratio = abs(mesh.volume / solid.Volume() - 1)
            box = solid.BoundingBox()
            axes = np.array([box.xlen, box.ylen, box.zlen])
            if rec["print_rotate_x_deg"] % 180:
                axes = axes[[0, 2, 1]]
            bounds_error = float(np.max(np.abs(mesh.extents - axes)))
            require(
                vol_ratio < 0.0003
                and bounds_error < 0.015
                and np.max(np.abs(mesh.extents - rec["size_mm"])) < 0.015,
                (key, vol_ratio, bounds_error, "STL and STEP mismatch"),
            )
            d = sorted(mesh.extents)
            basic = min(d) >= 4.995 or (d[0] >= 1.995 and d[2] >= 9.995)
            group = (
                "production"
                if key in FORMAL
                else "fixture"
                if key in TOOLS
                else "sample"
                if key.startswith("test-")
                else "gauge_only"
                if key == "spacer"
                else "alternative"
            )
            inventory[key] = dict(
                role=group,
                path=str(f.relative_to(OUT)),
                sha256=h,
                step_sha256=step_sha,
                cad_volume_mm3=round(solid.Volume(), 7),
                cad_size_delta_max_mm=round(bounds_error, 7),
                size_mm=mesh.extents.round(5).tolist(),
                single_closed_shell=True,
                signed_volume_mm3=round(mesh.volume, 4),
                cad_volume_rel_error=round(vol_ratio, 9),
                triangles=len(mesh.faces),
                sla_basic_size=bool(basic),
            )
    require(len(inventory) == 25, "inventory changed")
    return inventory


def arms():
    out = {}
    for a in SLOTS:
        root = section("front", a, 1.55)[-4:]
        mid = section("front", a, 4.2)[-4:]
        throat = section("front", a, 13.9400)[-2:]
        sidepair = side("front", a, 38.5, 4.2)
        seat = section("rear-vent", a, 5.90)[-2:]
        toe = section("front", a, 14.5199)
        under = section("front", a, 7.339, 2.399)[-2:]
        # 1 micrometre inboard of the flared corner, not on a STL vertex.
        back = section("rear-vent", a, 11.999, 2.998)[-2:]
        access = section("front", a - 9, 7.32)[-2:]
        body = section("front", a, 2.201)[-4:]
        require(
            len(root) == len(mid) == 4 and len(seat) == 2 and len(toe) == 2,
            "cut planes",
        )
        out[str(a)] = dict(
            root_clear_mm=value(root[2] - root[1], 0.60),
            beam_mm=value(mid[1] - mid[0], 1.5),
            straight_clear_mm=value(body[2] - body[1], 1.0),
            side_clear_mm=value(sidepair[1] - sidepair[0], 0.70),
            span_mm=value(sidepair[0] * 2, 3.4),
            free_max_r_mm=value(throat[-1], 40.09),
            heel_r_mm=value(seat[0], 39.69),
            peak_deflection_mm=value(throat[-1] - seat[0], 0.40),
            tip_witness_mm=value(toe[-1] - toe[0], 1.51),
            lid_chamfer_backing_mm=value(under[-1] - under[0], 1.21, 0.02),
            tray_entry_backing_mm=value(back[-1] - back[0], 1.17, 0.02),
            pick_backing_mm=value(access[1] - access[0], 2.65),
        )
    return out


def hardware():
    out = []
    dy = (32.75 - math.sqrt(32.75**2 - 5.0**2)) / 2
    for x, y in HOLES:
        pt = (x, y)
        fixture = (x, y - dy)
        wall = up("rear-vent", (x, y + 1.75))
        rim = up("rear-vent", (x, y + 2.65))
        require(len(wall) >= 2 and len(rim) >= 2, "boss section")
        # Each pocket follows its local radial frame. Measure across the flats.
        r = [
            value(span("rear-vent", pt, 3.75, a + (-10 if x * y > 0 else 10)), 4.40)
            for a in (30, 90, 150)
        ]
        out.append(
            dict(
                xy_mm=pt,
                nut_af_mm=r,
                hex_stop_mm=value(wall[0], 4.30),
                support_height_mm=value(wall[-1], 10.40),
                post_id_mm=value(span("rear-vent", pt, 6.52, 26), 2.70),
                counterbore_d_mm=value(span("rear-vent", pt, 1.00, 65), 5.50),
                counterbore_depth_mm=value(rim[0], 2.20),
                ear_id_mm=value(span("baffle", pt, 0.56, 38), 2.80),
                collar_id_mm=value(span("cradle", fixture, 3.0, 11), 3.0),
                collar_od_mm=value(span("cradle", fixture, 3.0, 11, 1), 5.0),
                collar_height_mm=value(up("cradle", (x, y - dy + 2.0))[-1] - 2.0, 2.00),
            )
        )
    return out


def optical():
    cuts = {}
    for a in PADS:
        land = up("baffle", vec(a) * 28.50)
        top = up("upper", vec(a) * 28.50)
        link = up("baffle", vec(a) * 23.80)
        front = up("front", vec(a, True) * 28.50)
        h = 7.34 - front[-1] - top[-1] - land[-1] - 0.50
        cuts[str(a)] = dict(
            land_height_mm=value(land[-1], 1.89),
            wall_height_mm=value(top[-1], 2.50),
            slot_roof_mm=value(front[-1], 0.8),
            free_gap_mm=value(h, 1.65),
            compression_pct=value(100 * (1 - h / 2), 17.5),
            link_height_mm=value(link[0] + 0.5, 1.50),
            link_width_mm=value(2 * side("baffle", a, 23.80, 1.5)[0], 1.1),
            link_thickness_mm=value(link[-1] - link[0], 1.0),
            rib_pad_seat_mm=value(span("baffle", (vec(a) * 28.5)[:2], 0.8, a), 4.2),
        )
    rim = section("baffle", 36, 4.64)
    crown = section("upper", 35.24, 2.19)
    slot = section("front", 41.6, 1.11)
    axial = up("front", vec(75.64, True) * 24.16)
    return dict(
        pads=cuts,
        inner_wall_mm=value(rim[1] - rim[0], 1.0),
        lip_mm=value(rim[3] - rim[2], 1.0),
        upper_wall_mm=value(crown[-1] - crown[-2], 1.0),
        inner_slot_mm=value(slot[2] - slot[1], 2.20),
        outer_slot_mm=value(slot[4] - slot[3], 2.20),
        optical_face_mm=value(axial[-1], 1.5),
        flat_skin_over_slot_mm=value(up("front", vec(75.64, True) * 19.5)[-1], 0.80),
    )


def ports():
    out = {}
    for angle, h in ((60, 8.20), (195, 5.10)):
        cuts = up("rear-vent", vec(angle) * 39)
        thin = section("rear-vent", angle, h)
        require(len(thin) >= 2 and max(thin) < 37, "vent blocked")
        out[str(angle)] = dict(
            height_mm=value(cuts[2] - cuts[1], 1.20),
            width_mm=value(2 * side("rear-vent", angle, 39, h)[0], 6.0),
            shield_mm=value(thin[-1] - thin[-2], 1.2),
            exit_open=True,
        )
    n = (-9.7476, -26.7812)
    return dict(
        vents=out,
        mic_d_mm=value(span("front", (n[0], -n[1]), 1.00, 9), 1.50),
        # The Ø3.80 guide joins the R1.85 inner bypass. Its envelope is asymmetric.
        local_lower_horizontal_span_mm=value(span("baffle", n, 1.00, 0), 3.75),
        positive_x_lower_radius_mm=value(
            measure(S["baffle"], [*n, 1.00], vec(0))[0], 1.90
        ),
        mic_lower_min_radial_mm=value(
            min(measure(S["baffle"], [*n, 1.00], vec(a))[0] for a in range(0, 360, 5)),
            1.85,
        ),
        mic_upper_min_radial_mm=value(
            min(
                measure(S["upper"], [*n, 1.00], vec(a))[0]
                for a in range(0, 360, 5)
                if measure(S["upper"], [*n, 1.00], vec(a)).size
            ),
            1.85,
        ),
        usb_inner_width_mm=value(
            2 * measure(S["rear-vent"], [0, -38.5, 8.77], [1, 0, 0])[0], 10.0
        ),
        usb_mouth_mm=value(
            2 * measure(S["rear-vent"], [0, -39.1, 8.77], [1, 0, 0])[0], 14.0
        ),
    )


def main():
    inventory = load_meshes()
    print(
        "size flags",
        [(k, v["size_mm"]) for k, v in inventory.items() if not v["sla_basic_size"]],
        flush=True,
    )
    data = dict(
        files=inventory,
        arms=arms(),
        fasteners=hardware(),
        optical=optical(),
        ports=ports(),
        formal_per_set_cm3=round(
            sum(inventory[k]["signed_volume_mm3"] for k in FORMAL) / 1000, 5
        ),
        method="Independent triangle-ray measurements on defined cuts. Not an all-points minimum thickness check, resin qualification, support simulation or process approval.",
    )
    print(data["arms"]["343"], data["ports"])
    (OUT / "dfm.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
