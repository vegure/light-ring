"""Compare regenerated trajectories, layer snapshots and reports with the release."""

from __future__ import annotations

import csv
from io import BytesIO, StringIO
import json
import math
from zipfile import ZipFile

from common import LAYERS, REF, arrays_equal, read_json, require, sha

# Much smaller than 0.01 degC field quantization. No tolerance for integer
# images, event lists, model identity, stage definitions or categorical data.
ABS_TOL = 1e-7
REL_TOL = 1e-10
EXPECTED = dict(scenarios=60, checks=30, fields=16, steps=361200)
FIXED = {
    "t_s",
    "ambient_C",
    "level",
    "sleep",
    "input_mode",
    "charge",
    "ce_gate",
    "ts_gate",
    "high",
    "awake",
    "warm",
    "hot",
    "dim",
    "overheat",
    "rilim_blocked",
    "usb_heat_lock",
    "battery_seen",
    "rilim",
}


def close(a, b):
    return (
        math.isfinite(a)
        and math.isfinite(b)
        and math.isclose(a, b, abs_tol=ABS_TOL, rel_tol=REL_TOL)
    )


def compare_json(data, locked, name):
    if type(data) is not type(locked):
        raise ValueError(f"{name} data type changed")
    if isinstance(data, dict):
        require(data.keys() == locked.keys(), f"{name} keys changed")
        for key, item in data.items():
            if key in {"events", "spec", "signature", "dt_s", "schedule", "peak_time_s", "options"}:
                require(item == locked[key], f"{name}/{key} changed")
            else:
                compare_json(item, locked[key], f"{name}/{key}")
    elif isinstance(data, list):
        require(len(data) == len(locked), f"{name} length")
        for i, (v, w) in enumerate(zip(data, locked, strict=True)):
            compare_json(v, w, f"{name}/{i}")
    elif isinstance(data, float):
        require(close(data, locked), f"{name} differs from release")
    else:
        require(data == locked, f"{name} differs from release")


def compare_csv(data, locked, name, columns=None):
    """Check each saved field, not just summary extrema or row counts."""
    a = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""))
    b = csv.reader(StringIO(locked.decode("utf-8-sig"), newline=""))
    head = next(a)
    require(head == next(b) and len(set(head)) == len(head), f"{name} header")
    if columns is not None:
        require(len(head) == columns, f"{name} columns")
    maximum = 0.0
    count = 0
    for count, (x, y) in enumerate(zip(a, b, strict=True), 1):
        require(len(x) == len(y) == len(head), f"{name} row {count} width")
        if x == y:
            continue
        for col, u, v in zip(head, x, y, strict=True):
            if u == v:
                continue
            pos = f"{name} row {count}, {col}"
            require(col not in FIXED and not col.endswith("_s"), pos)
            try:
                p, q = float(u), float(v)
            except ValueError as exc:
                raise ValueError(pos) from exc
            require(close(p, q), pos)
            maximum = max(maximum, abs(p - q))
    require(count > 0, f"{name} empty")
    return count, maximum


def compare_archive(fresh, locked, signature):
    from catalogue import CASES, DETAIL, REGRESSION

    names = set(CASES) | set(REGRESSION)
    expected = {"reports.json", *(f"{k}.csv" for k in names), *(f"{k}.npz" for k in DETAIL)}
    require(len(expected) == 107, "Unexpected release manifest")
    rows = sections = exact = 0
    max_error = 0.0
    with ZipFile(fresh) as a, ZipFile(locked) as b:
        for bundle in (a, b):
            require(
                len(bundle.namelist()) == len(expected) and set(bundle.namelist()) == expected,
                "Archive members",
            )
        meta = json.loads(a.read("reports.json"))
        original = json.loads(b.read("reports.json"))
        require(meta.keys() == names, "Archive report keys")
        compare_json(meta, original, "reports")
        for key in sorted(names):
            require(meta[key]["signature"] == signature, f"Signature mismatch {key}")
            name = key + ".csv"
            new, old = a.read(name), b.read(name)
            exact += int(new == old)
            count, error = compare_csv(new, old, name, 73)
            require(count == round(meta[key]["duration_s"] / meta[key]["dt_s"]), f"Duration {key}")
            rows += count
            max_error = max(max_error, error)
            if key in DETAIL:
                field = key + ".npz"
                sections += arrays_equal(
                    BytesIO(a.read(field)), BytesIO(b.read(field)), field, LAYERS
                )
    require(rows == 361200 and sections == 128, "Incomplete history or layer coverage")
    result = dict(
        archive_members=len(expected),
        rows=rows,
        columns=73,
        values=rows * 73,
        csv_byte_matches=exact,
        max_abs_csv_error=max_error,
        reports_exact=meta == original,
        layer_images=sections,
        layer_pixels=sections * 84 * 84,
        peaks_C={
            key: {k: meta[key]["peaks"][k]["C"] for k in ("cell", "surface", "pcb")}
            for key in ("desk", "under", "plug", "t35under", "uncal35", "t40")
        },
    )
    return result


def validate_replays(runs, archive):
    from catalogue import DETAIL

    with ZipFile(archive) as fresh:
        meta = json.loads(fresh.read("reports.json"))
    result = {}
    # This is a separate check on source-backed replay. The released ZIP
    # alone has neither the live source vectors nor the extra layer masks.
    replays = {}
    for key in DETAIL:
        folder = runs / key
        replay = read_json(folder / "replay.json")
        require(
            replay["source_sha256"] == sha(folder / "sources.npz")
            and replay["layer_masks_checked"] == 14
            and replay["archived_layers"] == 8
            and replay["source_frames"] * meta[key]["dt_s"] == meta[key]["duration_s"]
            and replay["replay_time_s"] == meta[key]["peaks"]["cell"]["t_s"]
            and replay["cell_peak_C"] == meta[key]["peaks"]["cell"]["C"],
            f"Incomplete source replay {key}",
        )
        replays[key] = replay
    result["replays"] = len(replays)
    result["replayed_steps"] = sum(v["replayed_steps"] for v in replays.values())
    result["replayed_nodes"] = sum(v["layer_nodes_checked"] for v in replays.values())
    result["max_replay_residual_W"] = max(v["max_residual_W"] for v in replays.values())
    return result


def compare_reports(stage):
    results, locked = stage / "reference", REF / "reference"
    audit = read_json(results / "audit.json")
    compare_json(audit, read_json(locked / "audit.json"), "audit")
    require(all(audit[k] == v for k, v in EXPECTED.items()), "Incomplete audit")
    data = compare_archive(results / "histories.zip", locked / "histories.zip", audit["signature"])
    for name in ("edge.csv", "probe_error.csv", "summary.csv", "resolution.csv"):
        compare_csv((results / name).read_bytes(), (locked / name).read_bytes(), name)
    require(sha(stage / "results.md") == sha(REF / "results.md"), "Rendered Markdown differs")
    new = (stage / "index.html").read_text(encoding="utf-8")
    old = (REF / "index.html").read_text(encoding="utf-8")
    if new != old:
        prefix, suffix = (REF / "index.html.in").read_text(encoding="utf-8").split("@@STUDY@@")

        def payload(html):
            require(html.startswith(prefix) and html.endswith(suffix), "HTML template differs")
            return json.loads(html[len(prefix) : len(html) - len(suffix)])

        compare_json(payload(new), payload(old), "HTML")
    data["html_exact"] = new == old
    data["audit"] = audit
    return data
