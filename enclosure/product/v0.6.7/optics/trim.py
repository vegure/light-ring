# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Effect of the four optional seat heights, using the released printable meshes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from screen import BANDS, SEED, grid, metrics, validate
from simulate import BASE, HERE, RINGS, sha, sources, trace
from report import table

CAD = HERE.parent / "output"
LANDS = {"nominal": 2.39, "down20": 2.19, "down10": 2.29, "up10": 2.49, "up20": 2.59}
BLOCKS, SAMPLES = 24, 72000


def triangles(file):
    raw = file.read_bytes()
    count = int.from_bytes(raw[80:84],"little")
    if count <= 0 or len(raw) != 84 + count*50:
        raise ValueError(f"Expected binary CAD STL: {file.name}")
    dtype = [("n","<f4",3),("p","<f4",(3,3)),("attr","<u2")]
    return raw[:84],np.frombuffer(raw,offset=84,dtype=dtype).copy()


def read(path):
    return json.loads(path.read_text())


def vertices(p):
    # CAD can triangulate shared planar faces differently. Compare vertex sets.
    return np.unique(np.rint(p.reshape(-1, 3).astype(float) * 100000).astype(int), axis=0)


def prepare(scene, tmp, lock):
    checks = read(CAD / "checks.json")
    adj = read(CAD / "adjust.json")
    printed = CAD / "stl/baffle.stl"
    assert checks["files_sha256"]["stl/baffle.stl"] == sha(printed)
    base, top = lock["base_z_mm"], lock["upper_base_mm"]
    assert (base, lock["foam_land_z_mm"], top) == (.50, 2.39, 4.04)
    centers = np.array(lock["foam_centers_mm"])
    xyz = vertices(triangles(scene / "baffle.stl")[1]["p"])
    near = np.linalg.norm(xyz[:, None, :2] / 1e5 - centers, axis=-1) <= 2.101
    seats = near & (xyz[:, 2:3] == 239000)
    assert np.all(seats.sum(0) > 0)
    pad_header, pads = triangles(scene / "cushions.stl")
    z = pads["p"][..., 2]
    assert np.allclose(np.unique(z), [2.39, top])
    lower = z == np.float32(2.39)
    for name, land in LANDS.items():
        src = printed
        if name != "nominal":
            src = CAD / "adjust" / f"baffle-{name}.stl"
            spec = adj["variants"][src.stem]
            assert adj["files_sha256"][src.name] == sha(src)
            assert spec["land_z_mm"] == land and spec["stl"]["print_rotate_x_deg"] == 0
            assert spec["height_from_bed_mm"] == round(land - base, 2)
            assert spec["space_at_nominal_closure_mm"] == round(top - land, 2)
        header, body = triangles(src)
        body["p"][..., 2] += base
        # The STL float32 rounding of (land - base) + base can differ
        # from float32(land) by 0.000000238 mm, creating a false optical
        # interface at the pad. Re-register only this known contact plane.
        plane = body["p"][...,2]
        top_of_land = abs(plane-land) < .0000005
        assert top_of_land.any() and np.max(abs(plane[top_of_land].astype(float)-land)) <= 5e-7
        plane[top_of_land] = land
        expected = xyz.copy()
        expected[seats.any(1), 2] = round(land * 1e5)
        actual = vertices(body["p"])
        if name != "up20":
            assert np.array_equal(actual,np.unique(expected,axis=0))
        else:
            # Z=2.59 crosses the top of the four ties at Z=2.50. This
            # changes both the trims and the tessellation along the common
            # R2.10 seat edge. No change is allowed outside that circle.
            assert spec["outside_four_seats_mm3"] == 0
            changed = set(map(tuple,actual)) ^ set(map(tuple,expected))
            for x,y,height in changed:
                d = np.linalg.norm(centers - [x/1e5,y/1e5], axis=1).min()
                assert abs(d-2.10) < .00003
                assert height in (50000,259000)
        for center in centers:
            d = np.linalg.norm(actual[:,:2]/1e5-center,axis=1)
            assert not np.any((d < 2.09) & (actual[:,2] > round(land*1e5)))
            assert ((d < 2.101) & (actual[:,2] == round(land*1e5))).sum() >= 25
        # The pads in the CAD assembly are straight cylinders, with vertices at
        # the two end planes only. Keep the top, radius and axis of each pad.
        z[lower] = land
        parts = {p: tmp / f"{name}-{p}.stl" for p in ("baffle", "cushions")}
        parts["baffle"].write_bytes(header + body.tobytes())
        parts["cushions"].write_bytes(pad_header + pads.tobytes())
        yield name, parts, {"print": sha(src), **{k: sha(p) for k, p in parts.items()}}


