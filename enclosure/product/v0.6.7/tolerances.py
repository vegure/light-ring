# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25"]
# ///
"""Measure the tolerance window. Extremes are sensitivity probes, not yield predictions."""

from itertools import product
from pathlib import Path
from math import sqrt, cos, pi, acos, degrees
import json
import numpy as np

OUT = Path(__file__).resolve().parent / "output"


def read(f):
    return json.loads((OUT / (f + ".json")).read_text())


def rg(a):
    return [round(float(a.min()), 6), round(float(a.max()), 6)]


def corners(spec):
    return np.array(
        list(product(*[([m] if not d else [m - d, m + d]) for m, d in spec]))
    )


def bolts(scale=1.0, depth=4.30, catalogue=False):
    printed = 0.20 if catalogue else 0.10
    # A = base outside to PCB support; P = outside to nut bearing face.
    # Threaded length measured UNDER the head. Use the real screw, not
    # only its nominal catalogue length, when checking the two end witnesses.
    a, p, t, w, e, n, L, h = corners(
        [
            (v, scale * dv)
            for v, dv in [
                (10.40, printed),
                (depth, printed),
                (1.6, 0.10),
                (0.50, 0.05),
                (1.00, 0.20 if catalogue else 0.08),
                (1.60, 0.06),
                (12.0, 0.35),
                (0.0, 0.05),  # local land flatness relative to A datum
            ]
        ]
    ).T
    stack = a + t + w + e
    stick = L - (stack - p + n)
    film = stack - h - L
    if min(stick + film) < 0.6:
        raise ValueError("insufficient travel")
    # With the tray sitting flat on the printed guide the rear nut face
    # is C above the table. P drops out of the *initial* reach equation.
    # Do not count these gross spans as fully formed thread lengths.
    supports = (
        np.array([2.00 - scale * printed, 2.00 + scale * printed])
        if scale
        else np.array([2.00])
    )
    at_start = L + n + supports[:, None] - stack
    tool_drop = p - n - supports[:, None]
    # Inner edge of film may bow inward by 0.10 in the broad trial.
    net = film - 0.10 * scale
    screw_min = stack - p + n + 0.20
    screw_max = stack - h - 0.25 - 0.10 * scale
    af = []
    for pocket in [4.30, 4.40, 4.50]:
        flat = 4.0
        af.append(
            dict(
                across_flats_mm=pocket,
                centred_normal_float_mm=round((pocket - flat) / 2, 4),
                boss_radial_wall_mm=round(3.5 - pocket / sqrt(3), 4),
                rotation_from_aligned_deg=round(
                    30.0 - degrees(acos(pocket / (flat / cos(pi / 6)))), 3
                ),
                ideal_across_corner_stop_mm=round(flat / cos(pi / 6) - pocket, 4),
            )
        )
    # Before the joint is tightened the nut may slide down to the film.
    # Overlap includes end chamfers, not a count of load-bearing threads.
    initial = n - film
    return dict(
        thread_beyond_nut_mm=rg(stick),
        less_than_pitch=int(np.count_nonzero(stick < 0.40 - 1.0e-7)),
        thread_after_point_chamfer_0p10_mm=rg(stick - 0.10),
        forward_overlap_at_start_with_cradle_mm=rg(at_start),
        cradle_states=at_start.size,
        start_below_one_pitch=int(np.count_nonzero(at_start < 0.4 - 1e-7)),
        start_below_two_pitches=int(np.count_nonzero(at_start < 0.8 - 1e-7)),
        no_axial_pickup=int(np.count_nonzero(tool_drop <= 0.0)),
        accepted_start_and_end=int(
            np.count_nonzero(
                (stick >= 0.20 - 1e-7)
                & (net >= 0.25 - 1e-7)
                & (at_start >= 0.80 - 1e-7)
                & (tool_drop > 0)
            )
        ),
        printed_limits_independent_mm=[
            scale * printed,
            scale * (0.20 if catalogue else 0.08),
        ],
        cradle_to_seated_nut_mm=rg(tool_drop),
        tip_to_bowed_film_mm=rg(net),
        fixed_underhead_length_satisfying_all_mm=[
            round(float(screw_min.max()), 5),
            round(float(screw_max.min()), 5),
        ],
        cannot_start_without_cradle=int(np.count_nonzero(initial <= 0.0)),
        less_than_pitch_without_cradle=int(np.count_nonzero(initial < 0.4 - 1.0e-7)),
        tip_to_film_mm=rg(film),
        initial_at_film_mm=rg(initial),
        nut_axial_float_mm=rg(p - h - n),
        below_trial_goals=int(
            np.count_nonzero((stick < 0.20 - 1.0e-7) | (net < 0.25 - 1.0e-7))
        ),
        below_thread_goal=int(np.count_nonzero(stick < 0.20 - 1.0e-7)),
        below_film_goal=int(np.count_nonzero(net < 0.25 - 1.0e-7)),
        corners=len(stick),
        incomplete_or_touching=int(np.count_nonzero((stick < 0.0) | (net <= 0.0))),
        nominal_hex=af,
        pitch_radius_mm=28.50,
        ideal_m2_pass_radial_mm=0.10,
        rear_bore_radial_mm=0.35,
        centred_float_with_board_mm=0.30,
        scale_limit_percent_if_only_error=round(100 * 0.30 / 28.50, 4),
    )


