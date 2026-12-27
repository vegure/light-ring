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


def bolts(scale=1.0, depth=4.10):
    # A = base outside to PCB support; P = outside to nut bearing face.
    # Threaded length measured UNDER the head. Use the real screw, not
    # only its nominal catalogue length, when checking the two end witnesses.
    a, p, t, w, e, n, L, h = corners(
        [
            (v, scale * dv)
            for v, dv in [
                (10.40, 0.10),
                (depth, 0.10),
                (1.6, 0.10),
                (0.50, 0.05),
                (0.80, 0.08),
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
        np.array([2.10 - scale * 0.10, 2.10 + scale * 0.10])
        if scale
        else np.array([2.10])
    )
    at_start = L + n + supports[:, None] - stack
    tool_drop = p - n - supports[:, None]
    # Inner edge of film may bow inward by 0.10 in the broad trial.
    net = film - 0.10 * scale
    screw_min = stack - p + n + 0.20
    screw_max = stack - h - 0.25 - 0.10 * scale
    af = []
    for pocket in [4.20, 4.30, 4.40]:
        flat = 4.0
        af.append(
            dict(
                across_flats_mm=pocket,
                radial_float_min_mm=round((pocket - flat) / 2, 4),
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
        centred_float_with_board_mm=0.25,
        scale_limit_percent_if_only_error=round(100 * 0.25 / 28.50, 4),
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
        held_above_point_58=int((crest.max(axis=1) > 0.58).sum()),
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


def stack(scale, lower_h=2.80):
    # Measurands are local at each contact. The crown is an independent
    # blocking gauge, not a pad support. Use both head sizes even in the
    # intermediate run, since these are limits from a seller drawing.
    scenarios = [
        ("groove_from_pcb", 6.54, 0.15),
        ("upper_height", 2.70, 0.08),
        ("crown", 1.65, 0.15),
        ("washer", 0.50, 0.05),
        ("ear", 0.80, 0.08),
        ("waist", lower_h, 0.08),
        ("inner", 5.70, 0.08),
        ("land", 2.50, 0.08),
        ("pad", 1.0, 0.06),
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
        free_thickness_for_16_percent_mm=rg(free / 0.84),
        no_preload=int(np.count_nonzero(defl <= 1e-7)),
        just_touching=int(np.count_nonzero(abs(defl) <= 1e-7)),
        above_30_percent=int(np.count_nonzero(defl > 30.0 + 1e-7)),
        target_10_to_25=int(np.count_nonzero(matched[:, 2])),
        possible_with_single_site_trim=int(np.count_nonzero(matched.any(axis=1))),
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
    bore_r = (2.64 + 0.1) / 2
    ecc = 0.20
    ring = head_r - bore_r - ecc
    # Model the under-head relief radius as 1.2. Even if it crosses the
    # ear ID use the larger circle enclosing both holes about the screw axis.
    blocked_r = max(1.2, bore_r + ecc)
    guarantee = pi * (head_r**2 - blocked_r**2)
    if ring < 0.075 or guarantee < 0.8:
        raise ValueError("no bearing ring")

    def shoulder_clearance(bore, shoulder, offset):
        return round(0.5 * (bore - shoulder) - offset, 6)

    pin = shoulder_clearance(2.64, 2.40, 0.20)
    if pin >= 0 or shoulder_clearance(2.64, 2.40, 0.10) <= 0:
        raise ValueError("fillet counterexample lost")
    return dict(
        radial_fillets=dict(
            ear_id_mm=2.64,
            shoulder_d_example_mm=2.40,
            at_offset_020_mm=pin,
            at_offset_010_mm=shoulder_clearance(2.64, 2.40, 0.10),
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
                nominal_button_unused_travel_mm=round(0.25 - loss, 4),
            )
        )
    return dict(
        assumed_tube_modulus_MPa=2.0,
        measured_pressure_target_kPa=2.0,
        tube_area_mm2=round(area, 5),
        note="Sensitivity only. Assumes the same closure error at the button and the mic. Switch reaction, nonlinear elasticity and friction omitted.",
        cases=result,
    )


def main():
    spec, elastic, layers = read("checks"), read("spring"), read("layers")
    ss = spec["lock"]["clip_set_mm"]
    fdm = layers["recommended_trial"]["latched"]
    reference = next(
        row
        for row in next(iter(layers["meridians"].values()))
        if row["layer"] == 0.10 and row["first"] == 0.20
    )
    depth = spec["variants"]["vent"]["seats"]["nut_pocket_depth_mm"]
    low = spec["lock"]["lower_top_mm"] - spec["lock"]["base_z_mm"]
    stat = dict(
        nominal=clamps(spec, elastic, ss, (0.0, 0.0, 0.0)),
        layer_estimate=clamps(
            spec, elastic, fdm, (0.0, 0.0, 0.0), layers["recommended_trial"]["peak"]
        ),
        trial_moderate=clamps(
            spec, elastic, fdm, (0.15, 0.08, 0.05), layers["recommended_trial"]["peak"]
        ),
        common_first_020_moderate=clamps(
            spec, elastic, reference["latched"], (0.15, 0.08, 0.05), reference["peak"]
        ),
        moderate=clamps(spec, elastic, ss, (0.15, 0.08, 0.05)),
        loose=clamps(spec, elastic, ss, (0.25, 0.15, 0.10)),
    )
    result = dict(
        model="Screening only. Opposing force includes a hypothetical 0.05 N duct, 1.27 g/cc solid cap. No creep or friction.",
        cautions="Independent extremes, not statistics. Negative pressure capacity indicates rejection. No measured printer capability.",
        bolts={k: bolts(s, depth) for k, s in [("nominal", 0.0), ("broad", 1.0)]},
        stack={
            k: stack(s, low)
            for k, s in [("nominal", 0.0), ("moderate", 0.5), ("broad", 1.0)]
        },
        bearing=seating(),
        fastening_limits_mm=dict(
            support_above_bottom=[10.40, 0.10],
            nut_stop_depth=[4.10, 0.10],
            board=[1.60, 0.10],
            washer=[0.50, 0.05],
            ear=[0.80, 0.08],
            nut=[1.60, 0.06],
            under_head=[12.0, 0.35],
            signed_tape_face_inset=[0.00, 0.05],
            added_inward_film_bow=[0, 0.10],
            cradle=[2.10, 0.10],
        ),
        latch=stat,
        seal_and_switch=interaction(stat),
    )
    for mode, sample in [("moderate", "held_070"), ("loose", "held_091")]:
        case = next(s for s in elastic["cases"] if s[0] == sample)
        if case[-1] < stat[mode]["max_peak_assuming_xy_held_mm"][1]:
            raise ValueError("strain model did not reach selected travel")
    if (
        layers["meridians"].keys() != {str(t) for t in spec["lock"]["angles_deg"]}
        or elastic["cases"][0][-1] != ss
    ):
        raise ValueError("analysis inputs do not match the lid")
    if (
        stat["nominal"]["failed_3kPa_1g_screen"]
        or not stat["loose"]["failed_3kPa_1g_screen"]
    ):
        raise ValueError("retention sensitivity check not bracketed")
    if (
        result["stack"]["nominal"]["compression_percent"] != [16.0, 16.0]
        or not result["stack"]["broad"]["no_preload"]
    ):
        raise ValueError("foam compression control")
    if result["bolts"]["nominal"]["thread_beyond_nut_mm"] != [1.20, 1.20]:
        raise ValueError("screw stack")
    if (
        result["stack"]["broad"]["hard_hit"]
        or result["bolts"]["broad"]["incomplete_or_touching"]
    ):
        raise ValueError("hard stop or incomplete thread engagement in test extremes")
    broad = result["bolts"]["broad"]
    if (
        broad["below_trial_goals"]
        or broad["cradle_to_seated_nut_mm"][0] <= 0
        or not broad["cannot_start_without_cradle"]
        or broad["forward_overlap_at_start_with_cradle_mm"][0] < 1.2
    ):
        raise ValueError("missing cradle test or stock length margin")
    for label, expected in dict(
        foam_land_z_mm=3.0,
        upper_base_mm=3.84,
        ear_top_mm=1.30,
        nut_z_mm=-7.90,
        shell_floor_z_mm=-12.0,
        screw_length_mm=12.0,
        cradle_projection_mm=2.1,
        base_z_mm=0.5,
    ).items():
        if abs(spec["lock"][label] - expected) > 1e-6:
            raise ValueError(label)
    (OUT / "tolerances.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    print(result["stack"])
    print(stat)
    print(result["bolts"]["broad"])


if __name__ == "__main__":
    main()
