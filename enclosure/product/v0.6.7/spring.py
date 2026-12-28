# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["numpy<2.3","scipy","trimesh==5.2.6","cadquery==2.5.2"]
# ///
"""Q4 plane-stress screening of one clip in the free CAD cross section.

This is an explicitly assumed, homogeneous linear elastic material. Prescribed
cam motion and approximate contact patches; no endurance or strength rating.
"""

from pathlib import Path
import json, math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

import mount as c

# Nominal short-term elastic screening. Product observations override this assumption.
# JLC 8001 flexural modulus as an elastic proxy, not a tensile or fatigue test.
E = 2100.0
NU = 0.36
GAUSS = 1 / math.sqrt(3)
# Direction is the force exerted by a frictionless female ramp on the arm.
CASES = [
    ("latched", c.PEAK_Z, c.SHOULDER, -1.0, c.SET),
    ("crossing", c.PEAK_Z - 0.05, c.PEAK_Z + 0.05, 0.0, c.PEAK),
    ("entry", c.PEAK_Z - 0.19, c.PEAK_Z, 1.0, c.PEAK),
    ("tight", c.PEAK_Z - 0.05, c.PEAK_Z + 0.05, 0.0, c.PEAK + 0.15),
    ("held_070", c.PEAK_Z - 0.05, c.PEAK_Z + 0.05, 0.0, 0.70),
    ("held_091", c.PEAK_Z - 0.05, c.PEAK_Z + 0.05, 0.0, 0.91),
]


def model(n, straight=False):
    # Exact shoulders, two circular root fillets and a straight stem to maximise effective length.
    levels = sorted(
        set(
            [c.TIP, c.PEAK_Z + c.NOSE - c.TOE - c.BEAM, c.PEAK_Z, c.NECK, 4.8, c.ROOT]
            + [x for _, a, b, *_ in CASES for x in [a, b]]
        )
    )
    h = c.BEAM / n
    # Parameterise the two arcs separately, then connect corresponding
    # points. Constant-z rows collapse at the horizontal tangent of the
    # shorter fillet, producing a spurious strain spike in the shank.
    n1, n2 = max(4, round(n * 0.62)), max(3, round(n * 0.38))
    t = np.r_[np.linspace(0, 0.62, n1 + 1)[:-1], np.linspace(0.62, 1.0, n2 + 1)]
    theta_l = t * math.pi / 2
    theta_r = np.minimum(1.0, t / 0.62) * math.pi / 2
    zl = c.ROOT + c.FILLET_IN * np.sin(theta_l)
    zr = (
        c.ROOT
        + c.FILLET_OUT * np.sin(theta_r)
        + (c.FILLET_IN - c.FILLET_OUT) * np.maximum(0.0, t - 0.62) / 0.38
    )
    z = np.concatenate(
        [
            np.linspace(a, b, max(2, math.ceil((b - a) / h)) + 1)[:-1]
            for a, b in zip(levels, levels[1:])
        ]
        + [zl]
    )
    z_r = z.copy()
    z_r[-len(t) :] = zr
    left = np.full_like(z, c.STEM)
    right = np.where(
        z < c.PEAK_Z + c.NOSE - c.TOE - c.BEAM,
        c.NOSE - abs(z - c.PEAK_Z),
        left + c.BEAM,
    )
    left[-len(t) :] -= c.FILLET_IN * (1.0 - np.cos(theta_l))
    right[-len(t) :] += c.FILLET_OUT * (1.0 - np.cos(theta_r))
    if straight:
        left[:] = c.STEM
        right[:] = c.STEM + c.BEAM
        z_r[:] = z
    u = np.linspace(0, 1, n + 1)[None, :]
    xx = left[:, None] + (right - left)[:, None] * u
    zz = z[:, None] + (z_r - z)[:, None] * u
    xy = np.stack((xx, zz), axis=-1).reshape(-1, 2)
    start = np.arange(len(xy)).reshape(-1, n + 1)[:-1, :-1].ravel()
    idx = start[:, None] + [0, 1, n + 2, n + 1]
    return xy, idx, z


