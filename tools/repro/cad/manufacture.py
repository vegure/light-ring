"""Regenerate all D-variant manufacturing geometry using the actual model functions.

No released STEP, STL or DXF participates in the construction of a new part.
The output tree mirrors the current release, including the legacy print datums.
"""

import json

import cadquery as cq

import design as d
from design import build, legacy, m, require, shape
import aids

import adjust
import coupon_check
import registration


def board_reference(directory, refs):
    # Recovered from the two-line PCB export in v0.6.4/generate.py. The refs
    # themselves come from design.make(), with today's board and CPL locks.
    path = directory / "step" / f"pcb-v{d.VERSION}.step"
    return build.export_assembly(
        path,
        refs,
        title=f"Light Ring PCB v{d.VERSION} reference",
        colors=d.base.COLORS,
        write_pcurves=True,
    )


def gauges(directory, items):
    result = {}
    for name, thing in (
        ("cell-bond", items["cell_bond"]),
        ("insulator", items["insulator"]),
        ("low-foot", items["foot_1"]),
        (
            "edge-interfaces",
            cq.Compound.makeCompound([items[k] for k in d.edgepads.NAMES]),
        ),
        ("wire-envelopes", cq.Compound.makeCompound([items[k] for k in d.WIRE])),
        ("spacer", shape(m.spacer())),
    ):
        path = directory / "reference" / (name + ".step")
        thing.exportStep(str(path))
        result[name] = build.step_check(path, thing)
    return result


def samples(directory, a, lid):
    # Preserve the local coupon sectors qualified in v0.6.7. They use the old
    # unmodified snap/ear stock. The full housing, gauges and all assembly tests
    # are based on the closed v0.6.10 body with its four updated cell stops.
    p, b = a["p"], a["b"]
    # test-stack-rear contains part of the old ventilation pattern. Only this
    # trial sector uses the vent stock. It must never replace the closed tray.
    blank = d.rear.mechanism(p, b, "vent")["rear"]
    stock = dict(a["stock"], rear=m.tray(blank, p, b, variant="vent"))
    blades = legacy.coupons(p, b, lid, stock)
    require(len(blades) == 9, "coupon set")
    result = {}
    for name, wp in blades.items():
        result[name] = legacy.one(directory, name, shape(wp), name.endswith("-front"))
        for ext in ("step", "stl"):
            path = directory / ext / f"{name}.{ext}"
            path.rename(directory / "coupons" / path.name)
    return result


def tooling(directory, a):
    p, b = a["p"], a["b"]
    aids.OUT = directory
    result = {}
    for name, model, degrees in (
        ("receiver", d.receiver(b), 180),
        ("lift", aids.fork(), 90),
        ("cradle", aids.cradle(b), 0),
    ):
        _, result[name] = aids.write(directory / "tools", name, model, degrees)
    result["trims"] = dict(
        aids.try_button(directory / "adjust", p, b, short) for short in (0.0, 0.20)
    )
    return result


def emit(out, a):
    directory, verification = out / "output", out / "verification"
    for name in ("step", "stl", "adjust", "coupons", "tools", "reference"):
        (directory / name).mkdir(parents=True)
    scene = d.build_scene(out / "scene", a)
    d.fixtures(out / "fixtures", a["b"])
    items = a["items"]
    lid = m.front(a["skin"], 0.0)
    print("Exporting free-state SLA parts", flush=True)
    printed = {}
    for key in ("rear", "front", "button", "baffle", "upper"):
        part = "rear-closed" if key == "rear" else key
        obj = shape(lid) if key == "front" else items[key]
        printed[part] = legacy.one(directory, part, obj, key in ("front", "button"))
    print("Exporting gauges, coupons, tools and trim sizes", flush=True)
    coupons = samples(directory, a, lid)
    tools = tooling(directory, a)
    trims = adjust.generate(directory, a["b"])
    reference = gauges(directory, items)
    build.write_json(verification / "coupons.json", coupons)
    build.write_json(verification / "aids.json", tools)
    build.write_json(verification / "adjust.json", trims)
    print("Exporting PCB and assembled product", flush=True)
    board = board_reference(directory, a["refs"])
    assembled = build.export_assembly(
        directory / "step/light-ring-closed.step",
        items,
        title=f"Light Ring ME v{d.VERSION} - closed resin base",
        colors=d.COLORS,
        write_pcurves=True,
    )
    assembled["groups"] = len(items)
    require(d.locked(a["source"]) == a["hashes"], "PCB changed during generation")
    files = {
        path.relative_to(directory).as_posix(): legacy.sha(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }
    require(len(files) == 54, "unexpected CAD file count")
    report = dict(
        mechanical_version=d.VERSION,
        pcb_version=d.VERSION,
        variant="closed",
        source=a["source"],
        locked_sources=a["hashes"],
        lock=m.lock_meta(),
        scene_sha256=scene,
        cell_leads=a["route"],
        printed=printed,
        receiver=tools["receiver"],
        pcb_step=board,
        assemblies={"light-ring-closed": assembled},
        reference=reference,
        files_sha256=files,
    )
    build.write_json(directory / "checks.json", report)
    return report


def readback(out):
    directory, verification = out / "output", out / "verification"
    print("Checking nine coupons, four mounting seats and SLA registration", flush=True)
    coupons = json.loads((verification / "coupons.json").read_text())
    checks = coupon_check.inspect(directory, coupons)
    build.write_json(verification / "coupon_check.json", checks)
    # This mesh measures a purchased spacer. It is not a printable SKU.
    spacer = verification / "spacer.stl"
    build.print_mesh("spacer", shape(m.spacer()), spacer)
    digest = legacy.sha(spacer)
    results = registration.inspect(directory, spacer, digest)
    build.write_json(verification / "registration.json", results)
    return digest
