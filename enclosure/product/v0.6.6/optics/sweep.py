# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Compare v0.6.6 offsets with the same launch stream for each ray and each LED.

The projected detector always stays in the PCB frame.  The nominal clearances
and the mechanical feasibility of the stress cases are separate questions.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np

from report import ANGLES, R, SITES, RID, table
from simulate import BASE, SEATS, FIELDS, HERE, MATERIALS, OLD, RINGS, sha, sources, trace

BANDS = {"edge": (30., 32.), "main": (32.5, 35.5),
         "middle": (22.5, 25.5), "inner": (13.5, 16.5)}
SEED = 908223945
PARTS = ("front","button","upper","cushions")
SHIFT, YAW = .20, .12
TRANSFORMS = {"left": (-SHIFT,0,0), "right": (SHIFT,0,0),
              "down": (0,-SHIFT,0), "up": (0,SHIFT,0),
              "cw": (0,0,-YAW), "ccw": (0,0,YAW)}
HEADS = {"small": (3.50,1.50), "large": (3.80,1.80)}
GROUPS = ("reference", "nominal", *HEADS, *TRANSFORMS)
STL = np.dtype([("n","<f4",3),("p","<f4",(3,3)),("attr","<u2")])


def triangles(file):
    raw = file.read_bytes()
    count = int.from_bytes(raw[80:84],"little")
    if count<=0 or len(raw)!=84+count*50:
        raise ValueError(f"Expected binary CAD STL: {file.name}")
    return raw[:84],np.frombuffer(raw,offset=84,dtype=STL).copy()


def moved(src,dest,change):
    dx,dy,yaw=change
    a=np.radians(yaw)
    transform=np.array([[np.cos(a),np.sin(a)],[-np.sin(a),np.cos(a)]])
    header,tri=triangles(src)
    for key in ("p","n"):
        xy=tri[key][...,:2]
        local=xy @ transform
        if key=="p":
            local+=[dx,dy]
        xy[...]=local
    dest.write_bytes(header+tri.tobytes())


def check_head(file,dimensions,z):
    """Identify the four heads independently from the CAD vertex positions."""
    _,tri=triangles(file)
    p=tri["p"].reshape(-1,3).astype(float)
    for angle in np.radians(SITES["holes"]):
        r=np.linalg.norm(p[:,:2]-28.5*np.array([np.cos(angle),np.sin(angle)]),axis=1)
        chosen=(r<4)&(p[:,2]>=z-.0001)
        got=(2*r[chosen].max(), p[chosen,2].max()-z)
        if not np.allclose(got,dimensions,rtol=0,atol=.005):
            raise ValueError(f"Screw envelope {got} differs from {dimensions}")


def grid():
    # Use precisely the static report's binning, including pixels at +/- 2.5 deg.
    mask=np.full(R.shape,65535,dtype="<u2")
    for k,(a,b) in enumerate(BANDS.values()):
        loc=(R>=a)&(R<b)
        mask[loc]=ANGLES[loc]+72*k
    return mask


def validate(folder,data):
    info=json.loads((data/"new.json").read_text())
    assert info["baseline"]==BASE and info["surfaces"]==MATERIALS
    assert info["scene"]==sha(folder/"scene.json")
    for name in MATERIALS:
        if sha(folder/f"{name}.stl")!=info["mesh"][name]:
            raise ValueError(f"Rebuild baseline after changing {name}")
    return info


