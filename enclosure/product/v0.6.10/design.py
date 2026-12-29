# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2", "trimesh==5.2.6", "numpy<2.3", "scipy"]
# ///
"""v0.6.10, closed resin floor with bonded pack and four edge bridges.

Body coordinates in mm, Z=0 on the light side of the v0.6.10 board, +X
right, USB at -Y. Print files represent free bodies. Bonded films, the
board, putty, insulation, rubber and harness paths are purchase gauges.
Only the explicitly versioned output and the requested scene are written.
"""

from __future__ import annotations
import argparse
from pathlib import Path
import sys
import json
import math
import shutil
from tempfile import TemporaryDirectory

import cadquery as cq
import trimesh
import edgepads
import harness

HERE = Path(__file__).resolve().parent
PREV = HERE.with_name("v0.6.7")
OUT = HERE / "output"
sys.path.insert(0, str(PREV))
import mount as m  # noqa: E402

sys.path.insert(
    0, str(PREV)
)  # mount added the v0.6.3 library ahead of its own directory
import generate as legacy  # noqa: E402
from mount import require, shape, build, base, rear, box, disc  # noqa: E402

VERSION = "0.6.10"
FLOOR, DZ = -8.60, -0.25
BOND, FILM, FACE = 0.25, 0.10, (52.6, 33.6)
RAIL_TOP = -7.40
FOOT_HEIGHT, GAP = 1.0, 0.50
PANEL = (34.0, 26.0, 4.0)
WIRE = tuple(harness.WIRE_COLOURS)
HEADS = ("ntc_10k", "ntc_100k")
PACK = ("cell_bond", "battery", *HEADS, "insulator", *WIRE)
COATING = {
    "cell_bond": "CEDBDA",
    "insulator": "E4C676",
}
COLORS = (
    m.COLORS | {k: "36BAA6" for k in edgepads.NAMES} | harness.WIRE_COLOURS | COATING
)
SE, SW, NE, NW = ((23.35, -17.90), (-23.35, -17.90), (23.15, 18.70), (-23.15, 18.70))


def rounded_rect(w, depth, lo, hi, xy, r):
    return box(w, depth, lo, hi, xy).edges("|Z").fillet(r)


def rail(xy):
    # Low south-east end stop passes underneath both insulated power leads.
    height = RAIL_TOP if xy == SE else -6.4
    return rounded_rect(3.5, 1.6, FLOOR, height, xy, 0.62).edges(">Z").fillet(0.24)


def four_stops(blank):
    """Replace three old constraints with four battery edge stops."""
    for x, y, w in [(-1.25, 18.70, 20.0), (12.25, -17.90, 3.5), (-14.75, -17.90, 3.5)]:
        blank = blank.cut(box(w + 0.1, 1.7, FLOOR, -5.90, (x, y)))
    for xy in (SE, SW, NE, NW):
        blank = blank.union(rail(xy))
    return blank


def foot(xy):
    top = m.FLOOR + rear.SEAT_DEPTH
    return shape(
        disc(rear.FOOT_D / 2, top - FOOT_HEIGHT, top, xy).edges("<Z").fillet(0.15)
    )


def locked(meta):
    """Check the current D assembly against the qualified mechanical datum."""
    assembly = json.loads((HERE / "assembly-D.json").read_text())
    expected = assembly["locked_sources"]
    # The CAD datum comes from the immutable pre-migration board. The
    # current PCB and Gerber filenames carry the new public version.
    reference = {
        k.replace("LightRing-v0.6.2", f"LightRing-v{VERSION}"): v
        for k, v in legacy.PUBLISHED["locked_sources"].items()
    }
    pcb = "hardware/light-ring.kicad_pcb"
    require(expected.keys() == reference.keys() and expected[pcb] == reference[pcb],
            "PCB datum or production file list changed")
    cpl = expected["hardware/lceda/verification/placements.csv"]
    require(meta == dict(legacy.PUBLISHED["source"], placements_sha256=cpl),
            "Assembly metadata differs from the qualified D variant")
    require({k: legacy.source_sha256(k) for k in expected} == expected,
            "D variant source mismatch")
    return expected


