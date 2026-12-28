# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["numpy>=1.25,<2.3","cadquery==2.5.2","trimesh==5.2.6","scipy"]
# ///
"""Paired optical screening. Rebuild only three solids in a temporary directory.

The v0.6.7 candidates differ in three dimensions only. The reference is the
whole earlier product. Only the chosen C assembly is a production candidate.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import numpy as np
from simulate import (BASE, SEATS, HOLES, FIELDS, HERE, MATERIALS, OLD,
                      RINGS, SIDE, sha, sources, trace)

# groove width, groove bottom (Z), inner-ring top (Z), in mm
CASES = {"P": (2.20,6.34,6.04),
         "A": (2.00,6.50,6.17), "B": (2.10,6.54,6.22), "C": (2.20,6.54,6.22),
         "D": (1.90,6.54,6.24), "E": (2.10,6.50,6.20), "F": (2.20,6.50,6.20)}
GROUPS = ("v0.6.6", *CASES)
SEED = 908223945
RID = ("outer", "middle", "inner")
SITES = {"holes":HOLES, "seats":SEATS, "top":[90], "mic":[250]}
BANDS = {"edge": (30., 32.), "main": (32.5, 35.5),
         "middle": (22.5, 25.5), "inner": (13.5, 16.5)}


def grid():
    axis = (np.arange(SIDE) + .5 - SIDE/2) / 4
    x,y = np.meshgrid(axis,-axis)
    r = np.hypot(x,y)
    angles = ((np.degrees(np.arctan2(y,x))%360 + 2.5)//5).astype(int)%72
    mask=np.full(r.shape,65535,dtype="<u2")
    for k,(a,b) in enumerate(BANDS.values()):
        loc=(r>=a)&(r<b)
        mask[loc]=angles[loc]+72*k
    return mask


def validate(folder, data):
    info=json.loads((data/"new.json").read_text())
    assert info["baseline"] == BASE and info["surfaces"] == MATERIALS
    assert info["scene"] == sha(folder/"scene.json")
    for name in MATERIALS:
        if sha(folder/f"{name}.stl") != info["mesh"][name]:
            raise ValueError(f"Rebuild baseline after changing {name}")
    return info


def meshes(m, p, b, name, tmp):
    """Keep untested dimensions identical to the nominal model in memory."""
    if name not in CASES or name == "C":
        return {}
    m.WIDTH, m.SLOT, m.INNER_TOP = CASES[name]
    files = {}
    try:
        import trimesh
        for key, obj in (("front",m.front(m.front_blank(p,b),m.SET)),
                         ("upper",m.upper(b)),("baffle",m.lower(b))):
            path = tmp / f"{name}-{key}.stl"
            m.build.save_mesh(m.shape(obj),path)
            mesh = trimesh.load_mesh(path)
            assert mesh.is_volume and mesh.body_count == 1
            files[key] = path
    finally:
        m.WIDTH, m.SLOT, m.INNER_TOP = CASES["C"]
    return files


def sweep(args,tmp):
    sys.path.insert(0,str(HERE.parent))
    import mount as m
    assert (m.WIDTH,m.SLOT,m.INNER_TOP) == CASES["C"] and m.WALL == 1
    inputs = validate(args.scene,args.data)
    old = validate(args.reference,OLD/"data")
    lock = inputs["geometry"]["lock"]
    assert tuple(lock[k] for k in ("groove_width_mm","seat_z_mm","inner_top_mm")) == CASES["C"]
    assert lock["wall_mm"] == m.WALL and sha(HERE/"trace.cpp") == inputs["transport"]
    xy = sources(args.scene)
    assert np.allclose(json.loads((args.reference/"scene.json").read_text())["leds"],xy,atol=.0001,rtol=0)
    p=m.params()
    b,_=m.base.load_board()
    exe=tmp/"transport"
    subprocess.run([os.getenv("CXX","c++"),"-std=c++17","-O3","-pthread",
                    HERE/"trace.cpp","-o",exe],check=True)
    mask=tmp/"bins.bin"
    grid().tofile(mask)
    counts,profiles,variants=[],[],{}
    for name in GROUPS:
        start=time.monotonic()
        folder=args.reference if name==GROUPS[0] else args.scene
        overrides=meshes(m,p,b,name,tmp)
        variants[name]={k:sha(f) for k,f in overrides.items()}
        trials=np.full(76,args.samples)
        ct,profile=trace(exe,folder,xy,trials,args.jobs,SEED,False,BASE,
                         overrides=overrides,blocks=args.blocks,bins=mask)
        if ct[...,8:10].sum()>.0001*trials.sum():
            raise ValueError(f"Excess lost paths for {name}")
        counts.append(ct)
        profiles.append(profile)
        print(name,round(time.monotonic()-start,1),"s", "lost",ct[...,8:10].sum(),flush=True)
    assert validate(args.scene,args.data)==inputs
    assert validate(args.reference,OLD/"data")==old
    np.savez_compressed(args.data/"screen.npz",counts=np.array(counts),profiles=np.array(profiles))
    cfg=dict(samples_per_led=args.samples,blocks=args.blocks,seed=SEED,
             groups=GROUPS,counts=FIELDS,bands_mm=BANDS,order_mm=["width","slot_z","inner_top_z"],
             variants=CASES,replaced=variants,mount=sha(HERE.parent/"mount.py"),
             screen=sha(Path(__file__)),transport=sha(HERE/"trace.cpp"),
             ref=sha(OLD/"data/new.json"),base=sha(args.data/"new.json"),raw=sha(args.data/"screen.npz"))
    (args.data/"screen.json").write_text(json.dumps(cfg,indent=2)+"\n")

def metrics(ct,profile,shots):
    # All lamps in this run have the same number of launched packets.
    vals={"front":100*ct[:,:4].sum()/(shots*76)}
    for k,section in enumerate(RINGS):
        x=ct[section].sum(0)
        outer=x[12]
        middle=x[0]+x[1]-outer
        adjacent=outer+x[2] if k==1 else middle
        vals["spill_"+RID[k]]=100*adjacent/x[:4].sum()
    part=grid()
    area=np.bincount(part[part!=65535],minlength=288).reshape(4,72)
    targets=SITES | {str(d):[d] for d in (*SITES["holes"], *SEATS)}
    for k,key in enumerate(BANDS):
        section=RINGS[max(0,k-1)]
        scores=profile[section,k,:].sum(0)
        density=scores/area[k]
        vals["cv_"+key]=100*density.std()/density.mean()
        if key in ("main","edge","middle"):
            for label,angles in targets.items():
                sub=np.array(angles)//5
                vals[key+"_"+label]=100*(scores[sub].sum()/area[k,sub].sum())/(scores.sum()/area[k].sum())
                if label in ("holes","seats"):
                    vals[key+"_"+label+"_flux"]=100*scores[sub].sum()/(len(ct[section])*shots)
    return vals


def analyse(data):
    cfg=json.loads((data/"screen.json").read_text())
    assert cfg["raw"]==sha(data/"screen.npz")
    assert cfg["ref"]==sha(OLD/"data/new.json") and cfg["base"]==sha(data/"new.json")
    assert cfg["screen"]==sha(Path(__file__)) and cfg["transport"]==sha(HERE/"trace.cpp")
    assert cfg["mount"] == sha(HERE.parent/"mount.py")
    assert cfg["groups"]==list(GROUPS) and cfg["counts"]==FIELDS
    blocks,total=cfg["blocks"],cfg["samples_per_led"]
    with np.load(data/"screen.npz") as raw:
        counts,profiles=raw["counts"],raw["profiles"]
    assert counts.shape==(len(GROUPS),blocks,76,len(FIELDS))
    assert profiles.shape==(len(GROUPS),blocks,76,4,72)
    assert np.all(counts[...,:10].sum(-1)*blocks==total)
    assert np.all(profiles.sum((-1,-2))<=counts[...,:4].sum(-1))
    assert np.all(counts[...,8:10].sum((1,2,3))<total*76*.0001)
    out={}
    for name,c,p in zip(GROUPS,counts,profiles,strict=True):
        a,b=c.sum(0,dtype=np.int64),p.sum(0,dtype=np.int64)
        # Subtract complete, matched batches before taking any ratio.
        out[name]=[metrics(a,b,total)]
        for x,y in zip(c,p,strict=True):
            out[name].append(metrics(a-x,b-y,total-total//blocks))
    def se(x):
        return np.sqrt(blocks-1)*np.std(x[1:])
    rows=[]
    for name in GROUPS:
        base="v0.6.6" if name in ("v0.6.6","C") else "C"
        for k in out[name][0]:
            values=np.array([m[k] for m in out[name]])
            paired=values-np.array([m[k] for m in out[base]])
            rows.append([name,k,values[0],se(values),base,paired[0],se(paired)])
    with (data/"screen.csv").open("w",newline="") as csvfile:
        writer=csv.writer(csvfile,lineterminator="\n")
        writer.writerow("case metric pct se_pp relative_to delta_pp paired_se_pp".split())
        for row in rows:
            writer.writerow([round(v,7) if isinstance(v,(float,np.floating)) else v for v in row])
    return out


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reference",type=Path,help="v0.6.6 vent assembly")
    ap.add_argument("--scene",type=Path,help="v0.6.7 vent assembly")
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--jobs",type=int,default=3)
    ap.add_argument("--samples",type=int,default=72000)
    ap.add_argument("--blocks",type=int,default=24)
    args=ap.parse_args()
    if args.reference or args.scene:
        if not args.scene or not args.reference:
            ap.error("Recomputation requires both scenes")
        if (not 1<=args.jobs<=16 or not 6<=args.blocks<=128
                or args.samples%args.blocks or args.samples<12000):
            ap.error("Use 1–16 workers and >=12000 samples per LED divisible into 6–128 groups")
        with tempfile.TemporaryDirectory() as work:
            sweep(args,Path(work))
    results=analyse(args.data)
    for name in GROUPS:
        print(name,*(f"{k}: {results[name][0][k]:.4f}%" for k in ("front","spill_outer","spill_middle","spill_inner")))


if __name__=="__main__":
    main()
