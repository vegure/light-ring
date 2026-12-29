"""Freeze assembled ray quadrature, without embedding the CAD or production files."""

import hashlib
import argparse
import json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

PARTS = (
    "front",
    "button",
    "baffle",
    "upper",
    "spacers",
    "cushions",
    "retainers",
    "screws",
    "nuts",
    "tube",
    "foot_1",
    "foot_2",
    "foot_3",
    "foot_4",
)
FACET = np.dtype([("normal", "<f4", (3,)), ("xyz", "<f4", (3, 3)), ("attr", "<u2")])


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def triangles(part):
    raw = files[part].read_bytes()
    count = int.from_bytes(raw[80:84], "little")
    assert len(raw) == 84 + 50 * count
    return np.frombuffer(raw, dtype=FACET, offset=84)["xyz"].astype(float)


def volume(part):
    a, b, c = triangles(part).transpose(1, 0, 2)
    return float(np.einsum("ij,ij", a, np.cross(b, c)).sum() / 6)


def _cut(a, b, y):
    """Interpolate X,Z along edges consistently ordered from low to high Y."""
    t = (y - a[:, 1]) / (b[:, 1] - a[:, 1])
    return a[:, 0] + t * (b[:, 0] - a[:, 0]), a[:, 2] + t * (b[:, 2] - a[:, 2])


def _project(part, x, rows):
    """Intersect each row with the mesh, then pair column hits by elevation."""
    tri = triangles(part)
    order = np.argsort(tri[:, :, 1], axis=1)
    a, b, c = tri[np.arange(len(tri))[:, None], order].transpose(1, 0, 2)
    mm = np.zeros(x.size)
    low, high = np.full(x.size, np.inf), np.full(x.size, -np.inf)
    for y, ids in rows:
        # Half-open scan lines count each shared edge only once. Every
        # triangle crosses the row on AC and on either AB or BC.
        keep = (a[:, 1] <= y) & (y < c[:, 1])
        if not keep.any():
            continue
        u, v, w = a[keep], b[keep], c[keep]
        first = y < v[:, 1:2]
        x0, z0 = _cut(u, w, y)
        x1, z1 = _cut(np.where(first, u, v), np.where(first, v, w), y)
        left, right = np.minimum(x0, x1), np.maximum(x0, x1)
        xx = x[ids]
        i, j = np.nonzero((xx >= left[:, None]) & (xx < right[:, None]))
        z = z0[i] + (xx[j] - x0[i]) / (x1[i] - x0[i]) * (z1[i] - z0[i])
        order = np.lexsort((z, j))
        start, end = order[::2], order[1::2]
        if not np.array_equal(j[start], j[end]):
            raise ValueError(f"Unpaired STL intersections in {part}, y={y}")
        # A nut pocket or a hollow section contributes no material.
        valid = z[end] > z[start]
        cols = ids[j[start[valid]]]
        bottom, top = z[start[valid]], z[end[valid]]
        np.add.at(mm, cols, top - bottom)
        np.minimum.at(low, cols, bottom)
        np.maximum.at(high, cols, top)
    low[mm == 0] = high[mm == 0] = np.nan
    return mm, low, high


def board(n):
    # The integration raster covers 80 mm. Symmetric zero padding extends
    # this to 84 mm without moving a single copper/board pixel.
    import board_raster

    meta, pix, holes, lands = board_raster.foils()
    for source, expected in meta["sources"].items():
        assert expected == sha(ROOT / source)
    assert meta["grid_mm"] == 0.025
    m = 3360 // n
    assert m * n == 3360
    fine = np.pad(pix, ((0, 0), (80, 80), (80, 80))).reshape(5, n, m, n, m)
    frac = fine.mean((2, 4))
    return dict(
        frac=frac,
        cross_y=np.minimum(fine[:, :-1, -1, :, :], fine[:, 1:, 0, :, :]).mean(-1),
        cross_x=np.minimum(fine[:, :, :, :-1, -1], fine[:, :, :, 1:, 0]).mean(2),
        via_cells=np.floor((holes[:, :2] + 42) * n / 84).astype(np.uint8),
        perimeter_mm=np.pi * holes[:, 2] + 2 * holes[:, 3],
        lands=lands,
    )