def make():
    p = m.params()
    b, source = base.load_board()
    hashes = locked(source)
    refs = base.board_items(b)
    package, skin = m.cover_set(p, b)
    items, stock = m.assembly(p, b, refs, "closed", package)
    prior = items.copy()
    items["rear"] = shape(four_stops(stock["rear"]))
    w, dep, r = PANEL
    items["cell_bond"] = shape(rounded_rect(w, dep, FLOOR, FLOOR + BOND, (0, 0), r))
    items.update({f"foot_{i}": foot(xy) for i, xy in enumerate(rear.FEET, 1)})
    for name in ("battery", *HEADS):
        shift = {"ntc_10k": harness.TS_X - 1.5, "ntc_100k": harness.CE_X + 6.90}.get(
            name, 0.0
        )
        items[name] = prior[name].translate((shift, 0, DZ))
    cell = build.bounds_of(items["battery"])
    require(
        abs(cell.zmin - FLOOR - BOND) < 1.0e-6 and abs(cell.zmax + 2.35) < 1.0e-6,
        "cell Z",
    )
    items["insulator"] = shape(
        rounded_rect(*FACE, -2.35, -2.35 + FILM, p.battery_xy, 1.5)
    )
    wires, route = harness.assembly()
    items.update(wires)
    items.update(edgepads.assembly())
    require(set(items) <= set(COLORS), str(set(items) - set(COLORS)))
    return dict(
        p=p,
        b=b,
        refs=refs,
        source=source,
        hashes=hashes,
        items=items,
        stock=stock,
        prior=prior,
        skin=skin,
        rail=shape(rail(SE)),
        route=route,
    )


def build_scene(folder, a):
    """The shared mesh scene is a closed, labelled contract with the solver and viewer."""
    p, b, items = a["p"], a["b"], a["items"]
    folder.mkdir(exist_ok=True, parents=True)
    extra = set(f.stem for f in folder.glob("*.stl")) - set(items)
    require(not extra, f"Use a clean scene directory, unexpected objects: {extra}")
    # Generate standard datums and fastener metadata without mutating the baseline.
    main = {k: v for k, v in items.items() if k in m.COLORS}
    m.scene(folder, main, p, b, "closed")
    for name in sorted(items.keys() - main.keys()):
        build.save_mesh(items[name], folder / (name + ".stl"))
    path = folder / "scene.json"
    meta = json.loads(path.read_text())
    meta.update(
        mechanical_version=VERSION,
        pcb_version="0.6.10",
        colors={name: COLORS[name] for name in items},
        cell_center_xyz_mm=[*p.battery_xy, -5.35],
        edge_angles_deg=edgepads.ARCS,
        stops_xy=[SE, SW, NE, NW],
        cell_bond_wh_r_mm=PANEL,
        table_z_mm=m.FLOOR - GAP,
        cell_leads=a["route"],
    )
    meta["params"].update(
        battery_delta_z=DZ,
        cell_bond_mm=BOND,
        cell_film_mm=FILM,
        rail_top_mm=RAIL_TOP,
        foot_height_mm=FOOT_HEIGHT,
    )
    build.write_json(path, meta)
    return {
        f.name: legacy.sha(f)
        for f in sorted(folder.iterdir())
        if f.suffix in (".json", ".stl")
    }


def receiver(b):
    """Two lead-in pegs, four dry supports entirely inside the spacer lands.
    Invert the whole stack onto the annular plate. Never push on a switch or LED.
    """
    tool = m.ring(28.5, 3.55, 4.00, 6.40).cut(box(12.0, 3.0, 3.8, 6.6, (0, -32.70)))
    for x, y in b.holes:
        foot = disc(2.23, 0.0, 4.10, (x, y))
        if x * y > 0.0:
            pin = disc(0.83, -1.00, 0.20, (x, y)).edges("<Z").chamfer(0.18)
            foot = foot.union(pin)
        tool = tool.union(foot)
    return tool


