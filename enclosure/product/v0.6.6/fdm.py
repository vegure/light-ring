# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""Read back first-layer edge support, blind apertures and the three stepped latches."""

import json
import math
import numpy as np
import trimesh
from layercheck import mesh, section, scan, OUT, SPEC, require, levels


def band(m, first, steps, step=0.1):
    # Use the contour at the centre of the nominal line. A supported width
    # estimate does not model the polymer meniscus, retraction, speed or flow.
    zs = np.array([first / 2] + [first + (i + 0.5) * step for i in range(steps)])
    radii = []
    for a in range(0, 360, 5):
        profile = section(m, a + 0.17)
        radii.append([max(profile(z)) for z in zs])
    r = np.array(radii)
    offsets = np.diff(r, axis=1)
    return dict(
        rays=len(r),
        layer_centres_mm=zs.round(5).tolist(),
        rmin_mm=np.min(r, axis=0).round(5).tolist(),
        rmax_mm=np.max(r, axis=0).round(5).tolist(),
        max_growth_per_layer_mm=np.max(offsets, axis=0).round(5).tolist(),
        minimum_planar_overlap_at_042_mm=round(float(0.42 - offsets.max()), 6),
    )


def aperture(m, pt, z):
    # Distance to the nearest contour from a known internal point.
    q = trimesh.intersections.mesh_plane(m, [0, 0, 1], [0, 0, z])[
        :, :, :2
    ] - np.asarray(pt)
    p = q[:, 0]
    v = q[:, 1] - p
    t = np.clip(-(v * p).sum(axis=1) / np.maximum(1e-18, (v * v).sum(axis=1)), 0.0, 1.0)
    return round(float(np.linalg.norm(p + t[:, None] * v, axis=1).min()), 6)


def profile_clips(f, b, angle):
    front = section(f, -angle)
    rear = section(b, angle)
    summary = scan(0.10, 0.20, front, rear, rear_first=0.24)
    edges = levels(12.96, 0.1, 0.20)
    blade = [
        (7.30 - z, 7.30 - a, max(front((z + a) * 0.5)))
        for a, z in zip(edges, edges[1:])
        if a >= 7.30 - 1e-6
    ]
    edges = levels(12.0, 0.1, 0.24)
    tray = [
        (a - 12.04, z - 12.04, min(r for r in rear((a + z) * 0.5) if r > 37.50))
        for a, z in zip(edges, edges[1:])
        if z >= 12.04 - 6.10
    ]
    # A pair constrains the axial motion over an open interval. Calculate
    # the envelope on a 0.001 grid rather than sampling just once per layer.
    peak = np.zeros(1451)
    for lo, hi, r in blade:
        for l, h, x in tray:
            if r <= x:
                continue
            ia = max(0, round((l - hi) * 1000) + 1)
            ib = max(0, round((h - lo) * 1000))
            if ia < ib:
                peak[ia:ib] = np.maximum(peak[ia:ib], r - x)
    actual = np.round(
        [peak[0], peak[1], peak.max(), (np.where(peak > 1e-7)[0][-1] + 1) * 0.001], 5
    )
    require(
        np.allclose(actual, [0.26, 0.34, 0.42, 1.30], atol=0.0001),
        "step profile changed",
    )
    require(abs(summary["latched"] - actual[0]) < 1e-4, "layer/profile mismatch")
    return dict(
        angle_deg=angle,
        seat_mm=actual[0],
        onset_mm=actual[1],
        peak_mm=actual[2],
        first_clear_mm=actual[3],
    )


def main():
    f = mesh("front")
    original = lambda z: 37.4 + math.sqrt(2.60**2 - (2.60 - z) ** 2)
    data = dict(
        note="Mid-plane sections only. No claim of calibrated flow or snap forces. All lateral widths are nominal.",
        step_mm=0.10,
        first_for_rear_mm=0.24,
        first_for_other_mm=0.20,
        first_step_original_r26_theory_mm=round(original(0.29) - original(0.12), 6),
        front_R2=band(f, 0.20, 20),
        rear={},
        amp_slot_check="See checks.json speaker fit for five channel witnesses.",
    )
    for variant in ("vent", "closed", "speaker"):
        b = mesh("rear-" + variant)
        # The five shallow exits interrupt the speaker's underside.
        # Inspect its rim separately from the speaker window (+X).
        direction = 0.17 if variant != "speaker" else 90.17
        p = section(b, direction)
        r1, r2 = (max(p(z)) for z in (0.12, 0.29))
        require(abs(r2 - r1 - 0.17) < 0.002, "first two layers must overlap")
        seats = []
        for xy in json.loads((OUT / "registration.json").read_text())["board"][
            "mounts"
        ]:
            radii = [aperture(b, xy, z) for z in (0.12, 0.29, 4.09, 4.19)]
            require(
                np.allclose(radii, [2.23, 2.15, 2.15, 1.35], atol=0.002),
                "blind hex or bore",
            )
            seats.append(radii)
        case = dict(
            first_second_centres_mm=[0.12, 0.29],
            direction_deg=direction,
            edge_growth_mm=round(r2 - r1, 6),
            aperture_planes_mm=[0.12, 0.29, 4.09, 4.19],
            radius_to_metal_clearance_boundary_by_hole_mm=seats,
            clips=[profile_clips(f, b, angle) for angle in SPEC["lock"]["angles_deg"]],
        )
        if variant != "speaker":
            case["edge"] = band(b, 0.24, 26)
            require(
                max(case["edge"]["max_growth_per_layer_mm"]) < 0.172, "unsupported edge"
            )
        else:
            # Check all five 1.7 mm grooves directly on the printed mesh.
            y = [-5.0, -2.5, 0.0, 2.5, 5.0]
            widths = [2 * aperture(b, (36.0, v), 0.29) for v in y]
            require(np.allclose(widths, [1.70] * 5, atol=0.002), "missing sound exits")
            case["grille_exit_widths_mm"] = widths
        data["rear"][variant] = case
    data["coupon"] = profile_clips(
        mesh("test-latch-front"), mesh("test-latch-rear"), 343.0
    )
    (OUT / "fdm.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(
        "Two lower rims scanned, 12 hex seats, 5 speaker exits, 9 latch stations and coupon passed."
    )


if __name__ == "__main__":
    main()
