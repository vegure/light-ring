# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25"]
# ///
"""Trace the assembled v0.6.6 optical cavity. Keep v0.6.5 as a frozen reference."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OLD = HERE.parents[1] / "v0.6.5/optics"
STIMULI = HERE.parents[1] / "v0.6.4/optics"
CPL = ROOT / "hardware/lceda/verification/placements.csv"
CORE = ROOT / "firmware/components/core"
# trace.cpp assumes the first two objects are translucent and 2, 3 are ring walls.
MATERIALS = dict(front=0., button=0., baffle=.83, upper=.83, pcb=.18, leds=.65,
                 lenses=.20, pads=.45, capacitors=.35, switch=.15, screws=.45,
                 tube=.35, spacers=.45, cushions=.15, rear=.15)
# Resolve coincident faces at cover contacts. Values are in mm.
OFFSET = {"button": -.00005, "upper": -.00005, "baffle": -.00005}
FIELDS = ("outer middle inner centre stray polymer baffle other limit lost "
          "cone reflected nominal_outer contour_outer").split()
RINGS = (slice(0, 36), slice(36, 60), slice(60, 76))
BASE = dict(index=1.55, mus=1.8, mua=.045, g=.58, beam=1., rho=.83, sound_bypass_mm=2.35)
SCANS = {"main": {}, "repeat": {}, "dark": {"rho": .15}, "low_scatter": {"mus": .9},
         "high_scatter": {"mus": 3.6}, "narrow": {"beam": 2.}}
SEED = 628371
# Five-degree bins. The four seat azimuths must stay within the recorded bins.
SEATS = [20, 110, 200, 290]
HOLES = [50,130,230,310]



def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(folder):
    with CPL.open(encoding="utf-8-sig") as f:
        cpl = {r["Reference"]: r for r in csv.DictReader(f)}
    leds = [cpl[f"D{k}"] for k in range(101, 177)]
    xy = np.array([(float(r["X_mm"])-100, float(r["Y_mm"])+100) for r in leds])
    spec = json.loads((folder/"scene.json").read_text())
    if spec["mechanical_version"] != "0.6.6" or spec["pcb_version"] != "0.6.2":
        raise ValueError("Check assembly and board version")
    if not np.allclose(spec["leds"], xy, rtol=0, atol=.0001):
        raise ValueError("Light centres disagree with CPL")
    if abs(spec["front_h"]-7.34) > 1e-6:
        raise ValueError("Review face classification after changing the lid")
    # The receiver is the continuous projection of the upper wall centreline,
    # including the lower bridge over the duct. It is not the diameter of the
    # silicone sleeve or of its locating collar.
    lock = spec["lock"]
    if (not np.allclose(spec["mic"], [-9.7476,-26.7812], atol=1e-5, rtol=0)
            or lock["nominal_radii_mm"] != [19.5,28.5]
            or lock["sound_bypass_mm"] != BASE["sound_bypass_mm"]):
        raise ValueError("Check projected receiver boundaries against this scene")
    pad_r=np.linalg.norm(lock["foam_centers_mm"][0])
    if not 25 < pad_r < 33:
        raise ValueError("Review light-well clearances before moving pads further")
    for points,angles,target in ((spec["holes"],HOLES,28.5),
                                 (lock["foam_centers_mm"],SEATS,pad_r)):
        x,y=np.asarray(points).T
        degrees=np.degrees(np.arctan2(y,x))%360
        if not (np.allclose(np.sort(degrees),angles,atol=.08,rtol=0) and
                np.allclose(np.hypot(x,y),target,atol=.0001,rtol=0)):
            raise ValueError("Check support azimuths before using the fixed angular bins")
    if (spec["variant"]!="vent" or lock["screw_length_mm"]!=12
            or lock["screw_head_d_mm"]!=3.65 or lock["screw_head_h_mm"]!=1.65):
        raise ValueError("Expected v0.6.6 vent assembly with nominal M2 × 12 screws")
    # Verify real cushion locations from the independently exported four solids.
    path=folder/"cushions.stl"
    raw=path.read_bytes()
    if len(raw)!=84+int.from_bytes(raw[80:84],"little")*50:
        raise ValueError("Expected a binary cushion mesh")
    xyz=np.frombuffer(raw,offset=84,dtype=[("n","<f4",3),("p","<f4",(3,3)),("attr","<u2")])["p"].reshape(-1,3)
    for point in lock["foam_centers_mm"]:
        radius=np.linalg.norm(xyz[:,:2]-point,axis=1)
        q=radius<3
        if not np.allclose([radius[q].max(),xyz[q,2].min(),xyz[q,2].max()],
                           [lock["foam_d_mm"]/2,lock["foam_land_z_mm"],lock["upper_base_mm"]],rtol=0,atol=.002):
            raise ValueError("Check assembled pad contact geometry")
    return xy


def trace(binary, folder, xy, trials, jobs, seed, maps, opt, *, overrides=None, blocks=0, bins=None):
    overrides = overrides or {}
    lines = [f"{jobs} {len(MATERIALS)} 7.34 " + " ".join(str(opt[k]) for k in
                                             ("index","mus","mua","g","beam","sound_bypass_mm"))]
    for k, r in MATERIALS.items():
        file = overrides.get(k, folder / (k + ".stl"))
        if k in ("baffle","upper"):
            r = opt["rho"]
        path = json.dumps(str(file), ensure_ascii=False)
        lines.append(f'{path} {r} {OFFSET.get(k, 0.)}')
    lines.extend(f"{x} {y} {int(t)}" for (x, y), t in zip(xy, trials, strict=True))
    if blocks:
        if maps or bins is None or np.any(trials % blocks):
            raise ValueError("Batched runs require divisible trial counts and an area map")
        lines.append(f'{seed} 2 {blocks} {json.dumps(str(bins),ensure_ascii=False)}')
    else:
        lines.append(f"{seed} {int(maps)}")
    raw = subprocess.check_output([binary], input=("\n".join(lines)+"\n").encode())
    buf = np.frombuffer(raw, "<u4").reshape(76, -1)
    if blocks:
        records = buf.reshape(76,blocks,len(FIELDS)+4*72).transpose(1,0,2)
        counts = records[:, :, :len(FIELDS)]
        area = records[:, :, len(FIELDS):].reshape(blocks,76,4,72)
        if not (np.all(counts[:, :, :10].sum(2)*blocks == trials)
                and (area.sum((2,3)) <= counts[:, :, :4].sum(2)).all()):
            raise ValueError("Unbalanced paired transport")
        return counts, area
    counts = buf[:, :len(FIELDS)].copy()
    if not np.array_equal(counts[:, :10].sum(1), trials):
        raise ValueError("Unbalanced transport")
    if not maps:
        return counts, None
    images = buf[:, len(FIELDS):].reshape(76, 2, 320, 320)
    if not (np.array_equal(images[:, 0].sum((1, 2)), counts[:, :4].sum(1))
            and np.array_equal(images[:, 1].sum((1, 2)), counts[:, 10])
            and (images[:, 0] >= images[:, 1]).all()):
        raise ValueError("Image flux does not match packet counts")
    return counts, images


def check_reference(folder, exe, jobs):
    """Reproduce every counter and the full v0.6.5 angular images for one independent seed."""
    data = OLD/"data"
    ref = json.loads((data/"new.json").read_text())
    for name, expected in ref["mesh"].items():
        if sha(folder / f"{name}.stl") != expected:
            raise ValueError(f"Changed v0.6.5 reference mesh: {name}")
    if ref["baseline"] != BASE or ref["surfaces"] != MATERIALS or ref["dz_mm"] != OFFSET:
        raise ValueError("Reference material mismatch")
    with (data/"new.csv").open() as src:
        rows = [r for r in csv.DictReader(src) if r["case"]=="repeat"]
    n = np.array([int(row["emitted"]) for row in rows])
    expected = np.array([[int(row[k]) for k in FIELDS] for row in rows])
    with np.load(data/"new.npz") as z:
        xy = z["xy_mm"]
    seed = ref["cases"]["repeat"]["seed"]
    counts, images = trace(exe,folder,xy,n,jobs,seed,True,BASE)
    with np.load(data/"repeat.npz") as maps:
        if not (np.array_equal(counts,expected) and np.array_equal(images[:,0],maps["face"])
                and np.array_equal(images[:,1],maps["cone"])):
            raise ValueError("Check build environment and reference geometry")
    print("v0.6.5 regression",n.sum(),"packets, all 76 × 14 counts and both maps reproduced",flush=True)


def simulate(folder, exe, out, n, jobs):
    mesh = {k: sha(folder / f"{k}.stl") for k in MATERIALS}
    scene=sha(folder/"scene.json")
    cases = {}
    xy = sources(folder)
    with (out/"new.csv").open("w", newline="") as fp:
        wr = csv.writer(fp, lineterminator="\n")
        wr.writerow(["case", "reference", "x_mm", "y_mm", "emitted", *FIELDS])
        for key, changes in SCANS.items():
            opt = BASE | changes
            seed = SEED + (key == "repeat")
            maps = key in ("main","repeat")
            trials = np.full(76, n if maps else n//6)
            if key == "main":
                trials[36] *= 10  # single-lamp view
                trials[26:28] *= 2  # tighter spacing at USB
            start = time.monotonic()
            cnt, images = trace(exe, folder, xy, trials, jobs, seed, maps, opt)
            if cnt[:, 8:10].sum() > trials.sum() * .0001:
                raise ValueError(f"Unresolved paths: {cnt[:, 8:10].sum(0)}")
            frac = cnt[:, :4] / trials[:, None]
            if (frac.sum(1) < .05).any():
                raise ValueError("Check light source alignment")
            for i, row in enumerate(cnt):
                wr.writerow([key, f"D{101+i}", *np.round(xy[i], 6), trials[i], *row])
            fp.flush()
            if maps:
                name = "new" if key == "main" else "repeat"
                np.savez_compressed(out/f"{name}.npz", face=images[:, 0], cone=images[:, 1],
                                    emitted=trials, xy_mm=xy)
            cases[key] = dict(**opt, seed=seed)
            mid = (cnt[36:60,12]+cnt[36:60,2])/trials[36:60]
            print(key, round(time.monotonic()-start, 1), "s",
                  "front %", round(100*frac.sum(1).mean(), 3),
                  "fixed middle spill %", round(100*mid.sum()/frac[36:60].sum(), 3),
                  "unresolved", int(cnt[:, 8:10].sum()), flush=True)
    if scene!=sha(folder/'scene.json') or mesh != {k: sha(folder / f"{k}.stl") for k in MATERIALS}:
        raise ValueError("Input geometry changed during tracing")
    ref = {f: sha(OLD/"data"/f) for f in ("new.json","new.csv","new.npz","repeat.npz","frames.csv")}
    inputs = {f: sha(out/f) for f in ("new.csv","new.npz","repeat.npz","frames.csv")}
    spec = json.loads((folder/"scene.json").read_text())
    geometry = {k:spec[k] for k in ("mechanical_version","pcb_version","variant",
                                    "holes","mic","chamber","front_h","lock")}
    settings = dict(geometry=geometry,cpl=sha(CPL), mesh=mesh, scene=scene, baseline=BASE, surfaces=MATERIALS, dz_mm=OFFSET,
                    cases=cases, rays_per_led=n, driver=sha(Path(__file__)), reference=ref,
                    transport=sha(HERE/"trace.cpp"), frames=sha(STIMULI/"frames.c"), results=inputs)
    (out/"new.json").write_text(json.dumps(settings, indent=2)+"\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene", type=Path, help="v0.6.6 assembly directory")
    ap.add_argument("--reference", type=Path, help="optional exact v0.6.5 regression on archived meshes")
    ap.add_argument("--out", type=Path, default=HERE/"data")
    ap.add_argument("--samples", type=int, default=144000)
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args()
    if args.samples < 6000 or not 1 <= args.jobs <= 16:
        ap.error("Use at least 6000 samples and 1–16 workers")
    if args.scene is None and args.reference is None:
        ap.error("Specify --scene or --reference")
    with tempfile.TemporaryDirectory() as tmp:
        exe, fw = Path(tmp)/"transport", Path(tmp)/"frames"
        subprocess.run([os.getenv("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                        HERE/"trace.cpp", "-o", exe], check=True)
        if args.reference:
            check_reference(args.reference.resolve(),exe,args.jobs)
        if not args.scene:
            return
        args.out.mkdir(exist_ok=True, parents=True)
        subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-O2", "-I", CORE/"include",
                        STIMULI/"frames.c", *sorted((CORE/"src").glob("*.c")), "-lm", "-o", fw], check=True)
        (args.out/"frames.csv").write_bytes(subprocess.check_output([fw]))
        if sha(args.out/"frames.csv") != sha(OLD/"data/frames.csv"):
            raise ValueError("Firmware stimulus no longer matches v0.6.5")
        simulate(args.scene.resolve(), exe, args.out, args.samples, args.jobs)


if __name__ == "__main__":
    main()