# Temporary handling shim corridors, never added to the assembled model.
# Two strips run towards opposite sides, with staggered tabs in two lanes.
SHIM_Y, SHIM_W = 5.80, 1.10
SHIM_X, SHIM_EXIT = 20.5, (36.85, 37.29)


def shim_zones():
    for sign in (-1, 1):
        inside, outside = SHIM_EXIT
        yield shape(
            box(
                SHIM_X + inside,
                SHIM_W,
                -2.25,
                -1.60,
                (sign * (inside - SHIM_X) * 0.5, sign * SHIM_Y),
            )
        )
        yield shape(
            box(
                outside - inside,
                SHIM_W,
                -2.25,
                12.0,
                (sign * (inside + outside) * 0.5, sign * SHIM_Y),
            )
        )


def packing():
    zones = iter(shim_zones())
    return cq.Compound.makeCompound([base.fuse(next(zones)).clean() for base in zones])


def fixtures(folder, b):
    import aids

    folder.mkdir(parents=True, exist_ok=True)
    for name, tool in [
        ("cradle", aids.cradle(b)),
        ("lift", aids.fork()),
        ("receiver", receiver(b)),
    ]:
        build.save_mesh(shape(tool), folder / (name + ".stl"))
    build.save_mesh(
        packing(), folder / "packing.stl"
    )  # process corridor only, not a print


