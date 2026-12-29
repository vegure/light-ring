"""Pack the actual 30 degree ray counters into one offline interactive document."""
from base64 import b64encode
from io import BytesIO
import json

import numpy as np
from PIL import Image

from charts import WEIGHTS
from report import SCANS
from simulate import FULL, N_SCAN
from transport import HERE, RINGS, SIDE


def atlas(maps):
    """Three scalar fields per RGB tile. These values are counts, not display colours."""
    cols, rows = 6, (len(maps)+17)//18
    out = np.zeros((rows*SIDE, cols*SIDE, 3), np.uint8)
    for k, field in enumerate(maps):
        row, col = divmod(k//3, cols)
        if field.max() > 255:
            raise ValueError("Tile depth exceeded")
        x, y = col*SIDE, row*SIDE
        out[y:y+SIDE, x:x+SIDE, k%3] = field
    buf = BytesIO()
    Image.fromarray(out).save(buf, format="PNG")
    buf.seek(0)
    if not np.array_equal(np.asarray(Image.open(buf)), out):
        raise ValueError("Atlas round trip")
    return "data:image/png;base64,"+b64encode(buf.getvalue()).decode("ascii")


def build(d, out):
    maps = list(d["cone"])
    counts = d["batch"]["nominal"].sum(1)
    tables = [[FULL['nominal'][1], *r[:4], r[10]] for r in counts]
    for name in SCANS:
        maps.extend(d["maps"][name][:, 1])
        counts = d["batch"][name].sum(1)
        for s in RINGS:
            r = counts[s].sum(0)
            tables.append([N_SCAN*len(counts[s]), *r[:4], r[10]])
    profiles = {k: np.round(v[:, 3], 4).tolist() for (name, k), v in d["profiles"].items()
                if name == "nominal"}
    data = dict(png=atlas(maps), side=SIDE, xy=d["leds"].tolist(), scans=SCANS, n=N_SCAN,
                weights=WEIGHTS.tolist(), tables=np.asarray(tables, dtype=int).tolist(),
                frames={k: v.tolist() for k, v in d["frames"].items()}, profiles=profiles)
    source = (HERE/"bench.in.html").read_text(encoding="utf-8")
    if source.count("/*COUNTS*/") != 1:
        raise ValueError("Missing data placeholder")
    out.write_text(source.replace("/*COUNTS*/", json.dumps(data, separators=(",", ":"))), encoding="utf-8")
