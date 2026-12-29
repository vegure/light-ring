"""Run uncached v0.6.10 transients on a newly staged model and replay peak fields."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from common import THERMAL, require, write_json

FRAMES = [60, 180, 300, 600, 900, 1200, 1800, 2700]


def compute(job):
    """Keep bench.compute unchanged for ordinary cases. Retain source vectors for detail."""
    from bench import DETAIL, Mesh, check_inputs, compute as standard, fingerprint
    from bench import parameters, simulate, spec_for, write_json as report_json
    from fields import validate

    target, key, sig = job
    dest = target / key
    require(not dest.exists(), f"Unexpected cached run {key}")
    if key not in DETAIL:
        return standard(job)
    check_inputs()
    require(sig == fingerprint(), "Solver changed before transient")
    spec, n, dt = spec_for(key)
    with TemporaryDirectory(dir=target, prefix="partial-" + key + "-") as tmp:
        work = Path(tmp)
        mesh = Mesh(parameters(spec["override"]), n)
        report, rows = simulate(mesh, spec, dt, work, True, FRAMES)
        del mesh
        result = work / "verified"
        result.mkdir()
        replay = validate(work / key, report, rows, result)
        write_json(result / "replay.json", replay)
        with (
            (work / key / "history.csv").open("rb") as src,
            gzip.GzipFile(
                str(result / "history.csv.gz"), "wb", compresslevel=3, mtime=0
            ) as archive,
        ):
            shutil.copyfileobj(src, archive)
        report["signature"] = sig
        report_json(result / "run.json", report)
        check_inputs()
        require(sig == fingerprint(), "Solver changed during field replay")
        result.rename(dest)
    return key


def run(out, jobs, selected=None):
    require(__debug__, "Enable Python assertions")
    # Spawned workers inherit the parent's sys.path on macOS, Linux and Windows.
    model = out / "model" / THERMAL
    sys.path.insert(0, str(model.resolve()))
    from bench import CASES, REGRESSION, check, check_inputs, fingerprint

    check_inputs()
    check()
    keys = [*CASES, *REGRESSION]
    require(len(CASES) == 60 and len(REGRESSION) == 30 and len(set(keys)) == 90, "Study catalogue")
    if selected is not None:
        require(len(set(selected)) == len(selected) and set(selected) <= set(keys), "Unknown case")
        keys = selected
    target = out / "runs"
    target.mkdir()
    sig = fingerprint()
    print(f"[thermal] {len(keys)} jobs using model {sig}", flush=True)
    with ProcessPoolExecutor(jobs) as pool:
        completed = list(pool.map(compute, [(target, key, sig) for key in keys]))
    require(completed == keys and sig == fingerprint(), "Incomplete transient study")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=2)
    # Internal smoke tests never record or publish an audit.
    parser.add_argument("--case", nargs="+")
    options = parser.parse_args()
    run(options.directory.resolve(), options.jobs, options.case)