def manufacture(stage, a):
    """Keep SLA uploads separate from the reference-only stock, coupons and tools."""
    import aids

    items, b = a["items"], a["b"]
    for name in ("step", "stl", "tools", "reference", "coupons", "adjust"):
        (stage / name).mkdir(parents=True, exist_ok=True)
    previous = json.loads((PREV / "output/checks.json").read_text())
    original = {}

    def copy_file(rel, to=None):
        path = PREV / "output" / rel
        result = stage / (to or rel)
        digest = legacy.sha(path)
        if rel in previous["files_sha256"]:
            require(digest == previous["files_sha256"][rel], "v0.6.7 changed: " + rel)
        else:
            key = "output/" + rel
            manifest = {
                ln.split(maxsplit=1)[1].lstrip("*./"): ln.split()[0]
                for ln in (PREV / "manifest.sha256").read_text().splitlines()
                if ln
            }
            require(digest == manifest[key], "v0.6.7 tool changed: " + rel)
        shutil.copyfile(path, result)
        require(legacy.sha(result) == digest, "failed copying " + rel)
        original[str(result.relative_to(stage))] = digest
        return result

    print("Exporting free-state SLA and tools", flush=True)
    printed = {}
    for name, key in (("rear-closed", "rear"),):
        printed[name] = legacy.one(stage, name, items[key])
    for name in ["front", "button", "upper", "baffle"]:
        obj = shape(m.front(a["skin"], 0.0)) if name == "front" else items[name]
        s = copy_file("stl/" + name + ".stl")
        part = copy_file("step/" + name + ".step")
        stl = trimesh.load_mesh(s)
        require(
            stl.is_volume
            and stl.is_watertight
            and stl.body_count == 1
            and stl.is_winding_consistent
            and abs(stl.bounds[0, 2]) < 1.0e-4
            and math.isclose(obj.Volume(), stl.volume, rel_tol=0.005),
            "print STL " + name,
        )
        printed[name] = dict(
            step=build.step_check(part, obj), stl=previous["printed"][name]["stl"]
        )
    # Only PRODUCT labels identify this reference board. Reuse the verified
    # solid entities from the earlier tool library, without re-tessellation.
    pcb = copy_file("step/pcb-v0.6.2.step", f"step/pcb-v{VERSION}.step")
    old = pcb.read_bytes()
    label = b"Light Ring PCB v0.6.2 reference"
    require(old.count(label) == 5, "PCB reference product labels changed")
    pcb.write_bytes(old.replace(label, f"Light Ring PCB v{VERSION} reference".encode()))
    original.pop(str(pcb.relative_to(stage)))
    board = build.step_check(pcb, cq.Compound.makeCompound(list(a["refs"].values())))
    for f in sorted((PREV / "output/stl").glob("test-*.stl")):
        for ext in ("stl", "step"):
            copy_file(f"{ext}/{f.stem}.{ext}", f"coupons/{f.stem}.{ext}")
    for name in ("cradle", "lift", "button-long10", "button-short10"):
        for ext in ("stl", "step"):
            copy_file(
                f"tools/{name}.{ext}",
                None if name in ("cradle", "lift") else f"adjust/{name}.{ext}",
            )
    for f in (PREV / "output/adjust").glob("baffle-*"):
        copy_file(f"adjust/{f.name}")
    rcvr, reception = aids.write(stage / "tools", "receiver", receiver(b), 180)
    gauges = {}
    for name, thing in [
        ("cell-bond", items["cell_bond"]),
        ("insulator", items["insulator"]),
        ("low-foot", items["foot_1"]),
        (
            "edge-interfaces",
            cq.Compound.makeCompound([items[k] for k in edgepads.NAMES]),
        ),
        ("wire-envelopes", cq.Compound.makeCompound([items[k] for k in WIRE])),
        ("spacer", shape(m.spacer())),
    ]:
        path = stage / "reference" / (name + ".step")
        thing.exportStep(str(path))
        gauges[name] = build.step_check(path, thing)
    print("Writing and re-reading assemblies", flush=True)
    name = "light-ring-closed"
    summary = build.export_assembly(
        stage / "step" / (name + ".step"),
        items,
        title="Light Ring ME v0.6.10 - closed resin base",
        colors=COLORS,
        write_pcurves=True,
    )
    summary["groups"] = len(items)
    print(name, summary, flush=True)
    return dict(
        printed=printed,
        receiver=reception,
        pcb_step=board,
        assemblies={name: summary},
        reference=gauges,
        unchanged_from_v067_sha256=original,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scene",
        type=Path,
        required=True,
        help="external work directory for PCB-origin STL and JSON",
    )
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--meshes-only", action="store_true")
    args = parser.parse_args()
    scene, output = args.scene.resolve(), args.output.resolve()
    require(
        scene != output and output not in scene.parents and scene not in output.parents,
        "Use separate scene and output directories",
    )
    a = make()
    scene_hashes = build_scene(scene, a)
    fixtures(scene.parent / "fixtures", a["b"])
    if args.meshes_only:
        return
    output.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent, prefix=".light-ring-") as scratch:
        stage = Path(scratch)
        exports = manufacture(stage, a)
        report = dict(
            mechanical_version=VERSION,
            pcb_version="0.6.10",
            variant="closed",
            source=a["source"],
            locked_sources=a["hashes"],
            lock=m.lock_meta(),
            scene_sha256=scene_hashes,
            cell_leads=a["route"],
            **exports,
        )
        require(locked(a["source"]) == a["hashes"], "board changed")
        report["files_sha256"] = {
            str(p.relative_to(stage)): legacy.sha(p)
            for p in sorted(stage.rglob("*"))
            if p.is_file()
        }
        build.write_json(stage / "checks.json", report)
        # Keep independently generated checks and viewer assets out of this writer.
        for f in sorted(stage.rglob("*")):
            if f.is_file():
                dest = output / f.relative_to(stage)
                dest.parent.mkdir(parents=True, exist_ok=True)
                f.replace(dest)
    print("CAD written", output, flush=True)


if __name__ == "__main__":
    main()
