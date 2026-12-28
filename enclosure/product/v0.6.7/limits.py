# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Combined registration, USB, fixture, release and service screens.

Catalog figures are scenarios, never a statistical or lot-specific guarantee.
Positive margins concern only the tested dimension. Units are mm and degrees.
"""

from pathlib import Path
from itertools import product
import json
import math
import numpy as np
import trimesh as tm
from interfaces import readback, dist, roll, overlap
from mount import disc, require
from dfm import measure

OUT = Path(__file__).resolve().parent / "output"


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


def rr(x):
    return round(float(x), 6)


def combined():
    x = load("registration")
    mic = x["board"]["mic"]
    radius = math.hypot(*mic)
    ref = x["registration"]["joint_budget"]
    tilt = 2 * radius * math.sin(math.radians(ref["yaw_deg"]) / 2)
    registration = (
        ref["radial_offset_mm"]
        + tilt
        + radius * ref["relative_scale_percent"] / 100
        + ref["local_pair_error_mm"]
    )
    spare = min(x["sound"].values()) - registration
    require(0.065 < spare < 0.069 and ref["remaining_mm"] > 0.30, "target datum")
    lower, upper, lid = map(readback, ("baffle", "upper", "front"))
    bore = disc(1.50, 0, 5.84, mic).val()
    tests = []
    for dx, dy, yaw in (
        (0, 0, 0),
        (0.08, -0.08, 0.12),
        (0.20, -0.20, 0.12),
        (0.20, -0.20, 0.20),
    ):
        t = roll(upper, yaw).translate((dx, dy, 0))
        tube = overlap(t, bore)
        lower_hit = overlap(t, lower)
        skin_hit = overlap(t, lid)
        require(
            not lower_hit and not skin_hit and (tube > 0) == (yaw == 0.20),
            "closed-lid negative control",
        )
        tests.append(
            dict(
                x_mm=dx,
                y_mm=dy,
                yaw_deg=yaw,
                rigid_tube_clash_mm3=tube,
                clearance_to_rigid_tube_mm=dist(t, bore),
                lid_clash_mm3=skin_hit,
                lower_clash_mm3=lower_hit,
            )
        )
    return dict(
        envelope="Straight OD 3 tube, separate upper frame moved, lid and board fixed. XY is a vector magnitude.",
        transverse_budget_mm=rr(registration),
        radial_spare_at_mic_mm=rr(spare),
        example_with_added_diametral_shrink_030_and_tube_od_plus_010_mm=rr(
            spare - (0.3 + 0.1) / 2
        ),
        rigid_tests=tests,
    )


def usb():
    out = {}
    for name in ("front", "rear-vent", "rear-closed", "rear-speaker"):
        tri = np.array(tm.load_mesh(OUT / "stl" / (name + ".stl")).triangles)
        top = name == "front"
        z = 7.34 - 0.31 if top else 12.0 - 6.0
        hits = []
        for x in (-3.51, -1.7, 0.003, 1.60, 3.20):
            r = measure(tri, [x, 0, z], [0, 1 if top else -1, 0])[-2:]
            require(
                len(r) == 2 and np.allclose(r, [37.60, 38.70], atol=2e-5, rtol=0),
                "USB flat",
            )
            hits.append(rr(r[1] - r[0]))
        out[name] = dict(
            z_assembly_mm=0.31 if top else -6.00, local_wall_thickness_mm=hits
        )
    for name, item in load("checks")["variants"].items():
        check = item["fit"]
        require(
            check["plug_grip_mm"] == [12.6, 6.6]
            and check["plug_tip_mm"] == [8.4, 2.6]
            and check["tolerance_checks"]["usb_shell_to_case_mm"] > 0.15,
            "plug gauge",
        )
    return out


def tools():
    control = load("checks")["lock"]
    x = load("aids")
    mouth = control["pick_height_mm"]
    stroke = x["strokes"][-1]
    depth = control["counterbore_d_depth_mm"][1]
    collar = control["cradle_projection_mm"]
    crest = rr(control["clip_peak_mm"] - control["clip_set_mm"])
    tip = load("motion")["contact"]["pick_size_mm"][0]
    shoulder = mouth + stroke["lift_mm"]
    require(
        tip == 1.08 and abs(shoulder - 1.72) < 1e-6 and crest == 0.17,
        "wedge references",
    )
    tests = {}
    for label, d in [("nominal", 0), ("inspected", 0.05), ("unselected", 0.20)]:
        tolerances = list(product(*[([0] if d == 0 else [-d, d]) for _ in range(5)]))
        results = []
        for c, h, m, u, v in tolerances:
            # Positive first two quantities are necessary for the fixture
            # and the pick to seat. Last measure is the ability to lift as
            # far as the nominal start of the hook's maximum interference.
            results.append(
                [
                    depth + h - collar - c,
                    mouth + m - tip - u,
                    shoulder + v - mouth - m - crest,
                ]
            )
        a = np.array(results)
        tests[label] = dict(
            independent_mm=d,
            endpoint_count=len(a),
            well_depth_minus_collar_height_mm=[rr(a[:, 0].min()), rr(a[:, 0].max())],
            wedge_tip_clearance_mm=[rr(a[:, 1].min()), rr(a[:, 1].max())],
            lift_capacity_beyond_first_peak_mm=[rr(a[:, 2].min()), rr(a[:, 2].max())],
            failed_any=int((np.min(a, axis=1) <= 1e-6).sum()),
        )
    require(
        tests["inspected"]["failed_any"] == 0 and tests["unselected"]["failed_any"] > 0,
        "tool tolerance control",
    )
    # A sixth independent perturbation is the measured height to the first
    # peak (e.g. axial keeper shift). Exactly reaching that height is marginal.
    probe = []
    for c, h, m, u, v, k in product((-0.05, 0.05), repeat=6):
        probe.append(
            min(
                depth + h - collar - c,
                mouth + m - tip - u,
                shoulder + v - mouth - m - crest - k,
            )
        )
    require(
        min(probe) > -1e-6 and sum(x <= 1e-6 for x in probe) == 8,
        "tool/peak zero-margin control",
    )
    return dict(
        paired_height_check=dict(
            independent_mm=0.05,
            endpoint_count=len(probe),
            first_peak_mm=[rr(crest - 0.05), rr(crest + 0.05)],
            minimum_margin_mm=abs(rr(min(probe))),
            marginal_or_failing=int(sum(x <= 1e-6 for x in probe)),
            criterion="Measured lift minus measured first peak must be strictly positive at each of the three mouths.",
        ),
        tests=tests,
        shoulder_mm=rr(shoulder),
        lift_to_start_of_peak_mm=crest,
        radial_space_mm=rr(
            (control["counterbore_d_depth_mm"][0] - control["collar_od_id_mm"][0]) / 2
        ),
        nominal_straight_hex_capture_with_cradle_mm=rr(collar + 1.60 - depth - 0.10),
        radial_space_if_hole_minus_030_and_collar_plus_020_mm=0,
        note="Tolerances are assumed local selection bins. Independent dimensions, no friction. Stop lift 0.32 still needs a parallel pull to reach 1.30 release.",
    )


def preload():
    # Do not double count the axial frictionless reaction. Simultaneous
    # retention also requires all three arms to stay engaged and to avoid
    # tipping the lid off the seating rim under the most adverse gravity.
    c = load("checks")["lock"]
    a = np.deg2rad(c["angles_deg"])
    unit = np.stack([np.cos(a), np.sin(a)], axis=1)
    k = (
        load("spring")["mesh_runs"][-1]["latched"]["radial_force_proxy_N"]
        / c["clip_set_mm"]
    )
    g = load("tolerances")["latch"]["moderate"]["cover_gravity_1g_N"]
    # Support within the outline even where the ring is interrupted:
    # R36 is deliberately conservative for a rim with radius 38–42 mm.
    samples = {}
    for label, dk, dr, dz in [
        ("nominal", 0, 0, 0),
        ("paired", 0.15, 0.08, 0.05),
        ("loose", 0.25, 0.15, 0.10),
    ]:
        cases = np.array(
            list(
                product(
                    *[
                        ([0] if d == 0 else [-d, d])
                        for d in [dk] * 3 + [dr] * 3 + [dz] * 3
                    ]
                )
            )
        )
        stiffness = k * (1 + cases[:, :3])
        dx = c["clip_set_mm"] + cases[:, 3:6] + cases[:, 6:]
        mat = unit.T[None, :, :] * stiffness[:, None, :]
        shift = np.linalg.solve(mat @ unit, -mat @ dx[:, :, None])[:, :, 0]
        travel = dx + shift @ unit.T
        forces = travel * stiffness
        crest = c["clip_peak_mm"] + cases[:, 3:6] + shift @ unit.T
        bad = ((travel <= 0) | (travel >= crest)).any(axis=1)
        require(
            np.max(np.linalg.norm(forces @ unit, axis=1)) < 1.0e-7, "spring balance"
        )
        axial = forces.sum(axis=1)
        # Each pad may unload or exert 14.1 mN. Independently bound
        # its adverse tipping moment at R28.5. Same for the 20 mN duct.
        losses = (0.0141 * 4 + 0.020) * (1 + 28.5 / 36)
        # Use conservative offset of 2 mm for an unmeasured lid-group CG.
        margin = axial - losses - g * (1 + 2.0 / 36)
        local = np.linalg.norm(shift, axis=1)
        passed = (
            (~bad)
            & (local <= 0.12 + 1.0e-8)
            & (np.max(crest, axis=1) <= 0.55 + 1.0e-8)
            & (margin > 0)
        )
        samples[label] = dict(
            cases=len(axial),
            outside_012_mm=int((local > 0.12 + 1.0e-8).sum()),
            above_055_mm=int((np.max(crest, axis=1) > 0.55 + 1.0e-8).sum()),
            screened=int(passed.sum()),
            min_axial_margin_within_screen_N=rr(margin[passed].min())
            if passed.any()
            else None,
        )
    require(
        samples["nominal"]["screened"] == 1 and 0 < samples["paired"]["screened"] < 512,
        "conditioning sensitivity",
    )
    return dict(
        note="Free translation, fixed azimuth, linearised 45 degree ramps, no contact friction. 0.55 is a bench review trigger, not a strength limit. No allowance for drop, creep or arbitrary support distortion. Endpoint counts are not estimated yield.",
        pressure_bound_mN_each=14.1,
        duct_bound_mN=20,
        gravity_N=g,
        assumed_cg_offset_mm=2,
        assumed_support_radius_mm=36,
        tests=samples,
    )


if __name__ == "__main__":
    result = dict(guide=combined(), usb=usb(), tools=tools(), retention=preload())
    print(result)
    (OUT / "limits.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
