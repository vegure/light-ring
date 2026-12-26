"""Regenerate the area fractions from the v0.6.2 production ZIP, and check the 76 LED positions."""

from pathlib import Path
import sys, json, hashlib, csv, math, zipfile, tempfile
import numpy as np
import shapely as sh
from copper import read_layer, holes

base = Path(sys.argv[1])
for f, h in json.load(open("hardware.json")).items():
    assert hashlib.sha256((base / f).read_bytes()).hexdigest() == h, f
pts = {
    row["Reference"]: (float(row["X_mm"]) - 100, float(row["Y_mm"]) + 100)
    for row in csv.DictReader(open(base / "verification/placements.csv"))
}
spots = json.load(open("spots.json"))
for name in [f"D{i}" for i in range(101, 177)] + ["U2", "U4", "Q2", "R15", "RT1"]:
    assert math.dist(pts[name], spots[name]) < 0.001, name
assert (
    sum(
        abs(x + 1.25) <= 26.5 and abs(y - 0.4) <= 17
        for x, y in [pts["D" + str(i)] for i in range(101, 177)]
    )
    == 28
)
print("RT1 to U2, mm", math.dist(pts["RT1"], pts["U2"]))
tmp = tempfile.TemporaryDirectory()
src = Path(tmp.name)
with zipfile.ZipFile(base / "release/LightRing-v0.6.2-Gerber.zip") as z:
    for f in z.namelist():
        if f.endswith((".DRL", ".GTL", ".G1", ".G2", ".GBL")):
            (src / Path(f).name).write_bytes(z.read(f))
drl = [
    g.buffer(a / 2, quad_segs=20)
    for cls in ["PTH", "NPTH"]
    for g, a in holes(src / f"Drill_{cls}_Through.DRL")
]
dh = sh.union_all(drl)
# 0.1 mm area quadrature, integrated over 2mm cells
axis = np.arange(-399.5, 400) / 10
x, y = np.meshgrid(100 + axis, -100 + axis)


def grid(z):
    return z.reshape(40, 20, 40, 20).mean(axis=(1, 3))


dat = []
for k in ("GTL", "G1", "G2", "GBL"):
    layer = read_layer(next(src.glob("*." + k)))
    w = sh.union_all(
        [p for block in layer.values() for p in block], grid_size=1e-6
    ).difference(dh)
    sh.prepare(w)
    field = sh.contains_xy(w, x, y)
    d = grid(field)
    print(
        k, round(w.area, 2), round(w.area / (math.pi * 37**2), 4), round(d.sum() * 4, 3)
    )
    assert abs(d.sum() * 4 / w.area - 1) < 0.003
    dat.append(d)
assert np.allclose(np.load("foil.npy"), np.stack(dat), atol=0.005)
tmp.cleanup()
print("PASS. Geometry, LED positions and copper fractions verified.")
