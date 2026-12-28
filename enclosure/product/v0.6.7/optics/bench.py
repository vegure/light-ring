# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Build a single-file, offline, lossless optical A/B explorer."""
import argparse
import base64
import json
from pathlib import Path

import numpy as np

from report import (HERE, TAGS, CASES, read, frames, bins, R, ZONES, SITES)


def sparse(array):
    """Unsigned LEB128 pairs of (distance from prior nonzero pixel, photon count)."""
    flat = array.ravel()
    ix = np.flatnonzero(flat)
    pairs = np.column_stack((np.diff(ix,prepend=-1),flat[ix]))
    payload = bytearray()
    for v in pairs.ravel().tolist():
        while v>127:
            payload.append((v & 127)|128)
            v >>= 7
        payload.append(v)
    return base64.b64encode(payload).decode("ascii")


def scenario(data,tag):
    d = read(data,tag)
    n,counts = d["samples"],d["raw"]
    cone = np.rint(d["cone"]*n[:,None,None]).astype(int)
    assert np.array_equal(cone.sum((1,2)),counts[:,10])
    flux = np.column_stack((n,counts[:,12],counts[:,0]+counts[:,1]-counts[:,12],
                            counts[:,2],counts[:,3],counts[:,13]))
    positions = []
    for lo,hi in ZONES.values():
        mask = (R>=lo)&(R<hi)
        positions.append([round(bins(d["face"][:36],n[:36],mask,loc)[-2],1)
                          for loc in [*SITES.values(), *([d] for d in SITES["holes"]+SITES["seats"])]])
    return d["led"], dict(radius=d["radius"],flux=flux.tolist(),cone=sparse(cone),positions=positions)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--output",type=Path,default=HERE/"bench.html")
    args=ap.parse_args()
    xy,old=scenario(args.data,TAGS[0])
    ref,new=scenario(args.data,TAGS[1])
    assert np.array_equal(xy,ref)
    rgb = {k:v.tolist() for k,v in zip(CASES,frames(args.data),strict=True)}
    u = np.exp(-.5*(np.arange(-10,11)/2.4)**2)
    data=dict(xy=xy.tolist(),boards=[old,new],frames=rgb,weights=(u/u.sum()).tolist())
    source=(HERE/"bench.in.html").read_text(encoding="utf-8")
    assert source.count("/*BENCH_DATA*/")==1
    page=source.replace("/*BENCH_DATA*/",json.dumps(data,separators=(",",":")))
    args.output.write_text(page,encoding="utf-8")
    print(args.output.name,args.output.stat().st_size,"bytes")


if __name__=="__main__":
    main()
