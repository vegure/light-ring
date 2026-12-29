# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "Pillow>=10", "shapely>=2.0,<3"]
# ///
"""Bake the released v0.6.10 board into two linear RGBA8 textures.

    python board_maps.py --out maps --scene /path/to/scene.json

Both faces use u=(x+37)/74, v=(37-y)/74 in the same PCB coordinates.
R = outer copper artwork (including pours), G = silkscreen, B = solder
mask openings, A = drilled holes and slots. Use R*B for exposed metal.
Do not premultiply, mirror the bottom, or interpret these data as sRGB.
This records artwork, not as-built via fill, ink clipping or finish.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import Path as ZipPath, ZipFile

import numpy as np
from PIL import Image
import shapely as sh

ROOT = Path(__file__).resolve().parents[2]
FAB = ROOT / "hardware/lceda"
POWER = ROOT / "docs/power-v0.6.10"
sys.path.insert(0, str(POWER))
from copper import holes, read_layer, require  # noqa: E402  (project-local Gerber reader)

SIZE = 3072
PPMM = SIZE / 74.0
ORIGIN = np.array([100.0, -100.0])  # EasyEDA absolute Gerber coordinates


class Silk(io.StringIO):
    def read_text(self):
        # copper.py accepts round strokes grouped as Track. Rename only
        # grouping comments, keeping every aperture, arc and region intact.
        return (
            self.getvalue()
            .replace("G04 Text Start*", "G04 Track Start*")
            .replace("G04 PolygonModel Start*", "G04 Track Start*")
        )


def image_xy(xy):
    return ((xy - ORIGIN) * [1, -1] + 37.0) * PPMM


def raster(shape, samples=16):
    """Integrate horizontal spans exactly on subrows. Union before sampling
    so retraced contours, islands and overlapping flashes stay correct.
    """
    rings = sh.get_rings(sh.get_parts(shape))
    xy, ring = sh.get_coordinates(rings, return_index=True)
    x, y = image_xy(xy).T
    require(min(x.min(), y.min()) >= 0 and max(x.max(), y.max()) < SIZE, "outside map")
    # Intersect closed contours with y=(j+0.5)/samples. Half-open intervals
    # count vertices once and exclude horizontal and between-ring edges.
    first = np.ceil(y * samples - 0.5).astype(np.int64)
    segments = np.flatnonzero((ring[:-1] == ring[1:]) & (first[:-1] != first[1:]))
    lengths = np.abs(first[segments + 1] - first[segments])
    starts = np.minimum(first[segments], first[segments + 1])
    j = np.arange(lengths.sum()) + np.repeat(starts + lengths - lengths.cumsum(), lengths)
    i = np.repeat(segments, lengths)
    cross = x[i] + (x[i + 1] - x[i]) * (((j + 0.5) / samples - y[i]) / (y[i + 1] - y[i]))
    order = np.lexsort((cross, j))
    rows, edges = j[order], cross[order]
    require(np.array_equal(rows[::2], rows[1::2]), "unpaired boundary crossing")
    # Even-odd fill. Split each signed step across the two nearest pixel
    # boundaries to integrate fractional coverage without an upscaled bitmap.
    col = np.floor(edges).astype(np.int64)
    frac = edges - col
    sign = np.ones_like(edges)
    sign[1::2] = -1
    delta = np.zeros((SIZE, SIZE + 1))
    np.add.at(delta, (rows // samples, col), sign * (1 - frac))
    np.add.at(delta, (rows // samples, col + 1), sign * frac)
    np.cumsum(delta, axis=1, out=delta)
    require(delta.min() > -1e-7 and delta.max() < samples + 1e-7, "invalid coverage")
    return np.rint(delta[:, :SIZE] * (255 / samples)).astype(np.uint8)


def ink(pixels, points):
    col, row = np.floor(image_xy(points)).astype(int).T
    return pixels[row, col]


def check_alignment(scene_file, bores, pads, rgba):
    with (FAB / "verification/placements.csv").open(encoding="utf-8-sig") as f:
        xy = {r["Reference"]: [float(r["X_mm"]), float(r["Y_mm"])] for r in csv.DictReader(f)}
    leds = np.array([xy[f"D{i}"] for i in range(101, 177)])
    mounts = np.array([p.coords[0] for p, d in bores if d == 2.2])
    (mic,) = [np.array(p.coords[0]) for p, d in bores if d == 0.5]
    require(len(mounts) == 4 and len(pads) == 479, "registration count changed")
    centres = sh.get_coordinates(sh.centroid(pads))
    distances = np.linalg.norm(centres[None, :, :] - leds[:, None, :], axis=2)
    near = distances < 1.25
    require(np.all(near.sum(1) == 4) and near.sum(0).max() == 1, "LED land count")
    lands = centres[np.nonzero(near)[1]].reshape(76, 4, 2)
    require(np.max(np.abs(lands.mean(1) - leds)) < 0.0001, "LED registration")
    require(np.all(ink(rgba, lands.reshape(-1, 2))[:, [0, 2]] == 255), "LED artwork")
    if scene_file:
        scene = json.loads(scene_file.read_text())
        require(scene["pcb_version"] == "0.6.10", "scene PCB mismatch")
        for key, coords in (("leds", leds), ("holes", mounts), ("mic", mic[None, :])):
            model = np.reshape(scene[key], (-1, 2))
            dist = np.linalg.norm(model[:, None, :] - (coords - ORIGIN), axis=2)
            require(model.shape == coords.shape and np.all((dist < 1e-4).sum(0) == 1), key)
            print(key, len(coords), "scene maximum offset (mm)", round(dist.min(1).max(), 7))


def bake(out, scene):
    out.mkdir(parents=True, exist_ok=True)
    for file, digest in json.loads((POWER / "hardware.json").read_text()).items():
        require(hashlib.sha256((FAB / file).read_bytes()).hexdigest() == digest, file)
    with ZipFile(FAB / "release/LightRing-v0.6.10-Gerber.zip") as z:
        outline = ZipPath(z, "Gerber_BoardOutlineLayer.GKO").read_text()
        require(
            "G03X13700000Y-10000000I3700000J0D01*" in outline
            and "G03X6300000Y-10000000I-3700000J0D01*" in outline,
            "expected Ø74 outline",
        )
        plated, bores = [holes(ZipPath(z, f"Drill_{t}_Through.DRL")) for t in ("PTH", "NPTH")]
        require((len(plated), len(bores)) == (647, 7), "drill count")
        drills = plated + bores
        hole = sh.union_all([p.buffer(d / 2, quad_segs=48) for p, d in drills])
        alpha = raster(hole)
        require(
            np.all(ink(alpha, sh.get_coordinates(sh.centroid([p for p, _ in drills]))) == 255),
            "drill centring",
        )
        print("Drills", len(drills), "including", sum(p.length > 0 for p, _ in drills), "slots")
        for name in ("Top", "Bottom"):
            channels = []
            for layer, suffix in (("", "L"), ("Silkscreen", "O"), ("SolderMask", "S")):
                file = f"Gerber_{name}{layer}Layer.G{name[0]}{suffix}"
                source = ZipPath(z, file)
                art = read_layer(Silk(source.read_text()) if suffix == "O" else source)
                area = sh.union_all([p for group in art.values() for p in group])
                channel = raster(area)
                mm2 = channel.sum() / (255 * PPMM**2)
                require(abs(mm2 / area.area - 1) < 0.001, file)
                print(file, f"{area.area:.4f} mm² → {mm2:.4f} mm²")
                channels.append(channel)
            rgba = np.stack([*channels, alpha], axis=2)
            if name == "Top":
                check_alignment(scene, bores, art["Pad"], rgba)
            path = out / f"board_{name.lower()}.png"
            Image.fromarray(rgba).save(path)
            with Image.open(path) as png:
                require(
                    png.mode == "RGBA" and not png.info and np.array_equal(rgba, np.asarray(png)),
                    "expected unassociated linear RGBA8",
                )
            print(path, hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scene", type=Path, help="cross-check CAD LED, mounting and sound holes")
    args = parser.parse_args()
    bake(args.out, args.scene)
