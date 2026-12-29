"""Independent checks for the released baseline and the clean regeneration."""

from hashlib import sha256
import json
import math
from pathlib import Path
import re

from design import HERE, PREV, legacy, require
from pcb_reference import PCB_KEY

ROOT = HERE.parents[2]
FROZEN = HERE / "output"
HISTORY = Path(__file__).with_name("history.json")
HISTORY_SHA = "281b6459bcf66f751cf051029c889c9714455af60430c0c648057d3129c736bb"
HISTORIC_INPUTS_SHA = "7eec147167adb937f7e8ceb5b4dd0389e6d3be5aa2a2d4c30474edb66ed1837a"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def history(meta):
    """Restore the regression which release.inputs conditionally skips on a new clone."""
    require(legacy.sha(HISTORY) == HISTORY_SHA, "historical evidence changed")
    previous = read(HISTORY)
    prior, fresh = previous["scene_sha256"], meta["scene_sha256"]
    deleted = {
        "copper.stl",
        "cu_barrier.stl",
        "cu_finish.stl",
        "rim_bond.stl",
        "rim_seat.stl",
    }
    require(prior.keys() - fresh.keys() == deleted, "unexpected historic removals")
    require(not fresh.keys() - prior.keys(), "unexpected new mesh")
    changed = {key for key in fresh if fresh[key] != prior[key]}
    require(changed == {"rear.stl", "scene.json"}, "unexpected historic mesh changes")
    require(
        digest(previous["locked_sources"]) == HISTORIC_INPUTS_SHA, "historical inputs"
    )
    require(
        previous["locked_sources"][PCB_KEY] == meta["locked_sources"][PCB_KEY],
        "board datum",
    )
    require(previous["cell_leads_sha256"] == digest(meta["cell_leads"]), "lead route")
    for key in ("corrected_xy_angle", "led_count"):
        require(previous[key] == meta["source"][key], key)
    return dict(
        source_checks_sha256=previous["source_sha256"],
        reference_version=previous["version"],
        unchanged=len(fresh) - len(changed),
        changed=sorted(changed),
        removed=sorted(deleted),
    )


def legacy_path(key):
    path = Path(key)
    if path.parent.name == "coupons":
        return "output/" + path.suffix[1:] + "/" + path.name
    if key.startswith("adjust/button-"):
        return "output/tools/" + path.name
    return "output/" + key


def frozen_release():
    """Use release.inputs only on original artifacts, without rewriting any hashes."""
    import release

    meshes = ROOT / "assembly-mesh"
    frozen, _ = release.inputs(meshes / "scene", meshes / "fixtures")
    manifest = {
        line.split(maxsplit=1)[1].lstrip("*./"): line.split()[0]
        for line in (PREV / "manifest.sha256").read_text().splitlines()
        if line.strip()
    }
    inherited = frozen["unchanged_from_v067_sha256"]
    require(len(inherited) == 42, "inherited part inventory")
    for key, file_hash in inherited.items():
        original = legacy_path(key)
        require(
            file_hash
            == manifest[original]
            == legacy.sha(PREV / original)
            == frozen["files_sha256"][key],
            f"unverified inherited part {key}",
        )
    for name in (
        "checks",
        "adjust",
        "aids",
        "coupon_check",
        "motion",
        "registration",
        "spring",
        "tolerances",
    ):
        rel = f"output/{name}.json"
        require(legacy.sha(PREV / rel) == manifest[rel], f"v0.6.7 audit {name}")
    history(frozen)
    return frozen


# The Part 21 header carries export time. The translator and XCAF occurrence
# counters depend on what was exported first in that OCCT process. Strip only
# those counters, never solid numbers, references, labels, units or transforms.
PRODUCT_NUMBER = re.compile(rb"Open CASCADE STEP translator 7\.7 \d+")
OCCURRENCE = re.compile(rb"NEXT_ASSEMBLY_USAGE_OCCURRENCE\('\d+'")
NUMBER = re.compile(rb"(?<![A-Za-z0-9_#])[-+]?(?:\d+\.\d*|\.\d+)(?:[Ee][-+]?\d+)?")
PRESENTATION = b"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION"
STYLE_REFERENCE = re.compile(rb"#\d+")
STYLE_TYPES = {
    PRESENTATION,
    b"STYLED_ITEM",
    b"PRESENTATION_STYLE_ASSIGNMENT",
    b"SURFACE_STYLE_USAGE",
    b"SURFACE_SIDE_STYLE",
    b"SURFACE_STYLE_FILL_AREA",
    b"FILL_AREA_STYLE",
    b"FILL_AREA_STYLE_COLOUR",
    b"COLOUR_RGB",
}


