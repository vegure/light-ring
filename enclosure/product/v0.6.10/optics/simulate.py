# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25"]
# ///
"""Trace the v0.6.10 closed assembly, its dimensional deviations and material assumptions."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from transport import (BASE, BLOCK, CHECKS, CORE, CPL, FIELDS, HERE, OFFSET, REFS,
                       RINGS, ROOT, SEED, SIDE, sha, sources, store_map, surfaces, trace, triangles)

FULL = {"nominal": (SEED, 192000), "repeat": (SEED + 1, 96000)}
N_SCAN = 48000
# Signed deviations from the released meshes in mm. One local dimension at a time.
DIMENSIONS = {
    "cover_thin": ("cover", -.20), "cover_thick": ("cover", .20),
    "groove_shallow": ("groove", -.20), "groove_deep": ("groove", .20),
    "wall_low": ("height", -.20), "wall_high": ("height", .20),
    "wall_thin": ("width", -.20), "wall_thick": ("width", .20),
}
# Optical constants are test inputs. The vendor does not specify these values.
OPTICAL = {
    "scatter_low": {"mus": .9}, "scatter_high": {"mus": 3.6},
    "forward": {"g": .85}, "absorb_low": {"mua": .015}, "absorb_high": {"mua": .09},
    "white_dim": {"rho": .55}, "wall_pass": {"wall_pass": .05},
    "black_dim": {"rear": .03}, "index_low": {"index": 1.45}, "beam_narrow": {"beam": 2.},
    "near_clear": {"mus": .02},
}
# Two illustrative high-throughput media and a second tolerance sweep using B.
# The vendor's article gives an unspecified-thickness threshold, not a fit.
HIGH = {"pass_a": {"mus": .10, "mua": .008}, "pass_b": {"mus": .85, "mua": .008, "g": .95}}
TEST_B = {"pass_b_"+k: k for k in (*DIMENSIONS, "wall_pass")}
SCANS = (*DIMENSIONS, *OPTICAL, *HIGH, *TEST_B)
CODE = ("simulate.py", "transport.py", "trace.cpp", "frames.c", "slab.py")


def parameters(name):
    if name in TEST_B:
        return BASE | HIGH["pass_b"] | OPTICAL.get(TEST_B[name], {})
    return BASE | OPTICAL.get(name, {}) | HIGH.get(name, {})


def perturb(scene, work, name):
    if name not in DIMENSIONS:
        return {}
    feature, delta = DIMENSIONS[name]
    part = "front" if feature in ("cover", "groove") else "baffle"
    header, tri = triangles(scene / f"{part}.stl")
    v = tri["p"]
    z = v[..., 2]
    r = np.linalg.norm(v[..., :2].astype(float), axis=-1)
    # Check against the original vertex planes to catch a geometry revision.
    if feature == "cover":
        # Fixed cavity, grooves and button. Extend only the skin outside Z=6.54.
        z += np.clip((z-6.54)/.8, 0, 1) * delta
        if not np.isclose(z.max(), 7.34+delta):
            raise ValueError("Front skin plane")
    elif feature == "groove":
        # The inner annulus does not touch the spring-loaded outer ring.
        mask = (r < 21) & (z == np.float32(6.54))
        if not np.allclose([r[mask].min(), r[mask].max()], [18.4, 20.6]):
            raise ValueError("Inner groove")
        z[mask] += delta
    elif feature == "height":
        mask = z == np.float32(6.22)
        if not np.allclose([r[mask].min(), r[mask].max()], [19, 20]):
            raise ValueError("Inner barrier")
        z[mask] += delta
    else:
        # Move both radii symmetrically and retain the four tie interfaces.
        inner, outer = (np.isclose(r, a, atol=.00001, rtol=0) for a in (19, 20))
        if not np.array_equal(inner | outer, r < 21):
            raise ValueError("Inner barrier side planes")
        for use, radius, sign in ((inner, 19, -1), (outer, 20, 1)):
            v[use, :2] *= 1 + sign*delta/(2*radius)
    xyz = v.astype(float)
    normal = np.cross(xyz[:, 1]-xyz[:, 0], xyz[:, 2]-xyz[:, 0])
    length = np.linalg.norm(normal, axis=1)
    if np.any(length < 1.e-12) or np.any(np.einsum("ij,ij->i", normal, tri["n"]) <= 0):
        raise ValueError(f"Collapsed or inverted triangle in {name}")
    tri["n"] = normal / length[:, None]
    target = work / f"{name}.stl"
    target.write_bytes(header + tri.tobytes())
    return {part: target}


def record(out, xy, hashes, variants):
    # Describe every input without embedding host paths.
    with (out/"leds.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["reference", "x_mm", "y_mm"])
        for ref, (x, y) in zip(REFS, xy, strict=True):
            writer.writerow([ref, round(x, 6), round(y, 6)])
    results = ["frames.csv", "leds.csv", "nominal.npz", "repeat.npz", "scans.npz"]
    fw = sorted((CORE/"src").glob("*.c")) + sorted((CORE/"include").rglob("*.h"))
    metadata = dict(mechanical_version="0.6.10", pcb_version="0.6.10", variant="closed",
                    cpl_sha256=sha(CPL), scene_sha256=hashes, checks_sha256=sha(CHECKS),
                    core_sha256={f.relative_to(CORE).as_posix(): sha(f) for f in fw},
                    script_sha256={k: sha(HERE/k) for k in CODE},
                    pixel_mm=.25, side_px=SIDE, inputs=BASE, reflectance=surfaces(hashes),
                    contact_dz_mm=OFFSET, counts=FIELDS, block_size=BLOCK,
                    full_seed_and_samples=FULL, scan_seed=SEED, scan_samples=N_SCAN,
                    dimensions_mm=DIMENSIONS, modified_stl_sha256=variants, optical=OPTICAL,
                    high_transmission=HIGH, high_b_variants=TEST_B,
                    results_sha256={k: sha(out/k) for k in results})
    (out/"inputs.json").write_text(json.dumps(metadata, indent=2)+"\n")


def sweep(exe, scene, out, work, jobs):
    xy, hashes = sources(scene)
    materials = surfaces(hashes)
    maps, variants = {}, {}
    for name in SCANS:
        paths = perturb(scene, work, TEST_B.get(name, name))
        if paths:
            variants[name] = {p: sha(f) for p, f in paths.items()}
        print(name, end="  ", flush=True)
        counts, images = trace(exe, scene, xy, materials, N_SCAN, jobs,
                               opt=parameters(name), overrides=paths)
        maps[name+"_batches"] = counts
        maps[name] = np.array([images[s].sum(0) for s in RINGS], dtype=np.uint32)
    np.savez_compressed(out/"scans.npz", **maps)
    if not np.array_equal(sources(scene)[0], xy):
        raise ValueError("Input geometry changed during tracing")
    record(out, xy, hashes, variants)


def run(scene, out, jobs):
    xy, hashes = sources(scene)
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        exe, fw = work/"transport", work/"frames"
        subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-O2", "-I", CORE/"include",
                        HERE/"frames.c", *sorted((CORE/"src").glob("*.c")), "-lm", "-o", fw], check=True)
        (out/"frames.csv").write_bytes(subprocess.check_output([fw]))
        subprocess.run([os.getenv("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                        HERE/"trace.cpp", "-o", exe], check=True)
        for name, (seed, samples) in FULL.items():
            print(name, end="  ", flush=True)
            c, m = trace(exe, scene, xy, surfaces(hashes), samples, jobs, seed=seed)
            store_map(out/f"{name}.npz", xy, c, m)
        sweep(exe, scene, out, work, jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=ROOT/"assembly-mesh/scene")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=3)
    args = parser.parse_args()
    run(args.scene.resolve(), args.out.resolve(), args.jobs)