def integrate(n, vol, sub, out):
    dx = 84 / n
    # Even quadrature with no centreline degeneracy and a common lattice.
    axis = (np.arange(n * sub) + 0.5) * dx / sub - 42
    x = np.tile(axis, len(axis))
    rows = list(zip(axis, np.arange(len(x)).reshape(len(axis), -1)))

    def avg(k):
        return k.reshape(n, sub, n, sub).mean((1, 3))

    s = {}
    for k in PARTS + (
        "rear-closed",
        "insulator",
        "cell_bond",
    ):
        t, lo, hi = _project(k, x, rows)
        v = t.sum() * (dx / sub) ** 2
        print(
            k,
            round(v, 4),
            round(vol[k], 4),
            round(100 * (v / vol[k] - 1), 3),
            flush=True,
        )
        if k in ("front", "button", "rear-closed", "baffle", "upper"):
            assert abs(v / vol[k] - 1) < 0.035
        s[k] = (t, lo, hi)
    result = {}
    coarse = {}
    for name, (t, lo, hi) in s.items():
        # Normalize mass to the assembled volume, preserving local allocation.
        coarse[name + "_mm"] = avg(t) * vol[name] / (t.sum() * (dx / sub) ** 2)
    c, b, lower, u = s["front"], s["button"], s["baffle"], s["upper"]
    a = np.fmin(c[1], b[1])
    present = np.isfinite(a)
    low = lower[0] > 0
    high = u[0] > 0
    washer = s["spacers"][0] > 0
    foam = s["cushions"][0] > 0
    # Series conduction through the actual stack. The lower and upper
    # barriers only touch through the compliant pads. Other gaps contain air.
    coarse.update(insulator=avg(s["insulator"][0] > 0), bond=avg(s["cell_bond"][0] > 0))
    coarse.update(
        face=avg(present), button=avg(b[0] > 0), baffle=avg(low), upper=avg(high)
    )
    for p in ("upper", "baffle"):
        t, lo, hi = s[p]
        coarse[p + "_z"] = avg(np.where(t > 0, (lo + hi) * 0.5, 0))

    def edge(x, y, active, gap, solid):
        # Record sub-column statistics for air gap, contact and equivalent
        # solid thickness. Preserve the sub-column arrays for quadrature.
        m = active & np.isfinite(gap)
        assert not (m & (gap < -0.0001)).any(), (x, y, np.nanmin(gap[m]))
        key = x + "_" + y
        valid = np.flatnonzero(m)
        ij = valid // (n * sub) // sub * n + (valid % (n * sub)) // sub
        result[key + "_index"] = ij.astype(np.uint16)
        result[key + "_gap"] = gap[valid].astype(np.float32)
        result[key + "_skin"] = np.broadcast_to(solid, m.shape)[valid].astype(
            np.float32
        )

    # Thermal nodes are midplanes of the baffles and inner face of the lid.
    # Solids crossed from each midplane add to the corresponding resistance.
    edge("pcb", "lower", low & ~washer, lower[1], lower[0] / 2)
    edge("pcb", "washer", low & washer, lower[1], lower[0] / 2)
    edge("pcb", "upper", high & ~low, u[1], u[0] / 2)
    edge("pcb", "front", present & ~low & ~high & (a >= 0), a, 0)
    edge("lower", "upper", low & high & ~foam, u[1] - lower[2], (u[0] + lower[0]) / 2)
    edge("lower", "foam", low & high & foam, u[1] - lower[2], (u[0] + lower[0]) / 2)
    edge("lower", "front", low & ~high & present, a - lower[2], lower[0] / 2)
    edge("upper", "front", high & present, a - u[2], u[0] / 2)
    for variant in ("closed",):
        t, lo, hi = s["rear-" + variant]
        m = t > 0
        delta = -1.6 - hi
        free = m & (delta >= -1e-5)
        seam = present & m & (np.abs(a - hi) < 1e-5)
        # Clips may interlock in projection; only direct landings are joined.
        coarse[variant + "_seam"] = avg(seam)
        coarse[variant + "_face"] = avg(m)
        coarse[variant + "_gapinv"] = avg(
            np.where(free, 1 / np.maximum(0.15, delta), 0)
        )
        coarse[variant + "_free"] = avg(free)
        coarse[variant + "_tall"] = avg(m & (hi > -3))
    # Continuous floor at every adhesive quadrature point. Verify top and bottom.
    tape = s["cell_bond"][0] > 0
    assert np.allclose(s["rear-closed"][1][tape], -12.0, atol=1e-4)
    assert np.allclose(s["rear-closed"][2][tape], -8.60, atol=1e-4)
    assert np.allclose(s["rear-closed"][0][tape], 3.40, atol=1e-4)
    np.savez_compressed(
        out / f"thermal-{n}.npz",
        sub=np.array(sub),
        **coarse,
        **result,
        **board(n),
    )


