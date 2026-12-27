# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Geometrical layer sensitivity. Model each layer by its midpoint polygon."""

import hashlib
import json
from pathlib import Path
import numpy as np
import trimesh as tm

OUT = Path(__file__).resolve().parent / "output"
SPEC = json.loads((OUT / "checks.json").read_text())


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def mesh(name):
    if name in SPEC["printed"]:
        file = OUT / f"stl/{name}.stl"
        digest = SPEC["files_sha256"][f"stl/{name}.stl"]
    else:
        file = OUT / f"tools/{name}.stl"
        digest = json.loads((OUT / "aids.json").read_text())["files_sha256"][file.name]
    require(hashlib.sha256(file.read_bytes()).hexdigest() == digest, name)
    m = tm.load_mesh(file)
    require(
        m.is_volume
        and m.is_watertight
        and m.body_count == 1
        and abs(m.bounds[0, 2]) < 1e-5,
        name,
    )
    return m


def section(m, angle):
    a = np.deg2rad(angle)
    lines = tm.intersections.mesh_plane(
        m, plane_normal=[-np.sin(a), np.cos(a), 0], plane_origin=[0, 0, 0]
    )
    p = lines @ np.array([[np.cos(a), 0], [np.sin(a), 0], [0, 1]])

    def intersections(z):
        # Round a half layer up in levels(). If its centre coincides with a
        # flat upper face, evaluate the interior limit instead of empty air.
        if abs(z - m.bounds[1, 2]) <= 1.0e-6:
            z = m.bounds[1, 2] - 1.0e-6
        q = p[np.logical_xor(p[:, 0, 1] > z, p[:, 1, 1] > z)]
        r = q[:, 0, 0] + (q[:, 1, 0] - q[:, 0, 0]) * (z - q[:, 0, 1]) / (
            q[:, 1, 1] - q[:, 0, 1]
        )
        return sorted(u for u in r if 35.0 < u < 40.1)

    return intersections


def levels(h, t, f):
    n = int(np.floor((h - f) / t + 0.5 + 1e-6))
    return np.r_[0, f + np.arange(n + 1) * t]


def scan(t, f, front, rear, rear_first=None):
    """Place the rounded hard-stop planes together. Get demands directly from
    the exterior of the free hook and interior of the socket in the sliced part."""
    rf = f if rear_first is None else rear_first
    fc = levels(12.96, t, f)
    rc = levels(12.00, t, rf)
    rim = levels(7.34, t, f)[-1]
    # The skirt ends at the seam. Below it only the integral latch projects.
    blade = np.array(
        [
            (rim - z, rim - a, max(r for r in front((a + z) * 0.5) if r > 35))
            for a, z in zip(fc, fc[1:])
            if a >= rim - 1.0e-6
        ]
    )
    tray = np.array(
        [
            (a - rc[-1], z - rc[-1], min(r for r in rear((a + z) * 0.5) if r > 37.5))
            for a, z in zip(rc, rc[1:])
            if z >= rc[-1] - 6.1
        ]
    )

    def delta(s):
        touch = (
            np.minimum(blade[:, None, 1] + s, tray[None, :, 1])
            - np.maximum(blade[:, None, 0] + s, tray[None, :, 0])
        ) > 1.0e-6
        return np.where(touch, blade[:, None, 2] - tray[None, :, 2], -100.0).max()

    # Ramps are rasterized on the same layer pitch. Cover all distinct
    # contacts, including just before and just after each layer boundary.
    lift = [delta(0.0)] + [delta(a) for a in np.arange(0.001, 1.45, t)]
    return dict(
        layer=t,
        first=f,
        rear_first=rf,
        printed_seam_height=round(float(rim), 4),
        printed_tray_height=round(float(rc[-1]), 4),
        latched=round(float(lift[0]), 5),
        initial_motion=round(float(lift[1]), 5),
        peak=round(float(max(lift)), 5),
        seat_to_peak=round(float(max(lift) - lift[0]), 5),
        front_floor_above_pcb=round(
            float(
                rim - levels(0.80, t, f)[-1] + (rc[-1] - levels(10.40, t, rf)[-1] - 1.6)
            ),
            4,
        ),
        foam_stack=round(
            float(
                rim
                - levels(0.80, t, f)[-1]
                + (rc[-1] - levels(10.40, t, rf)[-1] - 1.6)
                - levels(2.70, t, f)[-1]
                - 0.50
                - levels(2.50, t, f)[-1]
            ),
            5,
        ),
    )


