"""Recompute the v0.6.10 thermal geometry from fabrication and CAD inputs."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZipFile

import numpy as np
import shapely as sh

from common import (
    GERBER,
    GRIDS,
    HW,
    PLACEMENTS,
    POWER,
    PRODUCT,
    REF,
    ROOT,
    SCENE,
    THERMAL,
    arrays_equal,
    invoke,
    read_json,
    require,
    sha,
    write_json,
)

LAYERS = ("GTL", "G1", "G2", "GBL")
ART = {
    "Gerber_TopLayer.GTL",
    "Gerber_InnerLayer1.G1",
    "Gerber_InnerLayer2.G2",
    "Gerber_BottomLayer.GBL",
    "Drill_PTH_Through.DRL",
    "Drill_NPTH_Through.DRL",
}
# The primary BOM and CPL do not contain mounting holes or test points.
SITES = (
    *(f"D{i}" for i in range(101, 177)),
    *(f"H{i}" for i in range(1, 5)),
    *(f"J{i}" for i in range(1, 8)),
    "J13",
    "J14",
    "Q1",
    "Q2",
    "R15",
    "RT1",
    "SW1",
    "TP11",
    "U2",
    "U3",
    "U4",
    "U6",
    "U7",
    "U8",
    "U9",
    "U13",
    "U14",
    "U15",
)
UNFITTED = {"H1", "H2", "H3", "H4", "J2", "J3", "J4", "J5", "J6", "J7", "J13", "J14", "TP11"}


def copy(src, dst):
    require(src.is_file() and not dst.exists(), f"Invalid staging of {src.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    require(sha(src) == sha(dst), f"Source changed while staging {src.name}")


def by_reference(path, column):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp))
    data = {row[column]: row for row in rows}
    require(len(data) == len(rows) and all(data), f"Duplicate or empty reference in {path.name}")
    return data


def spots(cpl, component_data):
    """Return centre-relative millimetres, preserving the drawing's negative Y zero."""
    require(len(cpl) == 250 and len(component_data) == 290, "Unexpected component count")
    require(set(SITES) - cpl.keys() == UNFITTED, "Unexpected soldered sites")
    result = {}
    for ref in SITES:
        comp = component_data[ref]
        x, y = float(comp["x_mm"]), float(comp["y_mm"])
        if ref in cpl:
            part = cpl[ref]
            a, b = float(part["X_mm"]), float(part["Y_mm"])
            require(
                comp["fitted"] == "True"
                and part["Side"] == comp["side"]
                and math.dist((x, y), (a, b)) < 0.00001,
                f"Placement mismatch at {ref}",
            )
            x, y = a, b
        else:
            require(comp["fitted"] == "False", f"Missing populated part {ref}")
        result[ref] = [round(x - 100, 4), round(y + 100, 4) or -0.0]
    return result


def check_placements(path):
    """Allow variations in row order, decimal notation and line endings only."""
    cpl = by_reference(path, "Reference")
    locked = by_reference(ROOT / PLACEMENTS, "Reference")
    require(cpl.keys() == locked.keys(), "CPL designators changed")
    for ref, row in cpl.items():
        original = locked[ref]
        require(row.keys() == original.keys(), "CPL columns changed")
        for key, value in row.items():
            if key.endswith("_mm") or key in {"Rotation_deg", "Paste_windows"}:
                same = float(value) == float(original[key])
            else:
                same = value == original[key]
            require(same, f"CPL mismatch {ref} {key}")
    return cpl


def coverage(gerber, work):
    """Independent 0.1 mm quadrature on 2 mm cells, following recheck_board.py."""
    from copper import holes, read_layer

    with ZipFile(gerber) as z:
        files = [
            f for f in z.namelist() if Path(f).suffix in {".DRL", ".GTL", ".G1", ".G2", ".GBL"}
        ]
        require(len(files) == len(ART) and {Path(f).name for f in files} == ART, "Gerber members")
        for f in files:
            (work / Path(f).name).write_bytes(z.read(f))
    drills = sh.union_all(
        [
            geo.buffer(d / 2, quad_segs=20)
            for kind in ("PTH", "NPTH")
            for geo, d in holes(work / f"Drill_{kind}_Through.DRL")
        ]
    )
    axis = np.arange(-399.5, 400) / 10
    x, y = np.meshgrid(100 + axis, -100 + axis)
    layers = []
    for suffix in LAYERS:
        layer = read_layer(next(work.glob("*." + suffix)))
        area = sh.union_all(
            [p for block in layer.values() for p in block], grid_size=1e-6
        ).difference(drills)
        sh.prepare(area)
        frac = sh.contains_xy(area, x, y).reshape(40, 20, 40, 20).mean(axis=(1, 3))
        require(abs(frac.sum() * 4 / area.area - 1) < 0.003, f"Coverage mismatch at {suffix}")
        layers.append(frac)
    return np.stack(layers)