def main():
    global files
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("closed", type=Path)
    cli.add_argument("--artwork", type=Path, help="Optional board_raster.py output")
    cli.add_argument("--grid", nargs="+", type=int, default=[84, 70, 112])
    cli.add_argument("--sub", type=int, default=6)
    cli.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory for generated grid inputs",
    )
    args = cli.parse_args()
    if args.artwork:
        import board_raster
        board_raster.OUT = args.artwork
    assert all(n in (70, 84, 112) for n in args.grid)
    assert args.sub > 0
    args.output.mkdir(parents=True, exist_ok=False)
    scene = json.loads((args.closed / "scene.json").read_text())
    assert scene["mechanical_version"] == "0.6.10" and scene["pcb_version"] == "0.6.10"
    assert (
        scene["variant"] == "closed"
        and scene["vents"] == []
        and len(scene["leds"]) == 76
    )
    assert (
        scene["cell_center_xyz_mm"] == [-1.25, 0.40, -5.35]
        and abs(scene["table_z_mm"] + 12.50) < 1.0e-5
    )
    assert scene["edge_angles_deg"] == [[22, 28], [50, 71], [200, 207], [328, 336]]
    assert np.isclose(
        [scene[k] for k in ("radius", "thickness", "front_h", "rear_h")],
        [42, 1.6, 7.34, 12],
    ).all()
    extras = (
        "cell_bond",
        "battery",
        "insulator",
        "ntc_10k",
        "ntc_100k",
        "edge_1",
        "edge_2",
        "edge_3",
        "edge_4",
    )
    files = {k: args.closed / (k + ".stl") for k in PARTS + extras}
    assert not any(
        (args.closed / (k + ".stl")).exists()
        for k in ("copper", "rim_seat", "cu_barrier", "rim_bond", "cu_finish")
    )
    files["rear-closed"] = args.closed / "rear.stl"
    vol = {k: volume(k) for k in files}
    bounds = {}
    for key in files:
        t = triangles(key)
        bounds[key] = np.round(np.array([t.min((0, 1)), t.max((0, 1))]), 5).tolist()
        assert vol[key] > 0
    # Inspect assembled positions. The PSA now seats on resin.
    expected = {
        "cell_bond": [[-17, -13, -8.6], [17, 13, -8.35]],
        "battery": [[-27.75, -16.6, -8.35], [25.25, 17.4, -2.35]],
        "insulator": [[-27.55, -16.4, -2.35], [25.05, 17.2, -2.25]],
    }
    for k, b in expected.items():
        assert np.max(np.abs(np.array(bounds[k]) - b)) < 0.01, (k, bounds[k])
    assert abs(vol["cell_bond"] / ((34 * 26 - (4 - np.pi) * 4**2) * 0.25) - 1) < 0.001
    for key in ("ntc_10k", "ntc_100k"):
        center = np.mean(bounds[key], axis=0)
        assert np.allclose(
            center,
            [-13.10, -17.9, -5.75] if key == "ntc_10k" else [1.10, -17.55, -5.75],
            atol=0.01,
        )
    j = dict(
        version="0.6.10",
        floor_mm=3.4,
        vents=scene["vents"],
        assembly_sha256={k: sha(v) for k, v in files.items()},
        volume_mm3=vol,
        bounds_mm=bounds,
        geometry={
            k: scene[k]
            for k in (
                "cell_center_xyz_mm",
                "edge_angles_deg",
                "table_z_mm",
                "feet",
                "holes",
            )
        },
    )
    (args.output / "geometry.json").write_text(json.dumps(j, indent=2) + "\n")
    for n in args.grid:
        integrate(n, vol, args.sub, args.output)


if __name__ == "__main__":
    main()
