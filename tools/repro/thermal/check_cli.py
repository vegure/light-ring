"""Regress per-case CLI isolation, adapted from the v0.6.8 check_cli.py."""

from __future__ import annotations

import csv
from math import isfinite
from tempfile import TemporaryDirectory
from pathlib import Path

from common import invoke, require, sha

CASES = ("desk", "noedge", "under")
COLUMNS = ("pcb_C", "cell_C", "rear_C", "energy_error_J", "rad_W", "edge_W")


def inspect(history, isolated):
    require(history.read_bytes() == isolated.read_bytes(), "CLI state leaked between cases")
    with history.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == 30, "CLI regression duration")
    for index, row in enumerate(rows, 1):
        require(float(row["t_s"]) == index, "CLI regression time")
        require(all(isfinite(float(row[k])) for k in COLUMNS), "Nonfinite CLI response")
        require(abs(float(row["energy_error_J"])) < 1e-5, "CLI energy imbalance")
    return {k: float(rows[-1][k]) for k in COLUMNS}


def check(stage, out):
    """Different link conductance and material/desk overrides must not share stale state."""
    with TemporaryDirectory(dir=out, prefix="cli-") as tmp:
        together, alone = Path(tmp) / "combined", Path(tmp) / "alone"

        def solve(dest, *cases):
            invoke(
                stage,
                "run.py",
                "--case",
                *cases,
                "--seconds",
                "30",
                "--dt",
                "1",
                "--no-maps",
                "--output",
                dest,
            )

        solve(together, *CASES)
        results = {}
        for case in CASES:
            solve(alone, case)
            name = Path(case) / "history.csv"
            end = inspect(together / name, alone / name)
            results[case] = dict(history_sha256=sha(alone / name), at_30s=end)
        responses = {(r["at_30s"]["rear_C"], r["at_30s"]["edge_W"]) for r in results.values()}
        require(len(responses) == len(CASES), "Three different CLI responses expected")
        return results