def raw_board(raw, gerber, placements):
    """Keep the supplied production inputs and their hashes separate from the CAD lock."""
    power = raw / POWER
    thermal = raw / THERMAL
    for path in (
        POWER / "copper.py",
        POWER / "arcgeom.py",
        THERMAL / "board_raster.py",
        THERMAL / "build_grid.py",
    ):
        copy(ROOT / path, raw / path)
    for src, rel in ((gerber, GERBER), (placements, PLACEMENTS)):
        copy(src, raw / rel)
    inputs = {str(p.relative_to(HW)): sha(raw / p) for p in (GERBER, PLACEMENTS)}
    write_json(power / "hardware.json", inputs)
    cpl = check_placements(raw / PLACEMENTS)
    components = by_reference(ROOT / HW / "verification/independent-d/components.csv", "reference")
    positions = spots(cpl, components)
    (power / "spots.json").write_text(json.dumps(positions, allow_nan=False), encoding="utf-8")
    require(sha(power / "spots.json") == sha(ROOT / POWER / "spots.json"), "105 source positions")
    sys.path.insert(0, str(power))
    try:
        with tempfile.TemporaryDirectory(dir=raw) as work:
            foil = coverage(raw / GERBER, Path(work))
    finally:
        sys.path.pop(0)
    np.save(power / "foil.npy", foil, allow_pickle=False)
    original = np.load(ROOT / POWER / "foil.npy", allow_pickle=False)
    require(
        foil.dtype == original.dtype and np.array_equal(foil, original), "Coarse copper coverage"
    )
    invoke(thermal, "board_raster.py", "--output", thermal / "artwork")
    a, b = thermal / "artwork", REF / "artwork"
    produced, reference = (read_json(p / "board.json") for p in (a, b))
    expected = {str(HW / k): v for k, v in inputs.items()}
    require(produced.pop("sources") == expected, "Raster source binding")
    reference.pop("sources")
    require(produced == reference, "Gerber area, lands or part positions changed")
    require(arrays_equal(a / "artwork.npz", b / "artwork.npz", "artwork") == 3, "Copper arrays")
    return dict(
        source_sha256=expected,
        placements=len(cpl),
        spots=len(positions),
        unpopulated_sites=len(UNFITTED),
        foil_values=foil.size,
        foil_max_abs_error=float(np.max(np.abs(foil - original))),
        artwork_pitch_mm=produced["grid_mm"],
        barrels_by_layer=produced["counts"],
        artwork_sha256=sha(a / "artwork.npz"),
    )


def stage_model(model, raw):
    """Copy sources and signed input manifests. Never stage existing solver outputs."""
    names = {
        PRODUCT / "assembly-D.json",
        PRODUCT / "output/checks.json",
        PRODUCT / "output/stl/rear-closed.stl",
        PRODUCT / "output/step/rear-closed.step",
        PRODUCT / "output/step/light-ring-closed.step",
        PRODUCT / "output/step/pcb-v0.6.10.step",
        HW / "baseline/LightRing-v0.6-KiCad.zip",
        GERBER,
        PLACEMENTS,
        HW / "LightRing-v0.6.10/pcb/light-ring.epcb2",
    }
    names.update(p.relative_to(ROOT) for p in REF.glob("*.py"))
    names.update(
        THERMAL / n
        for n in (
            "control_bridge.c",
            "parameters.json",
            "index.html.in",
            "inputs/tag.json",
            "inputs/tag-archive.json",
            "README.md",
            "method.md",
            "control_notes.md",
            "probe_error.md",
            "requirements.txt",
        )
    )
    for pattern in ("src/*.c", "include/lr/*.h"):
        names.update(p.relative_to(ROOT) for p in (ROOT / "firmware/components/core").glob(pattern))
    for path in sorted(names):
        src = ROOT / path
        # geometry_check authenticates the locked release bytes. A different
        # ZIP envelope or row order has already passed the physical checks.
        if path in {GERBER, PLACEMENTS} and sha(raw / path) == sha(src):
            src = raw / path
        copy(src, model / path)
    (model / THERMAL / "reference").mkdir()


