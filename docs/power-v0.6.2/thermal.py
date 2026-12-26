"""Thermal screening only. Coarse finite volume model. All temperatures are deltas (K).
No package/junction temperature. Thermal parameters are intentionally scenarios, not measured."""

import numpy as np, json, math
from scipy.sparse import coo_matrix, diags
from pathlib import Path

root = Path(__file__).resolve().parent
spots = json.loads((root / "spots.json").read_text())
frac = np.load(root / "foil.npy")
LEDs = [
    [f"D{i}" for i in r] for r in [range(101, 137), range(137, 161), range(161, 177)]
]
pars = {
    "open": dict(
        hf=14,
        hb=12,
        hs=13,
        foil=0.85,
        f=14,
        b=11,
        c=65,
        mount=0.048,
        cap=1.10,
        light=0.18,
    ),
    "reference": dict(
        hf=11, hb=9, hs=10, foil=0.60, f=11, b=9, c=38, mount=0.023, cap=1.0, light=0.10
    ),
    "blocked": dict(
        hf=8, hb=3, hs=8, foil=0.34, f=8, b=6, c=23, mount=0.009, cap=0.9, light=0.0
    ),
}


def build(label="reference", N=40):
    p = pars[label]
    dx = 0.08 / N
    ax = (np.arange(N) + 0.5 - N / 2) * dx
    X, Y = np.meshgrid(ax, ax)
    R = np.hypot(X, Y)
    shape = R <= 0.04
    board = R <= 0.037
    grids = []
    areas = []
    counts = []
    n = 0
    for use, r in [(board, 0.037), (shape, 0.040), (shape, 0.040)]:
        index = np.full(X.shape, -1, int)
        count = use.sum()
        index[use] = np.arange(n, n + count)
        n += count
        grids.append(index)
        areas.append(math.pi * r * r / count)
        counts.append(count)
    side = n
    cell = n + 1
    n += 2
    C = np.zeros(n)
    Ha = np.zeros(n)
    iso = [16.0, 15.0, 18.0]
    for i, (g, mask) in enumerate(zip(grids, [board, shape, shape])):
        C[g[mask]] = iso[i] / counts[i]
        if i:
            Ha[g[mask]] = areas[i] * p["hf" if i == 1 else "hb"]
    C[cell] = 16.0
    C[side] = 12.0
    C *= p["cap"]
    Ha[side] = 2 * math.pi * 0.04 * 0.01794 * p["hs"]
    # in-plane conductance per square, Cu 390 W/m K patterned by production area fractions, FR-4 0.3
    copper = frac
    if N > 40:
        copper = frac.repeat(N // 40, 1).repeat(N // 40, 2)
    elif N < 40:
        copper = frac.reshape(4, N, 40 // N, N, 40 // N).mean((2, 4))
    K = (
        390
        * 1e-6
        * (35 * (copper[0] + copper[3]) + 17.5 * (copper[1] + copper[2]))
        * p["foil"]
        + 0.30 * 0.0015
    )
    kp = 0.20
    edges = []

    def join(a, b, w):
        ai, bi, wi = np.broadcast_arrays(a, b, w)
        assert (ai >= 0).all() and (bi >= 0).all() and (wi > 0).all()
        edges.append((ai.ravel(), bi.ravel(), wi.ravel()))

    for i, g in enumerate(grids):
        k = [K, np.full_like(K, kp * 0.0015), np.full_like(K, kp * 0.0020)][i]
        for span in (0, 1):
            sl = [slice(None)] * 2
            sl[span] = slice(0, -1)
            s = tuple(sl)
            sl[span] = slice(1, None)
            t = tuple(sl)
            use = (g[s] >= 0) & (g[t] >= 0)
            join(g[s][use], g[t][use], (2 * k[s] * k[t] / (k[s] + k[t]))[use])
        edge = (g >= 0) & (R >= [0.037, 0.04, 0.04][i] - dx)
        # exchange with isothermal side wall through air or printed shell.
        kside = [0.012, 0.052, 0.070][i]
        join(g[edge], side, kside / edge.sum())
    pcb, front, back = grids
    # inner convection/radiation incl polymer thickness. Effective coefficient scenarios.
    join(pcb[board], front[board], p["f"] * areas[0])
    m = (np.abs(X + 0.00125) <= 0.0265) & (np.abs(Y - 0.0004) <= 0.017) & board
    ac = 0.053 * 0.034
    join(pcb[m], cell, p["c"] * ac / m.sum())
    join(back[m], cell, p["c"] * ac / m.sum())
    join(
        pcb[board & ~m],
        back[board & ~m],
        p["b"] * (np.pi * 0.037**2 - ac) / (board & ~m).sum(),
    )

    def loc(key):
        x, y = spots[key]
        d = (X * 1000 - x) ** 2 + (Y * 1000 - y) ** 2
        return np.where(board, d, 1e4)

    for z in ("H1", "H2", "H3", "H4"):
        close = loc(z) < 8.0
        join(pcb[close], front[close], 0.5 * p["mount"] / 4 / close.sum())
        join(pcb[close], back[close], 0.5 * p["mount"] / 4 / close.sum())
    i, j, w = [np.concatenate(t) for t in zip(*edges)]
    A = coo_matrix(
        (np.r_[w, w, -w, -w], (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=(n, n)
    ).tocsc() + diags(Ha)
    assert np.max(np.abs(A @ np.ones(n) - Ha)) < 1e-10 and (C > 0).all()
    # Columns are unit-power sources. Source radii approximate footprint spreading.
    src = ["outer", "mid", "inner", "U2", "U4", "U6", "U15", "Q1", "Q2", "cell"]
    S = np.zeros((n, len(src)))
    for j, key in enumerate(src):
        if key == "cell":
            S[cell, j] = 1
            continue
        for k in LEDs[j] if j < 3 else [key]:
            use = loc(k)
            sig = {"U6": 4.8, "U2": 1.45, "U4": 1.3, "U15": 1.1}.get(k, 1.05)
            weights = np.exp(-use / 2 / sig**2)
            S[pcb[board], j] += weights[board] / weights.sum()
    S /= S.sum(0)
    assert np.max(np.abs(S.sum(0) - 1)) < 1e-9

    def sample_weights(k):
        w = np.exp(-loc(k)[board] / 2)
        return w / w.sum()

    probes = np.stack([sample_weights(k) for k in ["RT1", "U2"]])

    def measure(T):
        f, b = T[front[shape]], T[back[shape]]
        rt, u2 = probes @ T[pcb[board]]
        return dict(
            pcb_peak=T[pcb[board]].max(),
            pcb_avg=T[pcb[board]].mean(),
            front=f.max(),
            back=b.max(),
            skinavg=(
                f.mean() * np.pi * 0.04**2
                + b.mean() * np.pi * 0.04**2
                + T[side] * 2 * np.pi * 0.04 * 0.01794
            )
            / (2 * np.pi * 0.04 * (0.04 + 0.01794)),
            rt=rt,
            u2=u2,
            cell=T[cell],
        )

    return A, C, Ha, S, src, measure
