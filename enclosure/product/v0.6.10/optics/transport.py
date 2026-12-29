"""Load the archived CAD scene and LED placements, run the transport engine."""
import csv
import hashlib
import json
import subprocess
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CHECKS = HERE.parent / "output/checks.json"
CPL = ROOT / "hardware/lceda/verification/placements.csv"
CORE = ROOT / "firmware/components/core"
SIDE = 336
SEED = 691227
BLOCK = 3000
RINGS = (slice(0, 36), slice(36, 60), slice(60, 76))
REFS = [f"D{i}" for i in range(101, 177)]
FIELDS = ("outer middle inner centre stray polymer baffle other limit lost "
          "cone reflected contour_outer").split()
# The first two parts are translucent. The next two are the white barriers.
SURFACES = dict(front=0., button=0., baffle=.83, upper=.83, pcb=.18, leds=.65,
                lenses=.20, pads=.45, capacitors=.35, switch=.15, screws=.45,
                tube=.35, spacers=.45, cushions=.15, rear=.15)
OFFSET = dict(button=-.00005, upper=-.00005, baffle=-.00005)
BASE = dict(index=1.55, mus=1.8, mua=.045, g=.58, beam=1., rho=.83,
            sound_bypass_mm=2.35, wall_pass=0., rear=.15)
STL = np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("attr", "<u2")])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def triangles(path):
    raw = path.read_bytes()
    n = int.from_bytes(raw[80:84], "little")
    if n <= 0 or len(raw) != 84 + n * STL.itemsize:
        raise ValueError(f"Expected binary STL {path.name}")
    return raw[:84], np.frombuffer(raw, offset=84, dtype=STL).copy()


def sources(folder):
    info = json.loads(CHECKS.read_text())
    hashes = info["scene_sha256"]
    if len(hashes) != 48 or any(sha(folder / f) != h for f, h in hashes.items()):
        raise ValueError("Expected the 47 assembled STL groups and scene.json in output/checks.json")
    assembly = json.loads((HERE.parent / "assembly-D.json").read_text())
    if sha(CHECKS) != assembly["cad_checks_sha256"]:
        raise ValueError("Assembly geometry changed")
    if sha(CPL) != assembly["locked_sources"][CPL.relative_to(ROOT).as_posix()]:
        raise ValueError("Placements changed")
    with CPL.open(encoding="utf-8-sig") as f:
        rows = {r["Reference"]: r for r in csv.DictReader(f)}
    xy = np.array([(float(rows[d]["X_mm"])-100, float(rows[d]["Y_mm"])+100) for d in REFS])
    scene = json.loads((folder/"scene.json").read_text())
    if (scene["mechanical_version"], scene["pcb_version"], scene["variant"]) != ("0.6.10", "0.6.10", "closed"):
        raise ValueError("Expected v0.6.10 with closed rear and v0.6.10 PCB")
    if not np.allclose(xy, scene["leds"], atol=.0001, rtol=0):
        raise ValueError("CPL and assembled LED locations differ")
    lock = scene["lock"]
    if (lock["nominal_radii_mm"] != [19.5, 28.5] or lock["sound_bypass_mm"] != BASE["sound_bypass_mm"]
            or not np.allclose(scene["mic"], [-9.7476, -26.7812], atol=1e-5, rtol=0)
            or (lock["seat_z_mm"], lock["inner_top_mm"], lock["wall_mm"]) != (6.54, 6.22, 1.00)):
        raise ValueError("Review receiver dimensions")
    for name, radius, z in (("front", 42, 7.34), ("button", 10.5, 8.34), ("lenses", 34.82, .84)):
        xyz = triangles(folder / f"{name}.stl")[1]["p"].reshape(-1, 3)
        if not np.allclose([np.linalg.norm(xyz[:, :2], axis=1).max(), xyz[:, 2].max()],
                           [radius, z], atol=.002, rtol=0):
            raise ValueError(f"Review assembly geometry for {name}")
    return xy, hashes


def surfaces(hashes):
    # Use the full closed assembly, including the bottom side. The unspecified
    # rear components are assigned the same neutral diffuse grey.
    return SURFACES | {Path(k).stem: .2 for k in sorted(hashes)
                       if k.endswith(".stl") and Path(k).stem not in SURFACES}


def trace(exe, folder, xy, materials, samples, jobs, *, seed=SEED, opt=BASE, overrides=None):
    start = time.monotonic()
    blocks, rem = divmod(samples, BLOCK)
    if rem or not 2 <= blocks <= 128 or not 0 <= opt["wall_pass"] <= 1 - opt["rho"]:
        raise ValueError("Check trials and white-wall parameters")
    lines = [f"{jobs} {len(materials)} 7.34 " + " ".join(str(opt[k]) for k in
             ("index", "mus", "mua", "g", "beam", "sound_bypass_mm", "wall_pass"))]
    for name, rho in materials.items():
        path = (overrides or {}).get(name, folder / f"{name}.stl")
        if name in ("baffle", "upper"):
            rho = opt["rho"]
        if name == "rear":
            rho = opt["rear"]
        lines.append(f'{json.dumps(str(path), ensure_ascii=False)} {rho} {OFFSET.get(name, 0.)}')
    lines.extend(f"{x} {y} {samples}" for x, y in xy)
    lines.append(f"{seed} {blocks}")
    raw = subprocess.check_output([exe], input=("\n".join(lines)+"\n").encode())
    head = len(REFS) * blocks * len(FIELDS)
    buf = np.frombuffer(raw, "<u4")
    counts = buf[:head].reshape(76, blocks, len(FIELDS)).copy()
    images = buf[head:].reshape(76, 2, SIDE, SIDE)
    if (not np.all(counts[:, :, :10].sum(2) == BLOCK)
            or not np.array_equal(images[:, 0].sum((1, 2)), counts[:, :, :4].sum((1, 2)))
            or not np.array_equal(images[:, 1].sum((1, 2)), counts[:, :, 10].sum(1))
            or not (images[:, 0] >= images[:, 1]).all()):
        raise ValueError("Image and path ledger disagree")
    unresolved = int(counts[:, :, 8:10].sum())
    if unresolved > samples * 76 * .0001:
        raise ValueError(f"Unresolved paths {unresolved}")
    print(f"{samples*76:,} paths in {time.monotonic()-start:.1f} s, {unresolved} unresolved, "
          f"front {100*images[:, 0].sum()/(samples*76):.4f}%", flush=True)
    return counts, images


def store_map(path, xy, counts, images):
    np.savez_compressed(path, xy_mm=xy, emitted=counts[:, :, :10].sum((1, 2)),
                        face=images[:, 0], cone=images[:, 1], batches=counts)
