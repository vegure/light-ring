#!/usr/bin/env python3
"""Rebuild and validate Light Ring v0.6.10 manufacturing deliverables offline."""
import argparse
import collections
import csv
import datetime
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import native  # noqa: E402
from native import require, sha  # noqa: E402

HW = Path("hardware/lceda")
PROJECT = "LightRing-v0.6.10"
OLD = "LightRing-v0.6.2"
BASE_REV = "95dd321e9ebe09c1aea18859100b8ad3ade1e78a"
PRICES = Path("docs/industrial-design/electronics/pricing/smt-prices.json")
FIXTURES = HERE / "review-only"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def file_sha(path):
    return sha(path.read_bytes())


def read_rows(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def checkpoint(target, filename, data, hashes):
    require(filename in hashes and sha(data) == hashes[filename], f"input drift: {filename}")
    path = (target / filename).resolve()
    require(path.is_relative_to(target), "input path outside staging area")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def stage_files(source, target, hashes):
    for filename in hashes:
        path = (source / filename).resolve()
        require(path.is_relative_to(source) and path.is_file(), f"missing input: {filename}")
        checkpoint(target, filename, path.read_bytes(), hashes)


def historical(base, target, hashes):
    """The independent checker imports Python from this snapshot. Check before import."""
    if base is not None:
        root = base.parents[1] if base.parts[-2:] == HW.parts else base
        stage_files(root, target, hashes)
        return
    cmd = ["git", "--no-replace-objects", "-c", "protocol.allow=never", "archive",
           "--format=tar", BASE_REV, "--", *hashes]
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0")
    result = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
    require(result.returncode == 0, "need complete local history at 95dd321 or --base ABS_PATH")
    found = set()
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as src:
        for info in src:
            if info.isdir():
                continue
            require(info.isfile() and info.name not in found and info.name in hashes,
                    "unexpected historical input")
            checkpoint(target, info.name, src.extractfile(info).read(), hashes)
            found.add(info.name)
    require(found == hashes.keys(), "incomplete historical reference")


def module_at(path):
    spec = importlib.util.spec_from_file_location("process46", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_legend(process, before, after):
    # The version legend is the sole intentional change in resolved non-paste strokes.
    def canonical(data):
        return process.canonical(process.file_body(native.SILK, data))[0]

    old, new = canonical(before), canonical(after)
    require(len(old) == 2534 and len(new) == 2541 and old[:640] == new[:640]
            and old[-1746:] == new[-1746:], "unexpected change outside version legend")
    require([sha("\n".join(v[640:-1746]).encode("ascii")) for v in (old, new)] == [
        "db2830a4b54ad102afac4e3954e376f577f2ef30a8fbc46c2af1dc48f9673373",
        "c995dbc47a44ac2d05aab4345c30f8fe245f33f696e2aca365d1576d6ed74fc8",
    ], "unapproved legend strokes")


def approved_groups(pcb, old_sourcing, prices, process):
    """Group the fresh designators. Use historical package/TDK fields and dated stock."""
    old = {ref: item for item in old_sourcing for ref in item["Designator"].split(",")}
    groups = collections.defaultdict(list)
    for part in sorted(pcb, key=lambda row: process.key(row["Designator"])):
        ref, code = part["Designator"], part["LCSC"]
        groups[code, part["Manufacturer"], part["Manufacturer Part"],
               old[ref]["Package"], old[ref]["TDK_Catalog"]].append(ref)
    require(len(groups) == len(prices) == 46, "wrong number of approved BOM groups")
    rows = []
    for (code, vendor, mpn, package, catalog), refs in groups.items():
        p = prices[code]
        names = ",".join(refs)
        qty = len(refs)
        require((code, mpn, names, 5 * qty) ==
                (p["code"], p["mpn"], p["designators"], p["net_5"]),
                f"catalog mismatch: {code}")
        values = (code, vendor, mpn, catalog, package, names, qty, p["net_5"],
                  p["planned_5"], p["inventory"], p["library"],
                  "yes" if p["standard_only"] else "", p["checked_at"], p["url"])
        rows.append(dict(zip(old_sourcing[0], values, strict=True)))
    return rows


def prepare(old, hw, out, layers, raw, pcb):
    """Satisfy process46's cross-check API without any v0.6.10 release or reports."""
    process = module_at(hw / "process46.py")
    (out / PROJECT / "pcb").mkdir(parents=True)
    (out / "verification").mkdir()
    (out / "baseline").mkdir()
    release = out / "release"
    release.mkdir()
    for f in ("check_v0610.py", "baseline/pins.csv"):
        shutil.copyfile(hw / f, out / f)
    shutil.copyfile(old / OLD / "pcb/light-ring.epcb2", out / PROJECT / "pcb/light-ring.epcb2")
    shutil.copyfile(old / "verification/placements.csv", out / "verification/placements.csv")
    shutil.copyfile(old / "release/Main_CPL.xlsx", release / f"{PROJECT}-CPL.xlsx")
    shutil.copyfile(old / f"release/{OLD}-Stencil.zip", release / f"{PROJECT}-Stencil.zip")
    groups = approved_groups(pcb, read_rows(old / "verification/sourcing.csv"),
                             read_json(hw.parents[1] / PRICES), process)
    process.write_csv(out / "verification/sourcing.csv", groups)
    check_rows = [(r["MPN"], r["Designator"], r["Package"], r["LCSC"]) for r in groups]
    process.product_xlsx(old / "release/Main_BOM.xlsx", release / f"{PROJECT}-BOM.xlsx",
                         process.BOM, check_rows, datetime.datetime(1980, 1, 1))
    new = native.members(raw, {native.SILK})[native.SILK]
    check_legend(process, layers[native.SILK], new)
    native.write_cam(release / f"{PROJECT}-Gerber.zip", {**layers, native.SILK: new})


def run(scratch, script, *args):
    print(f"  {script.name}", flush=True)
    cmd = [sys.executable, "-B", "-X", "utf8", str(script), *map(str, args)]
    result = subprocess.run(cmd, cwd=scratch, encoding="utf-8", errors="replace",
                            capture_output=True)
    if result.returncode != 0:
        # Script diagnostics remain local. Never serialize paths or raw input logs.
        error = (result.stderr or result.stdout or "no diagnostics").strip().splitlines()[-1]
        raise RuntimeError(f"{script.name} failed: {error[:300]}")


def supplement(old, hw, tables):
    release, verify = hw / "release", hw / "verification"
    audit = read_json(verify / "audit46.json")
    coords = read_rows(verify / "placements.csv")
    groups = read_rows(verify / "sourcing.csv")
    sides = collections.Counter(row["Side"] for row in coords)
    art = audit["artwork"]
    require(audit["self_test"] is False and audit["baseline_parts"] == 48 and
            len(audit["changed_LCSC"]) == 32 and art["paste_pair_verified"] and
            art["duplicate_vias_removed"] == 643, "incomplete native checks")
    # The two cell probes are manual items absent from the PCB. Keep the certified
    # instructions and recompute the five-kit quantities. RT2 must exist only in SCH.
    manual = read_rows(old / "release/Manual_NTC.csv")
    rt2, = (r for r in tables["sch-bom"] if r["Designator"] == "RT2")
    require(len(manual) == 3 and rt2["Convert to PCB"] == "no" and
            rt2["Manufacturer Part"] == manual[0]["型号"] and
            manual[0]["接线端"] == "J6/J7", "manual NTC mismatch")
    for row in manual:
        row["5套净数量"] = 5 * int(row["每套数量"])
    dest = release / f"{PROJECT}-Manual_NTC.csv"
    dest.write_bytes(native.csv_bytes([manual[0].keys(), *(r.values() for r in manual)], bom=True))
    params = dict(version=PROJECT.split("-")[1], vias=art["duplicate_vias_removed"],
                  parts=len(groups), fitted=len(coords), top=sides["Top"], bottom=sides["Bottom"],
                  top_paste=art["Top"]["retained"], bottom_paste=art["Bottom"]["retained"])
    form = (FIXTURES / "process.txt.in").read_text("utf-8").format(**params)
    (release / f"{PROJECT}-process.txt").write_bytes(form.encode("utf-8"))
    return params, audit


def netlist(verify, audit, report):
    """Summarize only checks actually made here. GUI ERC/DRC results are not replayed."""
    rows = read_rows(verify / "independent-d/pins.csv")
    manual = [(r["pin"], r["reference_net"], r["sch_net"], r["pcb_net"],
               r["physical_pads"], r["result"]) for r in rows if r["ref"] == "RT2"]
    require(sorted(manual) == [
        ("1", "RT2_BIAS", "RT2_BIAS", "", "0", "manual via J6"),
        ("2", "RT2_ADC", "RT2_ADC", "", "0", "manual via J7"),
    ], "RT2 manual termination mismatch")
    rows = [r for r in rows if r["ref"] != "RT2"]
    refs = {(r["ref"], r["pin"]) for r in rows}
    pins = report["pins"]
    nets = {r["pcb_net"] for r in rows if r["pcb_net"]}
    require(len(rows) == len(refs) == pins["board"] == 870 and len(nets) == pins["nets"] == 150,
            "incorrect net or pin count")
    for row in rows:
        require(row["sch_net"] == row["reference_net"] == row["pcb_net"] and
                row["result"] == ("matched" if row["pcb_net"] else "NC"), "pin mismatch")
    repour = report["repour"]
    require(report["result"] == repour["result"] == "PASS" and
            report["raw_gerber"]["nonpaste_unchanged"] == 11 and
            not repour["fallback_from_primary"] and len(repour["physical_layers"]) == 13 and
            repour["unfiltered_paste_matches_primary_raw"] == {"GTP": True, "GBP": True},
            "missing primary or independent repour evidence")
    for check in (report, repour):
        copper = check["copper_connectivity"]
        require(not copper["opens"] and not copper["shorts"] and
                copper["connected_nets"] == len(nets), "copper connectivity differs")
    facts = dict(scope="offline SCH/PCB comparison, original and repoured artwork",
                 native_erc_drc="manual", ipc_d356a="manual",
                 source=audit["source"], pins=pins,
                 pin_table_sha256=file_sha(verify / "independent-d/pins.csv"),
                 approved_resistor_changes=len(audit["changed_LCSC"]),
                 copper=report["copper_connectivity"], repour=repour["copper_connectivity"])
    write_json(verify / "netlist.json", facts)
    return facts


def verify_outputs(hw, lock):
    require({f.name for f in (hw / "release").iterdir()} ==
            {Path(k).name for k in lock["output"] if k.startswith("release/")},
            "release must contain exactly six files")
    nonidentical = []
    for name, digest in lock["output"].items():
        file = hw / name
        if file_sha(file) == digest:
            continue
        require(name in lock["payloads"], f"output mismatch: {name}")
        with zipfile.ZipFile(file) as src:
            expected = lock["payloads"][name]
            require(len(src.infolist()) == len(expected)
                    and {n: sha(src.read(n)) for n in src.namelist()} == expected,
                    f"archive payload mismatch: {name}")
        nonidentical.append(name)
    return nonidentical


def build(args, scratch, lock):
    staged, base = scratch / "current", scratch / "base"
    old, hw = base / HW, staged / HW
    print("Validating current and historical inputs", flush=True)
    historical(args.base, base, lock["base"])
    stage_files(ROOT, staged, lock["source"])
    for name, digest in lock["fixtures"].items():
        require(file_sha(FIXTURES / name) == digest, f"review input mismatch: {name}")
    layers = native.members(old / f"release/{OLD}-Gerber.zip")
    inputs, tables = native.receipts(layers, FIXTURES, args.originals, scratch, lock)
    approved = scratch / "approval"
    prepare(old, hw, approved, layers, inputs["raw"], tables["pcb-bom"])
    run(scratch, hw / "check_v0610.py", hw)
    work = scratch / "built"
    run(scratch, hw / "process46.py", "--baseline", approved, "--project", hw / PROJECT,
        "--out", work, "--pcb-bom", inputs["pcb-bom"], "--sch-bom", inputs["sch-bom"],
        "--cpl", inputs["all-cpl"], "--raw-gerber", inputs["raw"])
    (work / "release").rename(hw / "release")
    verify = hw / "verification"
    for file in (work / "verification").iterdir():
        file.rename(verify / file.name)
    (work / "audit46.json").rename(verify / "audit46.json")
    params, audit = supplement(old, hw, tables)
    run(scratch, hw / "via_audit.py", "--hardware", hw, "--release", hw / "release",
        "--output", verify / "via-clearance.csv")
    checked = scratch / "independent-d"
    run(scratch, verify / "check_d.py", "--base", old, "--target", hw, "--out", checked,
        "--raw", inputs["raw"], "--repour", inputs["repour"])
    checked.rename(verify / "independent-d")
    report = read_json(verify / "independent-d/result.json")
    facts = netlist(verify, audit, report)
    nonidentical = verify_outputs(hw, lock)
    if args.originals:
        for rel, digest in lock["originals"].items():
            require(file_sha(args.originals / rel) == digest, f"original changed: {rel}")
    result = {
        "status": "PASS", "base_commit": BASE_REV,
        "inputs": "originals" if args.originals else "review-only",
        "native_erc_drc": "manual", "ipc_d356a": "manual",
        "source": facts["source"], "nets": facts["pins"]["nets"],
        "repour": report["repour"]["result"], "repour_layers": len(report["repour"]["physical_layers"]),
        "baseline_changes": facts["approved_resistor_changes"],
        "removed_paste": sum(report["derived_paste"]["removed"].values()),
        "raw_and_repour_layer_hashes_verified": True, "warnings": report["warnings"],
        "release_files": 6, "verified_files": len(lock["output"]),
        "byte_identical_files": len(lock["output"]) - len(nonidentical),
        "release_byte_identical": not nonidentical,
        "release_sha256": {p.name: file_sha(p) for p in (hw / "release").iterdir()},
        "smt_net_5": report["csv_checks"]["net_qty_5"],
        "smt_planned_5": report["csv_checks"]["planned_qty_5"],
        "manual_ntc_per_board": report["release"]["manual_ntc_per_board"],
        "shorts": len(facts["copper"]["shorts"]), "opens": len(facts["copper"]["opens"]),
        "repour_xor_mm2": {n: c["xor_vs_primary_mm2"]
                           for n, c in report["repour"]["copper"].items()},
        "archives_with_identical_payload_only": nonidentical, **params,
    }
    final = scratch / "publish"
    final.mkdir()
    (hw / "release").rename(final / "release")
    (final / "verification").mkdir()
    for item in verify.iterdir():
        if item.name != "check_d.py":
            item.rename(final / "verification" / item.name)
    write_json(final / "result.json", result)
    sums = [f"{file_sha(p)}  {p.relative_to(final).as_posix()}\n"
            for p in sorted(final.rglob("*")) if p.is_file()]
    (final / "SHA256SUMS").write_bytes("".join(sums).encode("utf-8"))
    require(not args.out.exists() and not args.out.is_symlink(), "destination exists")
    final.rename(args.out)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


def absolute(s):
    path = Path(s)
    if not path.is_absolute() or path.is_symlink():
        raise argparse.ArgumentTypeError("use an absolute path, without a final symlink")
    return path.resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=absolute, required=True, help="new output directory")
    parser.add_argument("--base", type=absolute, help="local reference checkout at 95dd321")
    parser.add_argument("--originals", type=absolute, help="private folder containing raw/ and reflow/")
    args = parser.parse_args()
    try:
        require(__debug__, "do not use optimized Python")
        require(not args.out.exists(), "output must be a new directory")
        for src in [ROOT, args.base, args.originals]:
            if src is not None:
                require(not args.out.is_relative_to(src), "keep output separate from inputs")
        lock = read_json(HERE / "lock.json")
        require(lock["base_commit"] == BASE_REV, "unexpected historical commit")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent, prefix=".manufacturing-") as tmp:
            build(args, Path(tmp), lock)
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f"FAIL: {error}\n")


if __name__ == "__main__":
    main()