def layers(name, t, f, source=None):
    m = mesh(name) if source is None else source
    require(
        m.is_volume
        and m.is_watertight
        and m.body_count == 1
        and abs(m.bounds[0, 2]) < 1.0e-5,
        name,
    )
    edges = levels(m.bounds[1, 2], t, f)
    heights = (edges[1:] + edges[:-1]) / 2
    lines, _, _ = tm.intersections.mesh_multiplane(
        m, np.zeros(3), np.array([0.0, 0.0, 1.0]), heights
    )
    for i, plane in enumerate(lines):
        # At an exact shelf use a 1 nm offset to avoid coincident vertices.
        for dz in (0.0, 1e-6):
            if dz:
                plane = tm.intersections.mesh_plane(
                    m, plane_normal=[0, 0, 1], plane_origin=[0, 0, heights[i] + dz]
                )[:, :, :2]
            _, degree = np.unique(
                plane.reshape((-1, 2)).round(8), axis=0, return_counts=True
            )
            if len(degree) and np.all(degree == 2):
                break
        else:
            raise ValueError(f"{name}: open contour {i + 1}")
    return dict(
        layer=t,
        first=f,
        closed_sections=len(heights),
        faces=len(m.faces),
        one_body=True,
    )


def cap_trials(front, rows):
    """Read the underside of the cover and key lands in actual print orientation."""
    # In the button bore the lower chamfer is at 0.25. Only the
    # upward-facing shelf supports the flange in print coordinates.
    z = front.triangles_center[:, 2]
    r = np.linalg.norm(front.triangles_center[:, :2], axis=1)
    land = z[(r > 9.30) & (r < 10.5) & (front.face_normals[:, 2] > 0.99999)]
    require(len(land) > 0 and np.ptp(land) < 1e-5, "button landing not planar")
    cover = land.mean()
    require(abs(cover - 1.5) < 1e-5, "button flange contact with inner lid")
    dims = {}
    for name in ("button", "button-minus-10", "button-minus-20"):
        part = mesh(name)
        r = np.linalg.norm(part.vertices[:, :2], axis=1)
        tip = part.bounds[1, 2]
        flange = part.vertices[r > 10.45, 2].min()
        require(abs(flange - 2.50) < 1e-5, "wrong cap face or print orientation")
        dims[name] = (round(float(tip), 5), round(float(flange), 5))
    trials = []
    for row in rows:
        t, f = row["layer"], row["first"]

        def quantize(v):
            return levels(round(float(v), 5), t, f)[-1]

        b = (
            row["printed_seam_height"]
            - quantize(cover)
            + row["printed_tray_height"]
            - levels(10.40, t, row["rear_first"])[-1]
            - 1.6
        )
        stems = {
            name: round(float(quantize(tip) - quantize(land)), 5)
            for name, (tip, land) in dims.items()
        }
        gaps = {name: round(float(b - stem - 1.50), 5) for name, stem in stems.items()}
        trials.append(
            dict(
                first=f,
                layer=t,
                rear_first=row["rear_first"],
                clear_height=round(float(b), 5),
                stems=stems,
                switch_gaps=gaps,
            )
        )
    ref = next(x for x in trials if x["layer"] == 0.1 and x["first"] == 0.2)
    require(
        ref["clear_height"] == 5.80 and ref["stems"]["button"] == 4.30,
        "trial lid / button",
    )
    require(
        list(ref["switch_gaps"].values()) == [0.0, 0.10, 0.20],
        "unexpected button travel",
    )
    return trials