def entities(path):
    raw = path.read_bytes()
    require(raw.startswith(b"ISO-10303-21;") and raw.count(b"DATA;") == 1, path.name)
    section = raw.split(b"DATA;", 1)[1].strip()
    require(section.endswith(b"END-ISO-10303-21;"), f"incomplete STEP {path.name}")
    section = PRODUCT_NUMBER.sub(b"Open CASCADE STEP translator", section)
    section = OCCURRENCE.sub(b"NEXT_ASSEMBLY_USAGE_OCCURRENCE('id'", section)
    return b" ".join(section.split())


def appearance(raw):
    """Resolve XCAF's unordered colour subgraph back to its geometry IDs.

    This is deliberately specific to the exporter in this project. Reject
    unknown entities in this section rather than silently dropping them.
    """
    position = raw.find(PRESENTATION)
    if position < 0:
        return raw, []
    start = raw.rindex(b";", 0, position) + 1
    body, marker, tail = raw[start:].partition(b"ENDSEC;")
    require(marker and tail.strip() == b"END-ISO-10303-21;", "STEP trailer")
    nodes = {}
    roots = []
    for record in body.split(b";"):
        if not record.strip():
            continue
        name, value = b"".join(record.split()).split(b"=", 1)
        kind = value.partition(b"(")[0]
        require(kind in STYLE_TYPES and name not in nodes, "STEP presentation entity")
        nodes[name] = value
        if kind == PRESENTATION:
            roots.append(name)
    visited = set()

    def resolve(match):
        key = match[0]
        if key not in nodes:
            return key
        visited.add(key)
        return STYLE_REFERENCE.sub(resolve, nodes[key])

    groups = []
    for key in roots:
        visited.add(key)
        node = nodes[key]
        items = STYLE_REFERENCE.findall(node)
        require(len(items) >= 2 and items[-1] not in nodes, "STEP presentation context")
        members = sorted(STYLE_REFERENCE.sub(resolve, item) for item in items[:-1])
        groups.append((items[-1], members))
    require(visited == nodes.keys(), "unused STEP colours")
    return raw[:start], sorted(groups)


def step_equivalence(generated, published):
    """Compare the complete entity streams, including placements and CAD topology."""
    left, right = entities(generated), entities(published)
    peak = 0.0
    precision = 0.0
    count = left.count(b";")
    left, render = appearance(left)
    right, original = appearance(right)
    require(render == original, f"STEP colour assignment {generated.name}")
    if left != right:
        require(
            left.count(b";") == right.count(b";"), "STEP entity count " + generated.name
        )
        for a, b in zip(left.split(b";"), right.split(b";"), strict=True):
            if a == b:
                continue
            require(
                NUMBER.sub(b"@", a) == NUMBER.sub(b"@", b),
                f"STEP structure changed in {generated.name} near {a[:20]!r}",
            )
            # OCCT sometimes derives 1e-7 vs 2e-7 mm for the model uncertainty.
            # Keep that comparison separate from every actual geometry value.
            measure = b"UNCERTAINTY_MEASURE_WITH_UNIT(" in a
            for x, y in zip(NUMBER.findall(a), NUMBER.findall(b), strict=True):
                delta = abs(float(x) - float(y))
                require(math.isfinite(delta), "nonfinite STEP scalar")
                if measure:
                    precision = max(precision, delta)
                else:
                    peak = max(peak, delta)
    require(peak <= 1e-8, f"STEP geometry {generated.name}, delta {peak}")
    require(precision <= 1.01e-7, "STEP precision changed")
    return dict(
        entities=count - 2,
        colour_groups=len(render),
        max_abs_scalar_delta=peak,
        uncertainty_delta_mm=precision,
    )


