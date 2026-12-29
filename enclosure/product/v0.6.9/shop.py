# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy", "ezdxf>=1.3"]
# ///
"""Shop outlines, 1 unit = 1 mm. No tool compensation, default tolerance or G-code."""

import math
import json
import csv
import ezdxf
from ezdxf import units
from ezdxf.math import Vec3
import design as d

HERE = d.OUT / "drawings"
notes = {}
spec = json.loads((d.OUT / "checks.json").read_text())
fit = json.loads((d.OUT / "fit.json").read_text())
d.require(spec["mechanical_version"] == fit["version"] == d.VERSION, "stale build")
d.require(
    fit["evidence"]["checks.json"] == d.legacy.sha(d.OUT / "checks.json"), "fit stale"
)


def write(name, kind, note, poly=None, circles=(), target=0):
    doc = ezdxf.new("R2010", units=units.MM)
    doc.header["$INSUNITS"] = units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.layers.add(kind, color=7)
    m = doc.modelspace()
    if poly:
        m.add_lwpolyline(poly, format="xyb", close=True, dxfattribs={"layer": kind})
    for x, y, r in circles:
        m.add_circle((x, y), r, dxfattribs={"layer": kind})
    path = HERE / (name + ".dxf")
    doc.saveas(path)
    verify = ezdxf.readfile(path)
    assert verify.units == units.MM and not verify.audit().has_errors
    entities = list(verify.modelspace())
    assert len(entities) == len(circles) + bool(poly)
    for ent in entities:
        assert ent.dxf.layer == kind
    if poly:
        assert entities[0].closed
        for got, want in zip(entities[0].get_points("xyb"), poly, strict=True):
            assert max(abs(a - b) for a, b in zip(got, want)) < 1e-9
    for entity, (x, y, r) in zip(entities[int(bool(poly)) :], circles, strict=True):
        assert (
            entity.dxf.center.isclose(Vec3(x, y, 0))
            and abs(entity.dxf.radius - r) < 1e-9
        )
    notes[name] = dict(
        layer=kind, contours=len(entities), notes=note, sha256=d.legacy.sha(path)
    )


def rounded(cx, cy, w, h, r):
    b = math.tan(math.pi / 8)
    left, t = cx - w / 2, cy - h / 2
    x, y = left + w, t + h
    return [
        (left + r, t, 0),
        (x - r, t, b),
        (x, t + r, 0),
        (x, y - r, b),
        (x - r, y, 0),
        (left + r, y, b),
        (left, y - r, 0),
        (left, t + r, b),
    ]


def main():
    HERE.mkdir(parents=True, exist_ok=True)
    w, h, r = d.PANEL
    area = w * h - (4 - math.pi) * r * r
    d.require(abs(fit["housing"]["psa_area_mm2"] - area) < 0.0001, "blank area")
    write(
        "cell-bond",
        "DIE_CUT",
        "绝缘导热双面胶，34 × 26，圆角 R4，装后总厚 0.25。",
        rounded(0, 0, w, h, r),
    )
    write(
        "top-insulator",
        "DIE_CUT",
        "包顶保护膜，52.6 × 33.6，R1.5，含胶 0.10。图心在电池中心。",
        rounded(0, 0, *d.FACE, 1.5),
    )
    write(
        "low-foot",
        "DIE_CUT",
        "脚垫平面外形，Ø8，含胶厚 1.00，底缘以参考 STEP 为准。每套 4 片。",
        circles=[(0, 0, d.rear.FOOT_D / 2)],
    )
    with (HERE / "readme.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(["文件", "图层", "闭合轮廓", "1:1 毫米，无刀补", "SHA-256"])
        for name, row in notes.items():
            out.writerow([name + ".dxf", *row.values()])
    d.build.write_json(
        HERE / "checks.json",
        dict(
            adhesive_area_mm2=round(area, 6),
            units="mm",
            files=notes,
        ),
    )
    print("DXF", len(notes), "PSA area", area)


if __name__ == "__main__":
    main()