def clamps(spec, spring, seat, uncertainty, peak=None):
    angles = np.deg2rad(spec["lock"]["angles_deg"])
    n = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    ref = spring["mesh_runs"][-1]["latched"]["radial_force_proxy_N"]
    k = ref / spec["lock"]["clip_set_mm"]
    # Frictionless ramp normal 45 deg. Fit translation with all three
    # reactions assumed active and no yaw. Classify failures, do not use them
    # as admissible forces. Critical deviations are relative to a mating pair.
    dk, dr, dz = uncertainty
    x = corners([(1.0, dk)] * 3 + [(0.0, dr)] * 3 + [(0.0, dz)] * 3)
    stiffness = k * x[:, :3]
    d = seat + x[:, 3:6] + x[:, 6:9]
    proj = n.T[None, :, :] * stiffness[:, None, :]
    u = np.linalg.solve(proj @ n, -proj @ d[:, :, None])[:, :, 0]
    travel = d + u @ n.T
    force = travel * stiffness
    if np.abs(force @ n).max() > 1.0e-7:
        raise ValueError("radial imbalance")
    shift = np.linalg.norm(u, axis=1)
    crest = (
        (spec["lock"]["clip_peak_mm"] if peak is None else peak) + x[:, 3:6] + u @ n.T
    )
    good = np.all((travel > 1e-8) & (travel < crest), axis=1) & (shift < 0.30)
    holds = force.sum(axis=1)
    # Worst gravity direction: lid below base. Retention of the upper
    # assembly is not a statement about lifting the entire device by its lid.
    wt = (
        sum(
            spec["printed"][k]["stl"]["volume_mm3"]
            for k in ["front", "button", "upper"]
        )
        * 1.27e-6
        * 9.81
    )
    area = 4 * pi * 1.5**2
    # 0.05 N illustrative duct reaction. Include overturning at R28.5
    # reacted on the opposite contact rim near R38.
    seal = 0.05 * (1.0 + 28.5 / 38.0)
    alternative = 0.02 * (1.0 + 28.5 / 38.0) + area * 0.002
    return dict(
        seat_mm=seat,
        peak_mm=spec["lock"]["clip_peak_mm"] if peak is None else peak,
        stiffness_range_fraction=dk,
        radial_error_mm=dr,
        axial_error_mm=dz,
        pair_states=len(x),
        active_within_offset_window=int(good.sum()),
        offset_window_mm=0.30,
        free_xy_magnitude_mm=rg(shift),
        min_free_travel_mm=rg(travel.min(axis=1)),
        valid_axial_reaction_N=rg(holds[good]) if good.any() else [],
        max_peak_assuming_xy_held_mm=rg(crest.max(axis=1)),
        held_above_point_55=int((crest.max(axis=1) > 0.55 + 1e-8).sum()),
        above_duct_gap_if_same_shift=int((shift >= 0.35 - 1e-6).sum()),
        above_012_registration_goal=int((shift > 0.12 + 1e-8).sum()),
        residual_2kPa_1g_duct_20mN_N=rg(holds[good] - wt - alternative)
        if good.any()
        else [],
        failed_2kPa_1g_duct_20mN=int(
            np.count_nonzero((~good) | (holds < wt + alternative))
        ),
        failed_2kPa_2g_duct_20mN=int(
            np.count_nonzero((~good) | (holds < 2 * wt + alternative))
        ),
        cover_gravity_1g_N=round(wt, 6),
        pad_area_mm2=round(area, 6),
        admissible_avg_pad_kPa_at_1g=rg(1000 * (holds[good] - wt - seal) / area)
        if good.any()
        else [],
        admissible_avg_pad_kPa_at_2g=rg(1000 * (holds[good] - 2 * wt - seal) / area)
        if good.any()
        else [],
        failed_3kPa_1g_screen=int(
            np.count_nonzero((~good) | (holds < wt + seal + area * 0.003))
        ),
    )