def compute(scene, out, jobs, tmp):
    lock = validate(scene, out)["geometry"]["lock"]
    xy = sources(scene)
    exe, bins = tmp / "transport", tmp / "bins.bin"
    grid().tofile(bins)
    subprocess.run([os.getenv("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                    HERE / "trace.cpp", "-o", exe], check=True)
    hashes, raw = {}, []
    for name, parts, sums in prepare(scene, tmp, lock):
        hashes[name] = sums
        ct, pr = trace(exe, scene, xy, np.full(76, SAMPLES), jobs, SEED,
                       False, BASE, overrides=parts, blocks=BLOCKS, bins=bins)
        raw.append((ct, pr))
        print(name, "unresolved", ct[..., 8:10].sum(), flush=True)
    validate(scene, out)
    counts, profiles = zip(*raw)
    np.savez_compressed(out / "trim.npz", counts=counts, profiles=profiles)
    meta = dict(land_z_mm=LANDS, top_mm=lock["upper_base_mm"], samples_per_led=SAMPLES,
                blocks=BLOCKS, seed=SEED, inputs=hashes, nominal=sha(out / "new.json"),
                transport=sha(HERE / "trace.cpp"), raw=sha(out / "trim.npz"),
                driver=sha(Path(__file__)), baseline=sha(out / "screen.json"))
    (out / "trim.json").write_text(json.dumps(meta, indent=2) + "\n")


def analyse(out):
    meta = read(out / "trim.json")
    assert meta["driver"] == sha(Path(__file__))
    assert meta["baseline"] == sha(out / "screen.json")
    assert meta["nominal"] == sha(out / "new.json")
    assert meta["raw"] == sha(out / "trim.npz") and meta["transport"] == sha(HERE / "trace.cpp")
    assert (meta["land_z_mm"], meta["seed"], meta["blocks"], meta["samples_per_led"]) == (
        LANDS, SEED, BLOCKS, SAMPLES)
    with np.load(out / "trim.npz") as d:
        counts, profiles = d["counts"], d["profiles"]
    assert counts.shape == (len(LANDS), BLOCKS, 76, 14)
    assert profiles.shape == (len(LANDS), BLOCKS, 76, 4, 72)
    assert np.all(counts[..., :10].sum(-1) * BLOCKS == SAMPLES)
    assert np.all(counts[..., 8:10].sum((1, 2, 3)) < 76 * SAMPLES * .0001)
    assert np.all(profiles.sum((-2, -1)) <= counts[..., :4].sum(-1))
    # With a matching stream the release print mesh reproduces the full CAD
    # nominal path counts, despite different triangulation of flat faces.
    prior = read(out / "screen.json")
    assert prior["screen"] == sha(HERE / "screen.py")
    assert prior["raw"] == sha(out / "screen.npz")
    with np.load(out / "screen.npz") as d:
        row = prior["groups"].index("C")
        assert np.array_equal(d["counts"][row], counts[0])
        assert np.array_equal(d["profiles"][row], profiles[0])
    masks = grid()
    area = np.bincount(masks[masks != 65535]).reshape(4, 72)
    darkest, rows = {}, []
    for i, (name, land) in enumerate(LANDS.items()):
        c, p = counts[i], profiles[i]
        a, b = c.sum(0, dtype=np.int64), p.sum(0, dtype=np.int64)
        minimum = {}
        cases = []
        for j in range(-1, BLOCKS):
            ct, pr, shots = (a, b, SAMPLES) if j < 0 else (
                a - c[j], b - p[j], SAMPLES - SAMPLES // BLOCKS)
            result = metrics(ct, pr, shots)
            chosen = {k: v for k, v in result.items()
                      if k == "front" or k.startswith(("spill_", "cv_"))
                      or k.endswith(("_holes", "_seats", "_mic"))}
            for k, band in enumerate(BANDS):
                selected = RINGS[max(0, k - 1)]
                hits = pr[selected, k].sum(0)
                rel = 100 * hits / area[k] * area[k].sum() / hits.sum()
                if j < 0:
                    # Compare fixed windows, chosen once in the standard frame.
                    darkest.setdefault(band, rel.argmin())
                    minimum[band + "_fixed_min"] = (5 * rel.argmin(), rel.min())
                chosen[band + "_fixed_min"] = rel[darkest[band]]
                chosen[band + "_of_emitted"] = 100 * hits.sum() / (len(pr[selected]) * shots)
            cases.append(chosen)
        if i == 0:
            ref = cases
        for key, value in cases[0].items():
            delta = np.array([x[key] - r[key] for x, r in zip(cases, ref, strict=True)])
            fixed = 5 * darkest[key.split("_")[0]] if key in minimum else ""
            rows.append([name, land, round(meta["top_mm"] - land, 2), key, value, delta[0],
                         np.sqrt(BLOCKS - 1) * delta[1:].std(), fixed, *minimum.get(key, ("", ""))])
    table(out / "trim.csv", "case land_z_mm gap_mm metric pct delta_pp paired_se_pp "
          "fixed_deg min_deg min_pct", rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene", type=Path, help="Recompute from the assembled vent geometry")
    ap.add_argument("--out", type=Path, default=HERE / "data")
    ap.add_argument("--jobs", type=int, default=4, choices=range(1, 17))
    args = ap.parse_args()
    if args.scene:
        args.out.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory() as folder:
            compute(args.scene, args.out, args.jobs, Path(folder))
    analyse(args.out)