def cad(out, frozen):
    dest = out / "output"
    current = read(dest / "checks.json")
    files = current["files_sha256"]
    expected = frozen["files_sha256"]
    require(files.keys() == expected.keys() and len(files) == 54, "CAD inventory")
    for key in frozen.keys() - {"files_sha256", "unchanged_from_v067_sha256"}:
        require(current[key] == frozen[key], "CAD metadata " + key)
    verdicts = {}
    for key, checksum in files.items():
        source = dest / key
        baseline = FROZEN / key
        require(legacy.sha(source) == checksum, f"new hash {key}")
        require(legacy.sha(baseline) == expected[key], f"released hash {key}")
        inherited = key in frozen["unchanged_from_v067_sha256"]
        entry = dict(
            inherited=inherited, released_sha256=expected[key], fresh_sha256=checksum
        )
        if inherited:
            entry["legacy_source"] = legacy_path(key)
        if key.endswith(".stl"):
            require(checksum == expected[key], "printing mesh changed " + key)
            entry.update(verification="exact STL")
        else:
            require(key.endswith(".step"), key)
            entry.update(
                verification="STEP entities", **step_equivalence(source, baseline)
            )
        verdicts[key] = entry
    scene = {path.name: legacy.sha(path) for path in sorted((out / "scene").iterdir())}
    require(scene == current["scene_sha256"] and len(scene) == 48, "scene bytes")
    fixtures = {
        path.name: legacy.sha(path) for path in sorted((out / "fixtures").iterdir())
    }
    require(
        set(fixtures) == {"receiver.stl", "cradle.stl", "lift.stl", "packing.stl"},
        "fixtures",
    )
    for key, checksum in fixtures.items():
        require(
            legacy.sha(ROOT / "assembly-mesh/fixtures" / key) == checksum,
            "fixture " + key,
        )
    return dict(
        files=verdicts,
        released_checks_sha256=legacy.sha(FROZEN / "checks.json"),
        fresh_checks_sha256=legacy.sha(dest / "checks.json"),
        history=history(current),
        scene_sha256=scene,
        fixtures_sha256=fixtures,
    )


def outlines(directory):
    """DXF handles, writer IDs and timestamps vary. Check actual cutting paths."""
    import ezdxf

    def signature(path):
        drawing = ezdxf.readfile(path)
        require(
            drawing.units == ezdxf.units.MM and not drawing.audit().has_errors,
            path.name,
        )
        result = []
        for entity in drawing.modelspace():
            kind = entity.dxftype()
            if kind == "LWPOLYLINE":
                require(
                    entity.closed and entity.dxf.elevation == 0,
                    "unclosed/non-planar contour",
                )
                data = tuple(map(tuple, entity.get_points("xyseb")))
            else:
                require(kind == "CIRCLE", f"unexpected drawing entity {kind}")
                data = tuple(entity.dxf.center), entity.dxf.radius
            result.append((entity.dxf.layer, kind, tuple(entity.dxf.extrusion), data))
        return result

    released = FROZEN / "drawings"
    check = read(directory / "checks.json")
    ref = read(released / "checks.json")
    require(check["units"] == ref["units"] == "mm", "units")
    require(check["adhesive_area_mm2"] == ref["adhesive_area_mm2"], "contact area")
    require(
        check["files"].keys() == ref["files"].keys() and len(check["files"]) == 3,
        "drawings",
    )
    for key, current in check["files"].items():
        name = key + ".dxf"
        require(current["sha256"] == legacy.sha(directory / name), name)
        before = ref["files"][key]
        require(
            current == dict(before, sha256=current["sha256"]), f"drawing note {name}"
        )
        require(
            signature(directory / name) == signature(released / name), f"contour {name}"
        )
    return check


def numerical(current, original, label):
    """Allow only floating-point round-off in the generated inspection results."""
    if isinstance(original, dict):
        require(current.keys() == original.keys(), f"{label} keys")
        for key in original:
            numerical(current[key], original[key], f"{label}/{key}")
    elif isinstance(original, list):
        require(len(current) == len(original), f"{label} length")
        for i, item in enumerate(original):
            numerical(current[i], item, f"{label}/{i}")
    elif isinstance(original, float):
        require(math.isclose(current, original, rel_tol=1e-9, abs_tol=1e-8), label)
    else:
        require(type(current) is type(original) and current == original, label)


