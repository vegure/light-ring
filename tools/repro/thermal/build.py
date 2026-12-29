"""Rebuild the complete Light Ring v0.6.10 thermal study in a new directory."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile
import time

sys.dont_write_bytecode = True

from common import (  # noqa: E402
    GERBER,
    HERE,
    PLACEMENTS,
    POWER,
    REF,
    ROOT,
    SCENE,
    THERMAL,
    invoke,
    read_json,
    require,
    sha,
    write_json,
)


def parse(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="New absolute output directory")
    cli.add_argument("--scene", type=Path, default=ROOT / SCENE)
    cli.add_argument("--gerber", type=Path, default=ROOT / GERBER)
    cli.add_argument("--placements", type=Path, default=ROOT / PLACEMENTS)
    cli.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=2)
    args = cli.parse_args(argv)
    if not __debug__:
        cli.error("Do not run with -O or -OO")
    for key in ("out", "scene", "gerber", "placements"):
        if not getattr(args, key).is_absolute():
            cli.error(f"--{key} must be absolute")
    if args.out.resolve().is_relative_to(ROOT):
        cli.error("--out must be outside the checkout")
    if args.out.exists() or args.out.is_symlink():
        cli.error("--out must not exist")
    if not (args.scene / "scene.json").is_file():
        cli.error("--scene does not contain scene.json")
    for key in ("gerber", "placements"):
        if not getattr(args, key).is_file():
            cli.error(f"--{key} must identify an input file")
    return args


def artifacts(out):
    stage = out / "model" / THERMAL
    files = {
        "spots": out / "raw" / POWER / "spots.json",
        "foil": out / "raw" / POWER / "foil.npy",
        "artwork": out / "raw" / THERMAL / "artwork/artwork.npz",
        "board": out / "raw" / THERMAL / "artwork/board.json",
        "geometry": out / "raw/grid/geometry.json",
        "mesh70": stage / "inputs/thermal-70.npz",
        "mesh84": stage / "inputs/thermal-84.npz",
        "mesh112": stage / "inputs/thermal-112.npz",
        "edge_profile": stage / "edge_copper.csv",
        "edge_study": stage / "reference/edge.csv",
        "probe_error": stage / "reference/probe_error.csv",
        "cli": out / "cli.json",
        "summary": stage / "reference/summary.csv",
        "resolution": stage / "reference/resolution.csv",
        "history": stage / "reference/histories.zip",
        "audit": stage / "reference/audit.json",
        "report": stage / "results.md",
        "html": stage / "index.html",
    }
    return {k: dict(path=p.relative_to(out).as_posix(), sha256=sha(p)) for k, p in files.items()}


def execute(args):
    start = time.monotonic()
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve()
    stage = out / "model" / THERMAL
    phase = "environment"
    try:
        for key in (
            "OPENBLAS_NUM_THREADS",
            "MKL_NUM_THREADS",
            "VECLIB_MAXIMUM_THREADS",
            "OMP_NUM_THREADS",
        ):
            os.environ[key] = "1"
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        os.environ["TMPDIR"] = str(out)
        tempfile.tempdir = str(out)
        import numpy
        import scipy
        import shapely

        from check_cli import check
        from compare import compare_reports, validate_replays
        from reconstruct import geometry

        versions = dict(
            python=sys.version.split()[0],
            numpy=numpy.__version__,
            scipy=scipy.__version__,
            shapely=shapely.__version__,
        )
        phase = "geometry"
        registration = geometry(out, args.scene, args.gerber, args.placements)
        sys.path.insert(0, str(stage))
        from bench import fingerprint

        signature = fingerprint()
        require(
            signature == read_json(REF / "reference/audit.json")["signature"],
            "Rebuilt grid and sources must match the locked model signature",
        )
        phase = "cli"
        write_json(out / "cli.json", check(stage, out))
        phase = "transient"
        invoke(stage, HERE / "study.py", out, "--jobs", str(args.jobs))
        phase = "reports"
        invoke(stage, "verify.py", out / "runs", "--record")
        invoke(stage, "verify.py")
        invoke(stage, "results.py")
        invoke(stage, "report.py")
        phase = "comparison"
        comparison = compare_reports(stage)
        comparison.update(validate_replays(out / "runs", stage / "reference/histories.zip"))
        require(fingerprint() == signature, "Model changed during study")
        result = dict(
            status="PASS",
            version="v0.6.10",
            jobs=args.jobs,
            versions=versions,
            elapsed_s=round(time.monotonic() - start, 2),
            signature=signature,
            geometry=registration,
            cli_cases=3,
            comparison=comparison,
            files=artifacts(out),
        )
    except Exception as error:
        write_json(
            out / "result.json", dict(status="FAIL", phase=phase, error=type(error).__name__)
        )
        raise
    write_json(out / "result.json", result)
    print(f"[thermal] PASS in {result['elapsed_s']}s, {comparison['values']} samples checked")


if __name__ == "__main__":
    execute(parse())
