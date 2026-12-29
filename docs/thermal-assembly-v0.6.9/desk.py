"""Finite-capacity wooden desk with separate conduction and radiation links."""

import numpy as np


def rings(rad, dr):
    # Avoid small artificial slivers at a noninteger outer radius.
    return np.linspace(0, rad * 0.001, round(rad / dr) + 1)


def build(m):
    p = m.p["desk"]
    m.desk_links = {}
    m.desk_h = {}
    m.desk_area = {}
    m.desk_grid = {}
    if not p["enabled"]:
        return
    for key in (
        "gap",
        "wood_k",
        "wood_J_m3K",
        "radius",
        "thickness",
        "dr",
        "z_sub",
        "top_h",
        "bottom_h",
        "air",
        "feet_R",
    ):
        if p[key] <= 0:
            raise ValueError(key)
    assert p["rad"] >= 0 and p["radius"] > 42
    q = m.grids["rear"]
    rc = m.r * 0.001
    z0 = np.array([0, 0.5, 1.5, 3, 5, 8, 11, 14, 17, 20.0]) * p["thickness"] / 20000.0
    z = np.unique(
        np.stack([np.linspace(a, b, p["z_sub"] + 1) for a, b in zip(z0, z0[1:])])
    )
    r = rings(p["radius"], p["dr"])
    r2 = r**2
    dz = np.diff(z)
    A = np.pi * np.diff(r2)
    desk = m.add("desk", (p["wood_J_m3K"] * dz[:, None] * A).ravel()).reshape(
        len(dz), len(A)
    )
    m.desk_grid.update(desk=desk, z=z, r=r)
    k = p["wood_k"]
    m.join(
        desk[:, 1:],
        desk[:, :-1],
        k * 2 * np.pi * r[None, 1:-1] * dz[:, None] / np.diff(r)[0],
    )
    m.join(desk[1:], desk[:-1], k * A[None, :] / ((dz[1:] + dz[:-1])[:, None] * 0.5))
    H = np.zeros_like(desk, dtype=float)
    H[0] = np.pi * np.diff(np.maximum(r2, 0.042**2)) * p["top_h"]
    H[-1] = A * p["bottom_h"]
    m.desk_h["desk"] = H.ravel()
    node = desk[0, np.minimum(len(A) - 1, (rc / np.diff(r)[0]).astype(int))]
    Rtop = dz[0] * 0.5 / k
    # Four 8 mm feet. The installed air gap excludes the 0.50 mm foot pockets.
    sub = (np.arange(8) + 0.5) / 8 - 0.5
    feet = np.zeros_like(m.x)
    for i in sub:
        for j in sub:
            x = m.x + i * m.dx
            y = m.y + j * m.dx
            feet += (np.hypot(abs(x) - 28, abs(y) - 16) < 4) / 64
    area = m.plastic["closed_face"]
    assert np.max(feet - area) < 1e-6
    free = np.maximum(0.0, area - feet)
    ids = q >= 0

    def add(name, patch, resistance, fraction=1.0):
        G = patch * m.area * fraction / (resistance + Rtop)
        assert not (G[~ids] > 0).any()
        m.join(q, node, G)
        m.desk_links[name] = (q[ids], node[ids], G[ids])
        m.desk_area[name] = float(patch.sum() * m.area * 1e6)

    h = p["air"] / (p["gap"] * 0.001)
    rad = p["rad"]
    add("gas", free, 1 / (h + rad), h / (h + rad))
    add("rad", free, 1 / (h + rad), rad / (h + rad))
    add("foot", feet, p["feet_R"])
    m.audit["bottom_areas_mm2"] = m.desk_area