def sweep(args,tmp):
    data=args.data
    inputs=validate(args.scene,data)
    old=validate(args.reference,OLD/"data")
    spec=json.loads((args.scene/"scene.json").read_text())
    z=spec["lock"]["ear_top_mm"]
    check_head(args.scene/"screws.stl",(3.65,1.65),z)
    xy=sources(args.scene)
    exe=tmp/"transport"
    subprocess.run([os.getenv("CXX","c++"),"-std=c++17","-O3","-pthread",
                    HERE/"trace.cpp","-o",exe],check=True)
    mask=tmp/"bins.bin"
    grid().tofile(mask)
    counts,profiles,inputs_by_case=[],[],{}
    for name in GROUPS:
        start=time.monotonic()
        folder=args.reference if name=="reference" else args.scene
        overrides={}
        if name in TRANSFORMS:
            for part in PARTS:
                path=tmp/f"{part}.stl"
                moved(folder/path.name,path,TRANSFORMS[name])
                overrides[part]=path
        elif name in HEADS:
            path=getattr(args,name)
            check_head(path,HEADS[name],z)
            overrides["screws"]=path
        inputs_by_case[name]={k:sha(f) for k,f in overrides.items()}
        trials=np.full(76,args.samples)
        ct,profile=trace(exe,folder,xy,trials,args.jobs,SEED,False,BASE,
                         overrides=overrides,blocks=args.blocks,bins=mask)
        if ct[...,8:10].sum()>.0001*trials.sum():
            raise ValueError(f"Excess lost paths for {name}")
        counts.append(ct)
        profiles.append(profile)
        print(name,round(time.monotonic()-start,1),"s", "lost",ct[...,8:10].sum(),flush=True)
    assert validate(args.scene,data)==inputs
    assert validate(args.reference,OLD/"data")==old
    np.savez_compressed(data/"sweep.npz",counts=np.array(counts),profiles=np.array(profiles))
    index=dict(samples_per_led=args.samples,blocks=args.blocks,seed=SEED,
               groups=GROUPS,counts=FIELDS,bands_mm=BANDS,translation_mm_yaw_deg=TRANSFORMS,
               moved=PARTS,head_diameter_height_mm=HEADS,changes=inputs_by_case,
               sweep=sha(Path(__file__)),transport=sha(HERE/"trace.cpp"),
               ref=sha(OLD/"data/new.json"),base=sha(data/"new.json"),raw=sha(data/"sweep.npz"))
    (data/"sweep.json").write_text(json.dumps(index,indent=2)+"\n")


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
    cfg=json.loads((data/"sweep.json").read_text())
    assert cfg["raw"]==sha(data/"sweep.npz")
    assert cfg["ref"]==sha(OLD/"data/new.json") and cfg["base"]==sha(data/"new.json")
    assert cfg["sweep"]==sha(Path(__file__)) and cfg["transport"]==sha(HERE/"trace.cpp")
    assert cfg["groups"]==list(GROUPS) and cfg["counts"]==FIELDS
    blocks,total=cfg["blocks"],cfg["samples_per_led"]
    with np.load(data/"sweep.npz") as raw:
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
        base="reference" if name in GROUPS[:2] else "nominal"
        for k in out[name][0]:
            values=np.array([m[k] for m in out[name]])
            paired=values-np.array([m[k] for m in out[base]])
            rows.append([name,k,values[0],se(values),base,paired[0],se(paired)])
    table(data/"sensitivity.csv","case metric pct se_pp relative_to delta_pp paired_se_pp",rows)
    return out


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reference",type=Path,help="original v0.6.5 vent assembly")
    ap.add_argument("--scene",type=Path,help="final v0.6.6 vent assembly")
    ap.add_argument("--small",type=Path,help="four CAD screws with D3.50 H1.50 heads")
    ap.add_argument("--large",type=Path,help="four CAD screws with D3.80 H1.80 heads")
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--out",type=Path,default=HERE/"images")
    ap.add_argument("--jobs",type=int,default=3)
    ap.add_argument("--samples",type=int,default=96000)
    ap.add_argument("--blocks",type=int,default=20)
    args=ap.parse_args()
    paths=(args.reference,args.scene,args.small,args.large)
    if any(paths):
        if not all(paths):
            ap.error("Recomputation requires all four inputs")
        if (not 1<=args.jobs<=16 or not 6<=args.blocks<=128
                or args.samples%args.blocks or args.samples<12000):
            ap.error("Use 1–16 workers and >=12000 samples per LED divisible into 6–128 groups")
        with tempfile.TemporaryDirectory() as work:
            sweep(args,Path(work))
    results=analyse(args.data)
    from details import plot
    plot(args.data,args.out,GROUPS)
    for name in GROUPS:
        print(name,*(f"{k}: {results[name][0][k]:.4f}%" for k in ("edge_holes","edge_seats","main_holes","main_seats","spill_middle")))


if __name__=="__main__":
    main()