def solve(n, straight=False, save=None):
    xy, e, z = model(n, straight)
    N = xy.shape[0] * 2
    nodes = xy[e]
    dof = np.stack((2 * e, 2 * e + 1), axis=2).reshape(len(e), 8)
    D = E / (1.0 - NU**2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])
    ke = np.zeros((len(e), 8, 8))
    strains = []
    area = 0.0
    for r, s in [(x, y) for x in (-GAUSS, GAUSS) for y in (-GAUSS, GAUSS)]:
        dh = 0.25 * np.array(
            [[s - 1, 1 - s, 1 + s, -1 - s], [r - 1, -1 - r, 1 + r, 1 - r]]
        )
        j = dh @ nodes
        det = np.linalg.det(j)
        if det.min() <= 0:
            raise ValueError("folded element")
        g = np.linalg.inv(j) @ dh
        B = np.zeros((len(e), 3, 8))
        B[:, 0, ::2] = B[:, 2, 1::2] = g[:, 0]
        B[:, 1, 1::2] = B[:, 2, ::2] = g[:, 1]
        ke += (B.transpose(0, 2, 1) @ D @ B) * (2 * c.HALF * det[:, None, None])
        area += det.sum()
        strains.append(B)
    row = np.broadcast_to(dof[:, :, None], ke.shape)
    col = np.broadcast_to(dof[:, None, :], ke.shape)
    K = coo_matrix((ke.ravel(), (row.ravel(), col.ravel())), shape=(N, N)).tocsc()
    free = N - 2 * (n + 1)
    lu = splu(K[:free, :free])
    result = dict(quads=len(e), nodes=len(xy), section_mm2=round(float(area), 6))
    if straight:
        f = np.zeros(N)
        f[: 2 * (n + 1) : 2] = -1 / (n + 1)
        u = lu.solve(f[:free])
        length = z[-1] - z[0]
        I = 2 * c.HALF * c.BEAM**3 / 12
        beam = length**3 / (3 * E * I)
        return float(np.sum(f[:free] * u) / beam)
    crest_id = np.argmin(abs(z - c.PEAK_Z)) * (n + 1) + n
    root = nodes[:, :, 1].mean(axis=1) >= 4.8
    for name, a, b, slope, travel in CASES:
        f = np.zeros(N)
        # Negative radial unit force. Seated contact has a 45 degree normal,
        # so the two force components have equal magnitude.
        for i, (low, hi) in enumerate(zip(z, z[1:])):
            if low < a - 1.0e-7 or hi > b + 1.0e-7:
                continue
            for k in (i, i + 1):
                q = 2 * (k * (n + 1) + n)
                f[q : q + 2] += np.array([-1.0, slope]) * (hi - low) / (2 * (b - a))
        residual = f[::2].sum() + 1
        if abs(residual) > 1e-6:
            raise ValueError("contact mesh")
        u = np.zeros(N)
        u[:free] = lu.solve(f[:free])
        # Plate seated: close the mean normal interference. At peak and
        # for removal prescribe the radial position of the actual crest.
        response = np.sum(f * u) if name == "latched" else -u[2 * crest_id]
        if not np.all(np.isfinite(u)) or not (response > 0 and math.isfinite(response)):
            raise ValueError("invalid compliance")
        force = travel / response
        u *= force
        residual = K @ u - force * f
        error = np.linalg.norm(residual[:free])
        if error > 1.0e-6:
            raise ValueError("force equilibrium failed")
        eps = np.stack([(B @ u[dof, None])[:, :, 0] for B in strains])
        p, q, g = eps.transpose(2, 0, 1)
        principal = (p + q) / 2 + 0.5 * np.hypot(p - q, g)
        maximum = principal[:, root].max()
        result[name] = dict(
            radial_force_proxy_N=round(float(force), 5),
            crest_inward_mm=round(float(-u[2 * crest_id]), 6),
            max_root_tensile_strain_pct=round(float(maximum) * 100, 5),
            error_N=float(error),
        )
        if save and name == "crossing":
            np.savez_compressed(
                save,
                nodes=xy,
                elements=e,
                U=u.reshape(-1, 2),
                tensile=principal.mean(axis=0),
                area=area,
            )
    return result


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesh", type=Path, help="optional temporary mesh for plots")
    args = parser.parse_args()
    records = [
        solve(n, save=args.mesh if n == 48 else None) for n in (8, 16, 24, 32, 48)
    ]
    ratio = solve(16, True)
    if abs(ratio - 1) > 0.05:
        raise ValueError("beam control failed")
    v = c.shape(c.blade()).Volume() / (2 * c.HALF)
    if abs(records[-1]["section_mm2"] - v) > 0.001:
        raise ValueError("clip outline mismatch")
    for key, *_ in CASES:
        if (
            abs(
                records[-1][key]["radial_force_proxy_N"]
                / records[-2][key]["radial_force_proxy_N"]
                - 1
            )
            > 0.01
        ):
            raise ValueError("stiffness resolution")
        if (
            abs(
                records[-1][key]["max_root_tensile_strain_pct"]
                / records[-2][key]["max_root_tensile_strain_pct"]
                - 1
            )
            > 0.03
        ):
            raise ValueError("strain resolution")
    result = dict(
        reference="Free cam section from mount.py. 2D Q4 plane stress, fully fixed skin side, assumed isotropic, small strains. No strength criterion.",
        modulus_assumed_MPa=E,
        nu=NU,
        depth_mm=2 * c.HALF,
        root_z_min_mm=4.8,
        cad_area_mm2=v,
        uniform_beam_FEA_to_Euler_ratio=ratio,
        cases=CASES,
        mesh_runs=records,
    )
    (c.HERE / "output" / "spring.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(records[-1]))


if __name__ == "__main__":
    main()