def stack(row):
    """Key printed z levels above each print bed. Purchased parts stay nominal."""
    t, f, rf = row["layer"], row["first"], row["rear_first"]

    def z(h, first):
        return round(float(levels(h, t, first)[-1]), 5)

    def r(h):
        return z(h, rf)

    def a(h):
        return z(h, f)

    deck, post, nut, recess = r(3.4), r(10.4), r(4.1), 0.0
    cradle = a(4.1) - a(2.0)
    u = post + 1.6 + 0.5 + a(0.8)
    # The Ø8 tape contacts the unrecessed bottom regardless of its free thickness.
    dz = dict(
        front=row["printed_seam_height"],
        rear=r(12),
        body=row["printed_seam_height"] + r(12),
        deck=deck,
        post=post,
        pocket=nut,
        cradle=cradle,
        recess=recess,
        pcb_to_cell_floor=post - deck,
        pcb_to_case_joint=r(12) - post - 1.6,
        screw_past_nut=12 - u + nut - 1.60,
        screw_to_flat_film=u - recess - 12,
        start_above_supported_nut=12 + 1.6 + cradle - u,
        cradle_drop=nut - 1.6 - cradle,
        head_clearance_max_crown=row["front_floor_above_pcb"]
        - a(2.7)
        - 0.5
        - a(0.8)
        - 1.8,
        low_wall_seam=row["front_floor_above_pcb"] - a(2.7) - 0.5 - a(2.8),
        inner_gap=row["front_floor_above_pcb"] - 0.5 - a(5.70),
        wall_plateau_overlap=0.50 + a(4.65) - (row["front_floor_above_pcb"] - a(2.7)),
        ear=a(0.8),
        land=a(2.5),
        upper=a(2.70),
        inner=a(5.7),
        foot_pocket=r(0.50),
    )
    for k, v in dict(
        post=10.44,
        pocket=4.14,
        body=19.34,
        pcb_to_cell_floor=7,
        pcb_to_case_joint=0,
        screw_past_nut=1.20,
        screw_to_flat_film=1.34,
    ).items():
        require(abs(dz[k] - v) < 1e-5, k)
    return {k: round(float(v), 5) for k, v in dz.items()}


def main():
    front = mesh("front")
    base = mesh("rear-vent")
    results, paired = {}, {}
    for angle in SPEC["lock"]["angles_deg"]:
        args = (section(front, -angle), section(base, angle))
        paired[str(angle)] = scan(0.10, 0.20, *args, rear_first=0.24)
        results[str(angle)] = [
            scan(t, f, *args)
            for t in (0.08, 0.10, 0.12, 0.15, 0.16, 0.18, 0.20)
            for f in sorted({t, 0.16, 0.20})
        ]
    for x in results[str(SPEC["lock"]["angles_deg"][0])]:
        if x["first"] == 0.20:
            print(x, flush=True)
    tc = (
        section(mesh("test-latch-front"), -343.0),
        section(mesh("test-latch-rear"), 343.0),
    )
    sample = scan(0.10, 0.20, *tc, rear_first=0.24)
    for ref in paired.values():
        require(all(abs(ref[k] - sample[k]) < 0.0002 for k in ref), "coupon mismatch")
    require(
        0.0 < sample["latched"] < sample["peak"] < 0.55,
        "no stable seated detent in coupon",
    )
    d = dict(
        method="Mid-layer centres, free geometry, constant pitch, unsmoothed contours. Half layers round up; top-face ties use the inward 1 nm limit. No simulation of flow or print errors.",
        recommended_trial=sample,
        trial_meridians=paired,
        trial_button=cap_trials(front, [sample])[0],
        trial_z_mm=stack(sample),
        meridians=results,
        button_trials=cap_trials(front, next(iter(results.values()))),
        contours={},
    )
    for name in SPEC["printed"]:
        housing = name.startswith("rear-") or name in (
            "test-latch-rear",
            "test-stack-rear",
            "test-nut-fit",
        )
        d["contours"][name] = layers(name, 0.10, 0.24 if housing else 0.20)
    print("Closed sections", sum(r["closed_sections"] for r in d["contours"].values()))
    d["additional"] = {
        name: layers(name, 0.10, 0.20)
        for name in ("cradle", "lift", "button-minus-10", "button-minus-20")
    }
    print(
        "Additional sections",
        sum(r["closed_sections"] for r in d["additional"].values()),
    )
    (OUT / "layers.json").write_text(json.dumps(d, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
