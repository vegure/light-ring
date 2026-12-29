"""Reproduce v0.6.9 closed-loop cases with the firmware pinned by inputs/tag.json."""

from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from copy import deepcopy
import argparse
import json
import hashlib
import gzip
import shutil
from run import Mesh, simulate, parameters, write_json, write_table, HERE
from catalogue import CASES, DETAIL, REGRESSION
from prepare import check_inputs
from geometry_check import check
import numpy as np

CORE = (
    "catalogue.py",
    "network.py",
    "desk.py",
    "positions.py",
    "loadcase.py",
    "control.py",
    "control_bridge.c",
    "prepare.py",
    "config.py",
    "run.py",
    "parameters.json",
)


def fingerprint(*, archived=False):
    """New runs always use the live tag. Only archived reports use the old tag."""
    h = hashlib.sha256()
    for p in [
        *(HERE / i for i in CORE),
        *sorted((HERE / "inputs").glob("*.npz")),
        HERE / "inputs/tag.json",
        HERE / "inputs/geometry.json",
    ]:
        h.update(p.name.encode())
        if archived and p.name == "tag.json":
            p = p.with_name("tag-archive.json")
        h.update(p.read_bytes())
    return h.hexdigest()


def spec_for(k):
    base, n, dt = REGRESSION.get(k, (k, 84, 1))
    spec = deepcopy(CASES[base])
    spec["id"] = k
    return spec, n, dt


def compute(job):
    target, key, sig = job
    dst = target / key
    spec, n, dt = spec_for(key)
    detailed = key in DETAIL
    p = parameters(spec["override"])
    check_inputs()
    if dst.exists():
        old = json.loads((dst / "run.json").read_text())
        if not (
            old["signature"] == sig
            and old["spec"] == spec
            and old["dt_s"] == dt
            and old["mesh"]["n_xy"] == n
            and (dst / "history.csv.gz").is_file()
            and (dst / "fields.npz").is_file() == detailed
        ):
            raise ValueError(
                f"Stale/incomplete data at {dst}. Choose a fresh output directory."
            )
        return key
    if sig != fingerprint():
        raise ValueError("Model changed during study")
    m = Mesh(p, n)
    with TemporaryDirectory(dir=target, prefix="partial-" + key + "-") as folder:
        folder = Path(folder)
        frames = [60, 180, 300, 600, 900, 1200, 1800, 2700]
        report, rows = simulate(
            m, spec, dt, folder if detailed else None, detailed, frames
        )
        temp = folder / "verified"
        temp.mkdir()
        if detailed:
            with np.load(folder / key / "maps.npz") as maps:
                i = int(
                    np.flatnonzero(maps["times_s"] == report["peaks"]["cell"]["t_s"])[0]
                )
                from run import MAPS

                fields = {}
                start = 0
                for name in MAPS:
                    mask = m.grids[name] >= 0
                    assert len(m.idx[name]) == int(mask.sum())
                    end = start + int(mask.sum())
                    if name in (
                        "L1",
                        "L4",
                        "core",
                        "skinA",
                        "skinB",
                        "pcm",
                        "rear",
                        "front",
                    ):
                        img = np.full(mask.shape, -32768, dtype=np.int16)
                        img[mask] = maps["centi_C"][i, start:end]
                        assert (
                            abs(
                                img.max() / 100
                                - rows[round(report["peaks"]["cell"]["t_s"] / dt) - 1][
                                    name + "_C"
                                ]
                            )
                            <= 0.005001
                        )
                        fields[name] = img
                    start = end
                assert start == maps["centi_C"].shape[1]
                np.savez_compressed(temp / "fields.npz", **fields)
        else:
            (folder / key).mkdir()
            write_table(rows, folder / key / "history.csv")
        with (
            (folder / key / "history.csv").open("rb") as src,
            gzip.GzipFile(
                str(temp / "history.csv.gz"), "wb", compresslevel=3, mtime=0
            ) as out,
        ):
            shutil.copyfileobj(src, out)
        report["signature"] = sig
        write_json(temp / "run.json", report)
        check_inputs()
        if sig != fingerprint():
            raise RuntimeError("Do not mix results across solver versions")
        temp.rename(dst)
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=2)
    parser.add_argument(
        "--case",
        nargs="+",
        choices=(*CASES, *REGRESSION, "all", "main", "resolution"),
        default=["all"],
    )
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Use Python without -O")
    check_inputs()
    check()
    k = args.case
    keys = (
        list(CASES) + list(REGRESSION)
        if k == ["all"]
        else (
            list(CASES)
            if k == ["main"]
            else (list(REGRESSION) if k == ["resolution"] else k)
        )
    )
    assert len(set(keys)) == len(keys) and set(keys) <= set(CASES) | set(REGRESSION)
    args.output.mkdir(exist_ok=True, parents=True)
    sig = fingerprint()
    print(f"{len(keys)} jobs • {sig}", flush=True)
    with ProcessPoolExecutor(args.jobs) as pool:
        result = list(pool.map(compute, [(args.output, key, sig) for key in keys]))
    assert result == keys and fingerprint() == sig
    print(f"{len(keys)} studies complete")


if __name__ == "__main__":
    main()