def stack(scale, lower_h=2.94, catalogue=False):
    # Measurands are local at each contact. The crown is an independent
    # blocking gauge, not a pad support. Use both head sizes even in the
    # intermediate run, since these are limits from a seller drawing.
    scenarios = [
        ("groove_from_pcb", 6.54, 0.15),
        ("upper_height", 2.50, 0.08),
        ("crown", 1.65, 0.15),
        ("washer", 0.50, 0.05),
        ("ear", 1.00, 0.08),
        ("waist", lower_h, 0.08),
        ("inner", 5.72, 0.08),
        ("land", 1.89, 0.08),
        ("pad", 2.0, 0.10),
    ]
    if catalogue:
        # Apply the shop's 0.20 mm separately to each local resin height.
        # Groove datum includes both tray-to-board and lid-to-rim resin
        # dimensions plus PCB thickness, so allow 0.20 + 0.20 + 0.10.
        scenarios = [
            (
                n,
                x,
                (
                    0.5
                    if n == "groove_from_pcb"
                    else d
                    if n in ("crown", "washer", "pad")
                    else 0.20
                ),
            )
            for n, x, d in scenarios
        ]
    limits = [
        (v, tol * (1.0 if name == "crown" and scale else scale))
        for name, v, tol in scenarios
    ]
    f, h, k, w, e, l, b, r, pad = corners(limits).T
    free = f - h - w - r
    head = f - h - k - w - e
    seam = f - h - l - w
    ceiling = f - w - b
    defl = 100 * (pad - free) / pad
    choices = np.arange(-2, 3, dtype=float) * 0.10
    alternatives = (
        100 * (pad[:, None] - free[:, None] + choices[None, :]) / pad[:, None]
    )
    matched = (alternatives >= 10 - 1.0e-7) & (alternatives <= 25 + 1.0e-7)
    # Same row of axial variables appears in both height corners.
    independent = all(
        abs(a[0] - a[-1]) < 1e-9
        for a in np.moveaxis(
            defl.reshape(tuple(2 if tol else 1 for _, tol in limits)), 2, -1
        ).reshape(-1, len(set(k)))
    )
    if not independent:
        raise ValueError("changed pad preload across head sizes")
    return dict(
        cases=len(f),
        dimensions_mm={
            k: [round(v, 6), round(d, 6)]
            for (k, _, _), (v, d) in zip(scenarios, limits)
        },
        free_pad_space_mm=rg(free),
        compression_percent=rg(defl),
        independent_of_head_height=independent,
        head_to_hood_mm=rg(head),
        by_crown_mm={str(round(float(t), 4)): rg(defl[k == t]) for t in sorted(set(k))},
        free_thickness_for_17p5_percent_mm=rg(free / 0.825),
        no_preload=int(np.count_nonzero(defl <= 1e-7)),
        just_touching=int(np.count_nonzero(abs(defl) <= 1e-7)),
        above_30_percent=int(np.count_nonzero(defl > 30.0 + 1e-7)),
        target_10_to_25=int(np.count_nonzero(matched[:, 2])),
        possible_with_single_site_trim=int(np.count_nonzero(matched.any(axis=1))),
        by_trim_count={
            f"{adj:+.2f}": int(z.sum()) for adj, z in zip(choices, matched.T)
        },
        lower_seam_mm=rg(seam),
        inner_top_space_mm=rg(ceiling),
        hard_hit=int(
            np.count_nonzero((seam < -1e-6) | (ceiling < -1e-6) | (head < -1e-6))
        ),
    )


