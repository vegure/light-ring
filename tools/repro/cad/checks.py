"""Run the production clearance, motion, section and tolerance checks on new geometry."""

from contextlib import contextmanager, redirect_stdout
import csv
import subprocess
import sys

import design as d
from design import build, legacy, require
import aids
import edgecheck
import interfaces
import limits
import movement
import spring
import tolerances
import verify_fit as fit

from verify import read, FROZEN, ROOT


@contextmanager
def setting(module, key, value):
    """Temporarily select a directory/variant for a legacy single-process entry point."""
    was = getattr(module, key)
    try:
        setattr(module, key, value)
        yield
    finally:
        setattr(module, key, was)


def wall_scan(scratch, verification):
    output = d.OUT
    exe = scratch / "walls"
    source = d.PREV / "walls.cpp"
    compiler = subprocess.run(
        ["c++", "-std=c++17", "-O3", str(source), "-o", str(exe)],
        capture_output=True,
        text=True,
    )
    if compiler.returncode:
        raise RuntimeError(f"walls.cpp failed to compile\n{compiler.stderr}")
    if compiler.stderr:
        # The imported optics translation unit can warn about its unused main.
        warning = compiler.stderr.replace(str(ROOT) + "/", "").replace(
            str(scratch), "<build>"
        )
        (verification / "compiler.log").write_text(warning, encoding="utf-8")
    parts = [
        p.relative_to(output)
        for folder in ("stl", "tools")
        for p in sorted((output / folder).glob("*.stl"))
    ]
    require(len(parts) == 8, "five production parts and three tools")
    with (output / "walls.csv").open("x") as stream:
        subprocess.run([exe, *parts], cwd=output, stdout=stream, check=True)
    with (output / "walls.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    require(
        len(rows) == len(parts)
        and {r["part"] for r in rows} == {p.name for p in parts}
        and all(
            int(r["misses"]) == 0 and float(r["min_opposing_mm"]) >= 0.79 for r in rows
        ),
        "SLA wall scan",
    )
    return sum(int(r["rays"]) for r in rows)


def movement_and_edges(out):
    scene, output = out / "scene", d.OUT
    with setting(sys, "argv", ["movement.py", str(scene)]):
        movement.main()
    report = read(output / "motion.json")
    require(
        report["scene_sha256"] == read(output / "checks.json")["scene_sha256"],
        "motion input",
    )
    require(report["blocks"] == 0 and report["pairs"] == 1453, "blocked transition")
    require(
        report["packing_mm"]
        == dict(
            center_abs_y=d.SHIM_Y,
            width=d.SHIM_W,
            tail_abs_x=list(d.SHIM_EXIT),
            end_abs_x=d.SHIM_X,
        ),
        "loading fixture",
    )
    edgecheck.write_outputs(scene, output, out / "fixtures")
    for name in ("edge-dose.csv", "edge-layout.svg", "edge-measure.csv"):
        require(legacy.sha(output / name) == legacy.sha(FROZEN / name), name)
    return report


def upper(a, meta, frozen, motion, housing, verification):
    # Keep the original byte-for-byte gate on its intended files. Every fresh
    # upper file has independently passed the full STEP/STL checks in verify.cad.
    baseline = fit.unchanged_gates(frozen)
    original = read(d.PREV / "output/checks.json")
    require(
        original["lock"] == meta["lock"]
        and original["variants"]["closed"]["seats"]["nut_pocket_depth_mm"]
        == housing["nut_and_tape"]["nut_pocket_depth_mm"],
        "fastener input drift",
    )

    # Re-solve the free arm's 2D Q4 mesh sequence and beam control. The spring
    # library binds its destination to mount.HERE at call time.
    with setting(spring.c, "HERE", d.OUT.parent), setting(sys, "argv", ["spring.py"]):
        with (verification / "spring.log").open("x") as log, redirect_stdout(log):
            spring.main()
    (d.OUT / "spring.json").rename(verification / "spring.json")
    elastic = read(verification / "spring.json")
    seat = meta["lock"]["clip_set_mm"]
    latch = {
        name: tolerances.clamps(meta, elastic, seat, uncertainty)
        for name, uncertainty in (
            ("nominal", (0, 0, 0)),
            ("moderate", (0.15, 0.08, 0.05)),
            ("loose", (0.25, 0.15, 0.10)),
            ("independent_resin", (0.25, 0.40, 0.40)),
        )
    }
    build.write_json(verification / "tolerances.json", dict(latch=latch))
    # This version has one closed tray. The old loop evaluated three trays.
    with setting(aids.rear, "VARIANTS", ("closed",)):
        travel = aids.clearance(
            fit.read("lift", "tools"), fit.read("cradle", "tools"), a["p"], a["b"]
        )
    tools_path = verification / "aids.json"
    build.write_json(tools_path, dict(read(tools_path), **travel))

    # Only the upper inputs consumed by limits.py. Keep the complete reports
    # in output, with no copied CAD or substitute digests.
    build.write_json(verification / "checks.json", dict(lock=meta["lock"]))
    build.write_json(
        verification / "motion.json",
        dict(contact={"pick_size_mm": motion["contact"]["pick_size_mm"]}),
    )
    with setting(limits, "OUT", verification), setting(interfaces, "OUT", d.OUT):
        fresh = dict(
            upper=limits.combined(), preload=limits.preload(), pick=limits.tools()
        )
    build.write_json(verification / "upper.json", fresh)
    for key, value in read(verification / "upper.json").items():
        require(baseline[key] == value, f"recomputed upper check {key}")
    return dict(baseline, **fresh)


def run(out, scratch, a, frozen):
    output, verification = out / "output", out / "verification"
    require(d.OUT == fit.OUT == aids.OUT == output, "unexpected output path")
    meta = fit.check_inputs()
    require(
        a["hashes"] == meta["locked_sources"] and a["source"] == meta["source"],
        "stale PCBA",
    )
    print("Scanning 8 SLA parts and tools", flush=True)
    rays = wall_scan(scratch, verification)
    print("Continuous insertion, release and thermal interface checks", flush=True)
    motion = movement_and_edges(out)
    report = dict(
        version=d.VERSION,
        release="mechanical checks only",
        board_version=d.VERSION,
        wall_rays=rays,
    )
    for name, operation in (
        ("step", lambda: fit.readback(a, meta)),
        ("housing", lambda: fit.socket(a)),
        ("stack", lambda: fit.stack(a)),
        ("wiring", lambda: fit.wire_checks(a)),
        ("tools", lambda: fit.tools_fit(a)),
        ("loading", lambda: fit.loading(a)),
        (
            "assembly",
            lambda: fit.check_fit(
                a["items"],
                a["items"].keys() - a["refs"].keys(),
                a["p"],
                a["b"],
            ),
        ),
        (
            "upper_checks",
            lambda: upper(
                a,
                meta,
                frozen,
                motion,
                report["housing"],
                verification,
            ),
        ),
    ):
        print("Verifying", name, flush=True)
        report[name] = operation()
    report["evidence"] = {
        key: legacy.sha(output / key)
        for key in (
            "checks.json",
            "walls.csv",
            "motion.json",
            "step/light-ring-closed.step",
            "step/rear-closed.step",
        )
    }
    build.write_json(output / "fit.json", report)
    # shop reads checks.json and fit.json at import time.
    import shop

    shop.main()
    return report
