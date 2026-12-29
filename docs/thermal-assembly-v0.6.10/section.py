"""Stationary radial cut used to estimate effective PCB-edge links, v0.6.10 sealed.
x=0 at board edge; z down from top of PCB. Compute heat per unit arc length
between two unit-temperature-difference sections, not to the environment.
The inner plane of the sampled wall column is an interface to the 3D model.
"""

import numpy as np
import csv
import sys
import hashlib
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from pathlib import Path

here = Path(__file__).resolve().parent
arcs = [(22, 28), (50, 71), (200, 207), (328, 336)]


def sample(p):
    assert (
        hashlib.sha256(Path(p).read_bytes()).hexdigest()
        == "ac595bab345273e391ada4a603ec74b418d12158e29e95ada10426e4df22f267"
    )
    with np.load(p) as z:
        art = np.unpackbits(z["data"], axis=2)
    theta = np.deg2rad(
        np.concatenate(
            [np.linspace(a, b, (b - a) * 50, endpoint=False) + 0.01 for a, b in arcs]
        )
    )[:, None]
    r = 37.0 - (np.arange(40) + 0.5) * 0.025
    i = ((np.sin(theta) * r + 40) / 0.025).astype(int)
    j = ((np.cos(theta) * r + 40) / 0.025).astype(int)
    m = art[:, i, j]
    assert m[0].mean() > 0.99
    return np.c_[37 - r, np.mean(m[1:], axis=1).T]


def split(nodes, h):
    return np.concatenate(
        [
            np.linspace(a, b, max(1, round((b - a) / h)) + 1)[:-1]
            for a, b in zip(nodes, nodes[1:])
        ]
        + [[nodes[-1]]]
    )