def seating():
    # Apparent overlap of the planes. Conservative assumed edge breaks, not
    # a measurement of thread root or proof of joint strength.
    head_r = 3.5 / 2 - 0.1
    bore_r = (2.80 + 0.1) / 2
    ecc = 0.10
    ring = head_r - bore_r - ecc
    # Model the under-head relief radius as 1.2. Even if it crosses the
    # ear ID use the larger circle enclosing both holes about the screw axis.
    blocked_r = max(1.2, bore_r + ecc)
    guarantee = pi * (head_r**2 - blocked_r**2)
    if ring < 0.075 or guarantee < 0.8:
        raise ValueError("no bearing ring")

    def shoulder_clearance(bore, shoulder, offset):
        return round(0.5 * (bore - shoulder) - offset, 6)

    pin = shoulder_clearance(2.80, 2.40, 0.20)
    if pin > 0 or shoulder_clearance(2.80, 2.40, 0.10) <= 0:
        raise ValueError("fillet counterexample lost")
    return dict(
        radial_fillets=dict(
            ear_id_mm=2.80,
            minimum_inspected_id_mm=2.70,
            minimum_clearance_at_offset_010_mm=shoulder_clearance(2.70, 2.40, 0.10),
            shoulder_d_example_mm=2.40,
            at_offset_020_mm=pin,
            at_offset_010_mm=shoulder_clearance(2.80, 2.40, 0.10),
            rule="Positive clearance (actual bore minus root shoulder)/2 minus actual eccentricity, and flush underside contact are independently required.",
        ),
        minimum_effective_head_d_mm=head_r * 2,
        maximum_printed_ear_id_mm=2 * bore_r,
        underhead_relief_assumed_d_mm=2.40,
        max_true_offset_mm=ecc,
        guaranteed_annular_width_mm=round(ring, 6),
        guaranteed_concentric_area_mm2=round(guarantee, 6),
        effective_head_area_if_centered_mm2=round(pi * (head_r**2 - bore_r**2), 6),
        note="Conditional planar footprint only if seated. A projecting shoulder can prevent contact. Verify bearing face, fillet, edge breaks, flatness and creep on a coupon.",
    )


def interaction(stat):
    result = []
    area = pi * (3.0**2 - 1.5**2) / 4.0
    data = stat["moderate"]
    weight = data["cover_gravity_1g_N"]
    soft = 0.002 * data["pad_area_mm2"]
    for length, loss in [(5.84, d) for d in (0.0, 0.01, 0.04, 0.08, 0.15)]:
        # Illustrative homogeneous full-section response. Silicone grade,
        # contact areas, compression set and geometric imperfections are unknown.
        f = 2.0 * area * loss / length
        total = f * (1.0 + 28.5 / 38.0) + weight + soft
        result.append(
            dict(
                height_loss_mm=loss,
                estimated_tube_reaction_N=round(f, 6),
                opposing_load_N=round(total, 6),
                residual_vs_moderate_min_N=round(
                    data["valid_axial_reaction_N"][0] - total, 6
                ),
                button_air_remaining_mm=round(max(0, 0.10 - loss), 4),
                possible_switch_prepress_mm=round(max(0, loss - 0.10), 4),
            )
        )
    return dict(
        assumed_tube_modulus_MPa=2.0,
        screen_pressure_target_kPa=2.0,
        tube_area_mm2=round(area, 5),
        note="Sensitivity only. Assumes the same closure error at the button and the mic. Switch reaction, nonlinear elasticity and friction omitted.",
        cases=result,
    )


def common_trim(gaps, heights):
    """One seat-height option for all four pads. Positive raises the base."""
    proof = {}
    for adj in (-0.20, -0.10, 0.0, 0.10, 0.20):
        c = [round(100 * (1 - (g - adj) / p), 6) for g, p in zip(gaps, heights)]
        proof[f"{adj:+.2f}"] = dict(
            compression_percent=c, all_sites_in_window=all(10 <= x <= 25 for x in c)
        )
    return dict(
        gaps_mm=gaps,
        pads_with_tape_mm=heights,
        trials=proof,
        acceptable=[k for k, x in proof.items() if x["all_sites_in_window"]],
    )


