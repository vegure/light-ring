# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""One-factor optical sensitivities. Not a combined fit/strength test."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import numpy as np

from simulate import BASE, HERE, HOLES, sha, sources, trace
from screen import SEED, grid, metrics, validate
from trim import triangles, SAMPLES, BLOCKS
from report import table

# No simultaneous perturbations. The detector, PCB and front stay fixed.
HEADS = {"small":(3.50,1.50), "large":(3.80,1.80)}
PARTS = ("upper", "cushions")
SHIFT, YAW, SCALE = .12, .12, .15
CHANGES = {"left":(-SHIFT,0,0,0),"right":(SHIFT,0,0,0),
           "up":(0,SHIFT,0,0),"down":(0,-SHIFT,0,0),
           "cw":(0,0,-YAW,0),"ccw":(0,0,YAW,0),
           "expand":(0,0,0,SCALE),"shrink":(0,0,0,-SCALE)}
GROUPS = (*HEADS, *CHANGES)


def move(src, dest, offset):
    dx,dy,deg,percent=offset
    t=np.deg2rad(deg)
    scale=1+percent/100
    header,tri=triangles(src)
    transform=np.array([[np.cos(t),np.sin(t)],[-np.sin(t),np.cos(t)]])
    p=tri["p"]
    p[...,:2]=scale*(p[...,:2] @ transform)+[dx,dy]
    normal=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    tri["n"]=normal/np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-20)
    dest.write_bytes(header+tri.tobytes())


def head(src, size, base):
    _,tri=triangles(src)
    v=tri["p"].reshape(-1,3)
    for angle in np.radians(HOLES):
        r=np.linalg.norm(v[:,:2]-28.5*np.array([np.cos(angle),np.sin(angle)]),axis=1)
        use=(r<4)&(v[:,2]>=base-.0001)
        assert np.allclose([r[use].max()*2,v[use,2].max()-base],size,rtol=0,atol=.005)


def sweep(scene, heads, data, jobs, tmp):
    info=validate(scene,data)
    base=info["geometry"]["lock"]["ear_top_mm"]
    head(scene/"screws.stl",(3.65,1.65),base)
    xy=sources(scene)
    exe,mask=tmp/"transport",tmp/"bins.bin"
    grid().tofile(mask)
    subprocess.run([os.getenv("CXX","c++"),"-std=c++17","-O3","-pthread",
                    HERE/"trace.cpp","-o",exe],check=True)
    rows,models=[],{}
    for key in GROUPS:
        if key in HEADS:
            files={"screws":heads/key/"screws.stl"}
            head(files["screws"],HEADS[key],base)
        else:
            files={k:tmp/(k+".stl") for k in PARTS}
            for k,f in files.items():
                move(scene/(k+".stl"),f,CHANGES[key])
        models[key]={k:sha(f) for k,f in files.items()}
        a,b=trace(exe,scene,xy,np.full(76,SAMPLES),jobs,SEED,False,BASE,
                  overrides=files,blocks=BLOCKS,bins=mask)
        assert a[...,8:10].sum() < .0001*76*SAMPLES
        rows.append((a,b))
        print(key,"unresolved",a[...,8:10].sum(),flush=True)
    assert validate(scene,data)==info
    counts,profiles=zip(*rows)
    np.savez_compressed(data/"fit.npz",counts=counts,profiles=profiles)
    cfg=dict(groups=GROUPS,heads=HEADS,move_parts=PARTS,
             shift_xy_mm_yaw_deg_scale_pct=CHANGES,
             meshes=models,seed=SEED,blocks=BLOCKS,samples_per_led=SAMPLES,
             nominal=sha(data/"screen.json"),raw=sha(data/"fit.npz"),
             script=sha(Path(__file__)),transport=sha(HERE/"trace.cpp"))
    (data/"fit.json").write_text(json.dumps(cfg,indent=2)+"\n")


def analyse(data):
    cfg=json.loads((data/"fit.json").read_text())
    basis=json.loads((data/"screen.json").read_text())
    assert cfg["script"]==sha(Path(__file__)) and cfg["raw"]==sha(data/"fit.npz")
    assert cfg["nominal"]==sha(data/"screen.json") and basis["raw"]==sha(data/"screen.npz")
    assert cfg["transport"]==basis["transport"]==sha(HERE/"trace.cpp")
    assert cfg["groups"]==list(GROUPS)
    for k in ("seed","blocks","samples_per_led"):
        assert cfg[k]==basis[k]
    with np.load(data/"screen.npz") as src, np.load(data/"fit.npz") as extra:
        i=basis["groups"].index("C")
        ct,profile=[np.concatenate([src[k][i:i+1],extra[k]]) for k in ("counts","profiles")]
    assert ct.shape==(len(GROUPS)+1,BLOCKS,76,14) and profile.shape==(*ct.shape[:3],4,72)
    assert np.all(ct[...,:10].sum(-1)*BLOCKS==SAMPLES)
    assert np.all(profile.sum((-1,-2))<=ct[...,:4].sum(-1))
    rows=[]
    for key,c,p in zip(("C",*GROUPS),ct,profile,strict=True):
        C=c.sum(0,dtype=np.int64)
        P=p.sum(0,dtype=np.int64)
        results=[metrics(C,P,SAMPLES)]
        results += [metrics(C-a,P-b,SAMPLES-SAMPLES//BLOCKS) for a,b in zip(c,p)]
        if key=="C":
            baseline=results
        for k,v in results[0].items():
            delta=np.array([x[k]-y[k] for x,y in zip(results,baseline,strict=True)])
            rows.append([key,k,v,delta[0],np.sqrt(BLOCKS-1)*delta[1:].std()])
    table(data/"fit.csv","case metric pct delta_pp paired_se_pp",rows)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene",type=Path)
    ap.add_argument("--heads",type=Path,help="Directory with small and large screw sets")
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--jobs",type=int,default=4,choices=range(1,17))
    args=ap.parse_args()
    if args.scene or args.heads:
        if not args.scene or not args.heads:
            ap.error("Supply both --scene and --heads")
        with tempfile.TemporaryDirectory() as tmp:
            sweep(args.scene,args.heads,args.data,args.jobs,Path(tmp))
    analyse(args.data)