def local(
    lap=False,
    contact=0.002,
    void=0.0,
    kfill=1.5,
    kcase=0.28,
    wall=0.65,
    gap=1.0,
    step=0.025,
    cu=0.65,
):
    length = 0.037 * np.deg2rad(sum(b - a for a, b in arcs))
    assert 0 <= void < gap
    # Include a full 1 mm radial PCB section and the solder resist on both faces.
    xr = split(sorted(set([-1.0, -0.8, 0.0, gap - void, gap, gap + wall])), step)
    foils = [0.015, 0.035, 0.0994, 0.0175, 1.265, 0.0175, 0.0994, 0.035, 0.015]
    # 1.5988 mm physical stack reprojected to 1.60 mm by adjusting FR4 core.
    foils[4] += 1.6 - sum(foils)
    zl = np.r_[0, np.cumsum(foils)]
    zl[-1] = 1.60
    zr = np.r_[
        split(sorted(set([*zl, 0.3, 1.3, 2.4, 3.0])), step), split([3.0, 12.0], 0.1)[1:]
    ]
    x = (xr[:-1] + xr[1:]) * 0.5
    z = (zr[:-1] + zr[1:]) * 0.5
    X, Z = np.meshgrid(x, z)
    dx, dz = np.meshgrid(np.diff(xr) * 0.001, np.diff(zr) * 0.001)
    mat = np.zeros_like(X, dtype=int)
    board = (X < 0) & (Z < 1.6)
    mat[board] = 1
    mat[X >= gap] = 3
    mat[(X >= 0) & (X < gap) & (Z >= 0.3) & (Z < 1.3)] = 2
    if lap:
        mat[(X >= 0) & (X < gap) & (Z >= 1.3) & (Z < 2.40)] = 2
        mat[(X < 0) & (X >= -0.8) & (Z >= 1.6) & (Z < 2.40)] = 2
    if void:
        mat[(mat == 2) & (X >= gap - void)] = 4
    k = np.array([np.nan, 0.25, kfill, kcase, 0.026])[mat]
    prof = np.loadtxt(here / "edge_copper.csv", delimiter=",", skiprows=1)
    for layer in [0, 8]:
        k[board & (Z > zl[layer]) & (Z < zl[layer + 1])] = 0.20
    for j, layer in enumerate([1, 3, 5, 7]):
        s = board & (Z > zl[layer]) & (Z < zl[layer + 1])
        dens = prof[np.clip(np.floor(-X[s] / 0.025).astype(int), 0, 39), j + 1]
        # Average angular copper occupancy at each radius; no claim on DC connectivity.
        k[s] = 0.25 * (1 - dens) + 390.0 * cu * dens
    ids = np.full(mat.shape, -1)
    good = mat > 0
    n = int(good.sum())
    ids[good] = np.arange(n)
    links = []
    for left, r, dist, area in [
        (np.s_[:-1, :], np.s_[1:, :], dz, dx),
        (np.s_[:, :-1], np.s_[:, 1:], dx, dz),
    ]:
        p = (mat[left] > 0) & (mat[r] > 0)
        a, b = mat[left][p], mat[r][p]
        R = 0.5 * dist[left][p] / k[left][p] + 0.5 * dist[r][p] / k[r][p]
        R += ((a == 1) & (b == 2)) * (contact / 2)
        R += ((a == 2) & ((b == 3) | (b == 4))) * (contact / 2)
        links.append((ids[left][p], ids[r][p], area[left][p] / R))
    ii, jj, G = (np.concatenate(v) for v in zip(*links))
    hot = mat[:, 0] == 1
    cold = mat[:, -1] == 3
    F = np.zeros(n)
    sink = np.zeros(n)
    F[ids[:, 0][hot]] = 2 * k[:, 0][hot] * dz[:, 0][hot] / dx[:, 0][hot]
    sink[ids[:, -1][cold]] = 2 * k[:, -1][cold] * dz[:, -1][cold] / dx[:, -1][cold]
    u = np.arange(n)
    M = coo_matrix(
        (
            np.r_[G, G, -G, -G, F + sink],
            (np.r_[ii, jj, ii, jj, u], np.r_[ii, jj, jj, ii, u]),
        ),
        shape=(n, n),
    ).tocsc()
    T = spsolve(M, F)
    capture = F @ (1.0 - T)
    assert (
        abs(capture - sink @ T) < 1e-7 and T.min() > -1.0e-8 and T.max() <= 1.0 + 1.0e-8
    )
    # Conservative loss of the original air/radiative coupling over the contact.
    old = length * 0.001 * (0.026 / (gap * 0.001) + 5.0) * (2.1 if lap else 1.0)
    return dict(
        lap=lap,
        contact_m2K_W=contact,
        void_mm=void,
        kfill=kfill,
        kcase=kcase,
        wall_mm=wall,
        gap_mm=gap,
        step_mm=step,
        cu=cu,
        gross_mW_K=1e3 * length * capture,
        old_mW_K=1e3 * old,
        extra_mW_K=1e3 * (length * capture - old),
    )


def study():
    jobs = [
        ("ref", {}),
        ("fine", dict(step=0.0125)),
        ("coarse", dict(step=0.05)),
        ("favourable", dict(kfill=3, contact=0.0005)),
        ("thin", dict(wall=0.3)),
        ("wider", dict(gap=1.50)),
        ("N", dict(kcase=0.20)),
        ("tall", dict(wall=1.0)),
        ("void", dict(void=0.10)),
        ("pad", dict(contact=0.004)),
        ("low", dict(kfill=1.0, contact=0.004)),
        ("low_void", dict(kfill=1.0, contact=0.004, void=0.1)),
        ("joint", dict(kcase=0.20, void=0.10)),
        ("k3", dict(kfill=3.0)),
        ("cu15", dict(cu=0.15)),
    ]
    data = []
    for lap in [False, True]:
        for k, kw in jobs:
            z = local(lap=lap, **kw)
            print(
                lap, k, round(z["gross_mW_K"], 4), round(z["extra_mW_K"], 4), flush=True
            )
            data.append(dict(id=("L-" if lap else "S-") + k, **z))
    return data


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--check-artwork":
        z = sample(sys.argv[2])
        assert np.allclose(
            z,
            np.loadtxt(here / "edge_copper.csv", delimiter=",", skiprows=1),
            rtol=0,
            atol=1e-10,
        )
        print("Verified copper coverage in 42 degrees of the original PCB.")
        raise SystemExit
    data = study()
    if len(sys.argv) == 2:
        with open(sys.argv[1], "x", newline="") as fp:
            w = csv.DictWriter(fp, data[0].keys())
            w.writeheader()
            w.writerows(data)