def audit_results(out, equivalent, spacer):
    output, verification = out / "output", out / "verification"
    fit = read(output / "fit.json")
    baseline_fit = read(FROZEN / "fit.json")
    require(fit["evidence"].keys() == baseline_fit["evidence"].keys(), "evidence set")
    for key, checksum in fit["evidence"].items():
        require(legacy.sha(output / key) == checksum, f"fresh evidence {key}")
    for key, check in equivalent["files"].items():
        require(
            legacy.sha(output / key) == check["fresh_sha256"], f"changed part {key}"
        )
    for key in ("scene", "fixtures"):
        for name, value in equivalent[key + "_sha256"].items():
            require(legacy.sha(out / key / name) == value, f"changed mesh {name}")
    numerical(fit, dict(baseline_fit, evidence=fit["evidence"]), "fit")
    for key in ("motion.json", "edge-check.json"):
        numerical(read(output / key), read(FROZEN / key), key)
    require(
        legacy.sha(output / "walls.csv") == legacy.sha(FROZEN / "walls.csv"),
        "wall rays",
    )
    paths = outlines(output / "drawings")
    upper = PREV / "output"
    for name in ("registration", "spring"):
        numerical(
            read(verification / f"{name}.json"), read(upper / f"{name}.json"), name
        )
    require(
        legacy.sha(verification / "spacer.stl")
        == spacer
        == legacy.sha(upper / "stl/spacer.stl"),
        "registration spacer",
    )
    trims = read(verification / "adjust.json")
    numerical(trims["variants"], read(upper / "adjust.json")["variants"], "trim")
    gauges = read(verification / "coupon_check.json")
    earlier = read(upper / "coupon_check.json")
    for key in ("stack", "latch", "gauges"):
        expected = earlier[key]
        if key == "gauges":
            # The four holes are now measured on the closed base. The fixture
            # instruction names that base. All numerical checks still apply.
            expected = dict(
                expected, fixture=expected["fixture"].replace("通风底座", "封闭底座")
            )
        numerical(gauges[key], expected, "coupons/" + key)
    tools = read(verification / "aids.json")
    tools_ref = read(upper / "aids.json")
    numerical(tools["strokes"], tools_ref["strokes"], "lift travel")
    numerical(
        tools["variants"]["closed"], tools_ref["variants"]["closed"], "closed cradle"
    )
    motion = read(output / "motion.json")
    meta = read(output / "checks.json")
    assembly = fit["assembly"]
    return dict(
        cad_files=len(equivalent["files"]),
        step_files=sum(k.endswith(".step") for k in equivalent["files"]),
        stl_files=sum(k.endswith(".stl") for k in equivalent["files"]),
        inherited_equivalent=sum(x["inherited"] for x in equivalent["files"].values()),
        scene_stl=len(equivalent["scene_sha256"]) - 1,
        fixtures=len(equivalent["fixtures_sha256"]),
        pcb_solids=meta["pcb_step"]["solids"],
        assembly_solids=fit["step"]["solids"],
        assembly_groups=fit["step"]["groups"],
        placements=meta["source"]["top"] + meta["source"]["bottom"],
        leds=meta["source"]["led_count"],
        static_pairs=assembly["assembly_pairs"],
        pairs_with_functional_envelopes=assembly["including_functional_envelopes"],
        boolean_checks=assembly["booleans_including_functional"],
        interferences=assembly["interferences"],
        motion_pairs=motion["pairs"],
        motion_blocks=motion["blocks"],
        cam_states=len(motion["contact"]["states"]),
        lift_states=len(tools["strokes"]),
        arm_mesh_runs=len(read(verification / "spring.json")["mesh_runs"]),
        wall_rays=fit["wall_rays"],
        drawings=len(paths["files"]),
        coupons=len(read(verification / "coupons.json")),
        lower_frame_trims=len(trims["variants"]),
        button_trims=len(tools["trims"]),
    )
