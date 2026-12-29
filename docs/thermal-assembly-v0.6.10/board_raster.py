"""Light Ring v0.6.10 | regenerate the thermal mesh input from released artwork.
The raster is an integration aid, not a manufacturing file. No downloads.
"""

from pathlib import Path
import csv
import hashlib
import json
import math
import sys
import tempfile
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PWR = HERE.parent / "power-v0.6.10"
FAB = ROOT / "hardware/lceda"
OUT = HERE / "artwork"
LED = [f"D{i}" for i in range(101, 177)]


def sha(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def source_files():
    src = json.loads((PWR / "hardware.json").read_text())
    assert all(sha(FAB / f) == h for f, h in src.items()), (
        "Release changed. Audit before rebuilding."
    )
    return {str((FAB / f).relative_to(ROOT)): h for f, h in src.items()}


def derive():
    import shapely as sh

    sys.path.insert(0, str(PWR))
    from copper import read_layer, holes

    hashes = source_files()
    with (FAB / "verification/placements.csv").open(encoding="utf-8-sig") as f:
        parts = {
            p["Reference"]: [
                round(float(p["X_mm"]) - 100, 5),
                round(float(p["Y_mm"]) + 100, 5),
                p["Side"],
                float(p["Rotation_deg"]),
            ]
            for p in csv.DictReader(f)
        }
    sp = json.loads((PWR / "spots.json").read_text())
    for k in sp:
        if k in parts:
            assert math.dist(sp[k], parts[k][:2]) < 0.001, k
        else:
            parts[k] = sp[k] + ["Manual", 0]
    assert all(p in parts and parts[p][2] == "Top" for p in LED)
    assert np.allclose(
        [math.hypot(*parts[p][:2]) for p in LED],
        np.repeat([34, 24, 15], [36, 24, 16]),
        atol=0.01,
    )
    assert parts["U2"][:3] == [10.0, -23.8, "Bottom"]
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp)
        with zipfile.ZipFile(FAB / "release/LightRing-v0.6.10-Gerber.zip") as z:
            for f in z.namelist():
                if Path(f).suffix in {".GTL", ".G1", ".G2", ".GBL", ".DRL"}:
                    (src / Path(f).name).write_bytes(z.read(f))
        drills = [holes(src / f"Drill_{t}_Through.DRL") for t in ("PTH", "NPTH")]
        assert [len(d) for d in drills] == [647, 7]
        centers = []
        for g, d in drills[0]:
            c = g.centroid
            centers.append(
                [round(c.x - 100, 6), round(c.y + 100, 6), d, round(g.length, 6)]
            )
        assert sum(not v[-1] for v in centers) == 643
        hole = sh.union_all(
            [g.buffer(d / 2, quad_segs=32) for h in drills for g, d in h]
        )
        substrate = sh.Point(100, -100).buffer(37, quad_segs=1024).difference(hole)
        # 25 micrometre quadrature. Row 0 is toward USB (-Y).
        n = 3200
        ax = (np.arange(n) + 0.5) * (80 / n) - 40

        def raster(region):
            sh.prepare(region)
            return sh.contains_xy(region, 100 + ax[None, :], -100 + ax[:, None])

        mask = [raster(substrate)]
        areas = {}
        via_bounds = []
        old = np.load(PWR / "foil.npy")
        for i, layer in enumerate(("GTL", "G1", "G2", "GBL")):
            art = read_layer(next(src.glob("*." + layer)))
            region = sh.union_all(
                [p for block in art.values() for p in block], grid_size=1e-6
            ).difference(hole)
            pixels = raster(region)
            area = pixels.sum() * (80 / n) ** 2
            diff = pixels.reshape(40, 80, 40, 80).mean((1, 3)) - old[i]
            print(layer, area, region.area, np.abs(diff).mean(), flush=True)
            assert abs(area / region.area - 1) < 0.003 and np.abs(diff).mean() < 0.02
            # Do not short antipads to the barrel. Use a ring of points 40 um
            # beyond the hole (for slots sample at the two rounded ends).
            angle = (np.arange(32) + 0.5) * np.pi / 16
            ring = np.array(
                [
                    g.boundary.geoms[0].coords[0] if g.length else g.coords[0]
                    for g, _ in drills[0]
                ]
            )
            r = np.array([d / 2 + 0.04 for g, d in drills[0]])[:, None]
            w = sh.contains_xy(
                region,
                ring[:, 0, None] + r * np.cos(angle),
                ring[:, 1, None] + r * np.sin(angle),
            ).mean(axis=1)
            via_bounds.append(w > 0.30)
            areas[layer] = [
                round(region.area, 3),
                round(float(area), 3),
                round(float(np.abs(diff).mean()), 5),
            ]
            mask.append(pixels)
        via_bounds = np.stack(via_bounds, axis=1)
        assert via_bounds[:, [0, 3]].all()
        print("Exact / raster areas [mm²], mean absolute 2 mm coverage delta", areas)
        print("Barrels with annuli by layer", via_bounds.sum(0))
    np.savez_compressed(
        OUT / "artwork.npz",
        data=np.packbits(np.stack(mask), axis=2),
        plated=np.asarray(centers),
        lands=via_bounds,
    )
    meta = dict(
        sources=hashes,
        grid_mm=0.025,
        area=areas,
        board_mm2=round(substrate.area, 4),
        counts=via_bounds.sum(0).tolist(),
        parts=parts,
    )
    (OUT / "board.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1) + "\n"
    )


def read():
    meta = json.loads((OUT / "board.json").read_text())
    with np.load(OUT / "artwork.npz", allow_pickle=False) as a:
        return meta, np.unpackbits(a["data"], axis=2), a["plated"], a["lands"]


def foils():
    from scipy.ndimage import label

    meta, pix, plated, lands = read()
    pitch = meta["grid_mm"]
    # Detect isolated annuli, including the four Y-axis plated slots. Use
    # actual raster component areas, not the assumption that every barrel
    # touches every plane. The barrel bypasses non-contacting PCB layers.
    x, y, d, slot = plated.T
    width = np.where(slot > 0, 0.20, 0.10)
    isolated = np.pi * (width**2 + d * width) + 2 * slot * width
    ix = ((x + 40 + d / 2 + 0.06) / pitch).astype(int)
    iy = ((y + 40) / pitch).astype(int)
    for layer in range(4):
        ids, _ = label(pix[layer + 1])
        taps = ids[iy, ix]
        assert np.all(taps > 0)
        area = np.bincount(ids.ravel())[taps] * pitch**2
        lands[:, layer] = area > 1.15 * isolated
    assert lands.all(1).sum() > 0 and lands.sum(1).min() >= 2
    assert lands.sum(0).tolist() == [398, 291, 320, 480]
    return meta, pix, plated, lands


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new folder")
    OUT = parser.parse_args().output
    OUT.mkdir(parents=True, exist_ok=False)
    derive()
