"""Open-loop source-vector replay, keeping the electrical drive identical."""

from pathlib import Path
import argparse
from run import parameters, Mesh, points, write_table
import numpy as np

PEAKS = ("pcb", "cell", "core", "surface", "RT1", "RT2", "U2", "led", "front", "rear")


def scenarios():
    # Strict one-second comparisons keep the original source timing.
    for pose in ["flat", "standing"]:
        for variant, flow in [
            ("closed", "none"),
            ("vent", "duct"),
            ("vent", "none"),
            ("vent", "ideal"),
        ]:
            yield pose, "medium", variant, flow, 84, 1, 1800, {}
    for key in ["usb", "warm"]:
        for v in ("closed", "vent"):
            yield "flat", key, v, "duct" if v == "vent" else "none", 84, 1, 1800, {}
    # 5 s block means for economical paired material and grid comparisons.
    for v in ("closed", "vent"):
        for n in (70, 84, 112):
            yield "flat", "medium", v, "duct" if v == "vent" else "none", n, 5, 1800, {}
    # Same first 180 s of USB power; repeated rather than interpolated
    # at 0.5 s. Compare the temporal discretisation independent of control.
    for dt in (0.5, 1, 2, 5):
        yield "flat", "usb", "vent", "duct", 84, dt, 180, {}
    for label, changes in [
        ("conductive_low", dict(k=0.20, k_white=0.20, k_black=0.20)),
        ("conductive_high", dict(k=0.35, k_white=0.35, k_black=0.35)),
        ("clear_high", dict(k=0.54)),
        (
            "mass_low",
            dict(
                rho_kg_m3=1100,
                white_rho=1100,
                black_rho=1120,
                cp_J_kgK=1300,
                white_cp=1300,
                black_cp=1300,
            ),
        ),
        (
            "mass_high",
            dict(
                rho_kg_m3=1300,
                white_rho=1300,
                black_rho=1180,
                cp_J_kgK=2100,
                white_cp=2100,
                black_cp=2100,
            ),
        ),
        ("emissivity_low", dict(emissivity=0.80)),
        ("emissivity_high", dict(emissivity=0.97)),
        ("weak_cavity", dict(air_factor=0.75, cavity_rad_W_m2K=3)),
        ("strong_cavity", dict(air_factor=1.25, cavity_rad_W_m2K=6)),
        ("absorb_more", dict(escape=0.175 * 0.3519)),
        ("absorb_less", dict(escape=0.15)),
        ("cell_near_pcb", dict(center_z_mm=-4.85)),
        ("cell_near_rear", dict(center_z_mm=-5.35)),
    ]:
        yield (
            "flat",
            "medium",
            "vent",
            "duct",
            84,
            5,
            1800,
            dict(label=label, **changes),
        )
    for flow in ("duct", "restricted", "none", "ideal"):
        yield "standing", "medium", "vent", flow, 84, 5, 1800, {}


def solve(root, spec, observe=None):
    pose, key, variant, flow, n, dt, duration, changes = spec
    opts = dict(changes)
    label = opts.pop("label", "base")
    escape = opts.pop("escape", None)
    extra = {
        ("pack." if k == "center_z_mm" else "case.") + k: v for k, v in opts.items()
    }
    p = parameters(
        {"case.pose": pose, "case.variant": variant, "case.flow_model": flow, **extra}
    )
    mesh = Mesh(p, n)
    mesh.prepare(dt)
    mesh.rim_ids = np.flatnonzero(mesh.area_face[2])
    mesh.bw = mesh.C[mesh.boards] / mesh.C[mesh.boards].sum()
    # Shared per-source heat history from the ordinary closed geometry.
    src = root / pose / "closed" / key
    ambient = 35 if key == "warm" else 25
    with np.load(src / "sources.npz") as a:
        assert a["keys"].tolist() == mesh.keys
        power = a["W"][:duration]
    assert len(power) == duration
    if escape is not None:
        # Keep the assumed 17.5% radiant conversion of RGB electrical power
        # fixed. Reallocate only the share reabsorbed in the front cover.
        power[:, mesh.photons] *= (0.175 - escape) / 0.075
    if dt > 1:
        power = power.reshape(-1, int(dt), len(mesh.keys)).mean(1)
    elif dt < 1:
        power = np.repeat(power, round(1 / dt), axis=0)
    T = np.zeros(mesh.size)
    peaks = {k + "_C": ambient for k in PEAKS}
    joules = np.zeros(4)
    highest_flow = 0.0
    for P in power:
        T, flux, error = mesh.step(T, P, ambient)
        assert abs(error) < 1e-6
        joules += flux * dt
        highest_flow = max(highest_flow, mesh.duct.flow)
        row = points(mesh, T, ambient)
        if observe is not None:
            observe(mesh, row)
        for k in peaks:
            peaks[k] = max(peaks[k], row[k])
    initial_heat_J = power.sum() * dt
    balance = initial_heat_J - mesh.C @ T - joules.sum()
    assert abs(balance) < 1e-5
    return dict(
        pose=pose,
        case=key,
        variant=variant,
        flow=flow,
        grid=n,
        dt_s=dt,
        seconds=duration,
        label=label,
        **peaks,
        heat_J=initial_heat_J,
        vent_J=joules[3],
        peak_flow_mL_min=highest_flow * 6e7,
        error_J=balance,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stop", type=int, default=100)
    parser.add_argument("--name", default="sensitivity.csv")
    args = parser.parse_args()
    rows = []
    for i, job in enumerate(scenarios()):
        if args.start <= i < args.stop:
            row = solve(args.root, job)
            print(i, *list(row.values())[:11], flush=True)
            rows.append(row)
            write_table(rows, args.root / args.name)


if __name__ == "__main__":
    main()