def check_scene(scene, built, locked):
    """An STL header can vary. Accept a new hash only after checking every vertex."""
    import build_grid

    produced = read_json(built)
    reference = read_json(locked)
    fresh = produced.pop("assembly_sha256")
    expected = reference.pop("assembly_sha256")
    require(fresh.keys() == expected.keys() and len(fresh) == 24, "Scene parts")
    maximum = 0.0
    for part, digest in fresh.items():
        name = ("rear" if part == "rear-closed" else part) + ".stl"
        actual, official = scene / name, ROOT / SCENE / name
        require(
            sha(actual) == digest and sha(official) == expected[part], f"Mesh provenance {part}"
        )
        if digest != expected[part]:

            def vertices(path):
                data = path.read_bytes()
                count = int.from_bytes(data[80:84], "little")
                require(len(data) == 84 + 50 * count, f"Malformed STL {name}")
                return np.frombuffer(data, dtype=build_grid.FACET, offset=84)["xyz"].astype(float)

            x, y = vertices(actual), vertices(official)
            require(x.shape == y.shape and np.isfinite(x).all(), f"Changed STL topology {part}")
            maximum = max(maximum, float(np.max(np.abs(x - y))))
            require(maximum <= 0.000005, f"Changed STL coordinates {part}")
    volumes = produced.pop("volume_mm3")
    original_volumes = reference.pop("volume_mm3")
    require(produced == reference and volumes.keys() == original_volumes.keys(), "Scene geometry")
    for name, value in volumes.items():
        require(math.isclose(value, original_volumes[name], rel_tol=1e-8), f"Volume drift {name}")
    return dict(
        mesh_parts=len(fresh),
        stl_hashes_matched=sum(fresh[k] == expected[k] for k in fresh),
        stl_max_error_mm=maximum,
        scene_sha256=sha(scene / "scene.json"),
    )


def geometry(out, scene, gerber, placements):
    raw, model = out / "raw", out / "model"
    summary = raw_board(raw, gerber, placements)
    stage_model(model, raw)
    copy(raw / POWER / "spots.json", model / POWER / "spots.json")
    positions = read_json(raw / POWER / "spots.json")
    leds = np.asarray(read_json(scene / "scene.json")["leds"])
    require(
        leds.shape == (76, 2)
        and np.allclose(
            leds,
            [positions[f"D{i}"] for i in range(101, 177)],
            rtol=0,
            atol=0.000005,
        ),
        "CAD LED positions differ from PCB placement centres",
    )
    art = raw / THERMAL / "artwork"
    grid = raw / "grid"
    invoke(raw / THERMAL, "build_grid.py", scene, "--artwork", art, "--output", grid)
    stage = model / THERMAL
    sys.path.insert(0, str(stage))
    try:
        import section

        summary.update(check_scene(scene, grid / "geometry.json", REF / "inputs/geometry.json"))
        summary["arrays_per_grid"] = {}
        for n in GRIDS:
            name = f"thermal-{n}.npz"
            count = arrays_equal(grid / name, REF / "inputs" / name, name)
            require(count == 61, name)
            summary["arrays_per_grid"][str(n)] = count
            copy(grid / name, stage / "inputs" / name)
        # geometry_check binds the signed STL identities. The raw manifest and
        # **all generated matrices** are preserved. Only the release metadata
        # may be rebound after both the vertex and array checks above.
        generated = grid / "geometry.json"
        original = REF / "inputs/geometry.json"
        target = stage / "inputs/geometry.json"
        summary["raw_geometry_sha256"] = sha(generated)
        summary["metadata_rebound"] = sha(generated) != sha(original)
        if summary["metadata_rebound"]:
            meta, locked = read_json(generated), read_json(original)
            for key in ("assembly_sha256", "volume_mm3"):
                if meta[key] != locked[key]:
                    meta[key] = locked[key]
            write_json(target, meta)
        else:
            copy(generated, target)
        require(sha(target) == sha(original), "Geometry lock")
        profile = section.sample(art / "artwork.npz")
        np.savetxt(
            stage / "edge_copper.csv",
            profile,
            delimiter=",",
            fmt="%.12f",
            header="radial_depth_mm,L1,L2,L3,L4",
            comments="",
        )
        require(sha(stage / "edge_copper.csv") == sha(REF / "edge_copper.csv"), "Four edge arcs")
    finally:
        sys.path.pop(0)
    invoke(stage, "prepare.py", "--check")
    invoke(stage, "section.py", "--check-artwork", art / "artwork.npz")
    invoke(stage, "section.py", "reference/edge.csv")
    invoke(stage, "geometry_check.py")
    invoke(stage, "control.py")
    invoke(stage, "probe_error.py")
    return summary