def main():
    spec, elastic = read("checks"), read("spring")
    lock = spec["lock"]
    ss = lock["clip_set_mm"]
    depth = spec["variants"]["vent"]["seats"]["nut_pocket_depth_mm"]
    low = lock["lower_top_mm"] - lock["base_z_mm"]
    stat = dict(
        nominal=clamps(spec, elastic, ss, (0.0, 0.0, 0.0)),
        moderate=clamps(spec, elastic, ss, (0.15, 0.08, 0.05)),
        loose=clamps(spec, elastic, ss, (0.25, 0.15, 0.10)),
        independent_resin=clamps(spec, elastic, ss, (0.25, 0.40, 0.40)),
    )
    result = dict(
        model="Independent endpoint stress cases only. Resin dimensions under 100 mm. No process distribution, nominal spring uses E 2100 MPa. Compression excludes pad seating force, measured separately. No creep or friction.",
        cautions="Active contacts require 0 < travel < crest, offset < 0.30 mm. Self-centering assumes free translation, no rotation. Resin extremes outside the calibrated motion range are counterexamples, not load ratings.",
        bolts={
            k: bolts(scale, depth, k == "catalogue")
            for k, scale in [("nominal", 0), ("broad", 1), ("catalogue", 1)]
        },
        stack={
            k: stack(scale, low, k == "catalogue")
            for k, scale in [
                ("nominal", 0),
                ("moderate", 0.5),
                ("broad", 1),
                ("catalogue", 1),
            ]
        },
        trim_examples=dict(
            nominal=common_trim([1.65] * 4, [2.0] * 4),
            high_gap=common_trim([1.87, 1.91, 1.93, 1.86], [2.0] * 4),
            incompatible=common_trim([1.44, 1.84, 1.75, 1.60], [2.0] * 4),
        ),
        bearing=seating(),
        fastening_limits_mm=dict(
            support_above_bottom=[10.40, 0.10],
            nut_stop_depth=[4.30, 0.10],
            board=[1.60, 0.10],
            washer=[0.50, 0.05],
            ear=[1.0, 0.08],
            nut=[1.60, 0.06],
            under_head=[12.0, 0.35],
            signed_tape_face_inset=[0.00, 0.05],
            added_inward_film_bow=[0, 0.10],
            cradle=[2.00, 0.10],
        ),
        latch=stat,
        seal_and_switch=interaction(stat),
    )
    for mode, sample in [("moderate", "held_070"), ("loose", "held_091")]:
        test = next(a for a in elastic["cases"] if a[0] == sample)
        if test[-1] < stat[mode]["max_peak_assuming_xy_held_mm"][1]:
            raise ValueError("strain model did not reach selected travel")
    if elastic["cases"][0][-1] != ss or elastic["modulus_assumed_MPa"] != 2100:
        raise ValueError("mismatched spring")
    if (
        stat["nominal"]["failed_3kPa_1g_screen"]
        or not stat["loose"]["failed_3kPa_1g_screen"]
    ):
        raise ValueError("retention sensitivity not bracketed")
    if (
        result["stack"]["nominal"]["compression_percent"] != [17.5, 17.5]
        or not result["stack"]["broad"]["no_preload"]
    ):
        raise ValueError("foam compression control")
    if result["bolts"]["nominal"]["thread_beyond_nut_mm"] != [1.20, 1.20]:
        raise ValueError("screw stack")
    broad = result["bolts"]["broad"]
    if (
        result["stack"]["broad"]["hard_hit"]
        or broad["incomplete_or_touching"]
        or broad["below_trial_goals"]
        or broad["cradle_to_seated_nut_mm"][0] <= 0
        or not broad["cannot_start_without_cradle"]
        or broad["start_below_two_pitches"]
    ):
        raise ValueError("fastening, hard stop, or fixture outside the trial window")
    if (
        not result["stack"]["catalogue"]["hard_hit"]
        or not result["bolts"]["catalogue"]["below_trial_goals"]
        or result["trim_examples"]["incompatible"]["acceptable"]
    ):
        raise ValueError("tolerance negative controls lost")
    for label, expected in dict(
        foam_land_z_mm=2.39,
        upper_base_mm=4.04,
        ear_top_mm=1.50,
        nut_z_mm=-7.70,
        shell_floor_z_mm=-12.0,
        screw_length_mm=12.0,
        cradle_projection_mm=2.0,
        base_z_mm=0.5,
        seat_z_mm=6.54,
        foam_compressed_mm=1.65,
        inner_top_mm=6.22,
        ear_hole_d_mm=2.80,
        lower_top_mm=3.44,
        foam_thickness_mm=2.0,
        button_air_mm=0.10,
        hex_af_mm=4.4,
        clip_set_mm=0.23,
        clip_peak_mm=0.40,
    ).items():
        if abs(lock[label] - expected) > 1e-6:
            raise ValueError(label)
    (OUT / "tolerances.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    for group in ("stack", "bolts", "latch"):
        for name, case in result[group].items():
            print(
                group,
                name,
                {
                    k: v
                    for k, v in case.items()
                    if k
                    in (
                        "compression_percent",
                        "hard_hit",
                        "target_10_to_25",
                        "thread_beyond_nut_mm",
                        "forward_overlap_at_start_with_cradle_mm",
                        "tip_to_bowed_film_mm",
                        "below_trial_goals",
                        "failed_2kPa_1g_duct_20mN",
                        "valid_axial_reaction_N",
                        "max_peak_assuming_xy_held_mm",
                    )
                },
            )


if __name__ == "__main__":
    main()
