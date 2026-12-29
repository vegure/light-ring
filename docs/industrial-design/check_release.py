"""Cross-check one Light Ring release. Python 3.10+, local files only.

This ties version labels and artifact digests together. It does not replace
the EDA, firmware, mechanical or simulation checks documented in release.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = (ROOT / "VERSION").read_text().strip()
NAME = "LightRing-" + VERSION
HW = ROOT / "hardware/lceda"
PCB = HW / NAME
MECH = ROOT / "enclosure/product" / VERSION
THERMAL = ROOT / "docs" / ("thermal-assembly-" + VERSION)
MOVIE = ROOT / "video" / VERSION


def check(condition, what):
    if not condition:
        raise ValueError(what)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def manifest(root, path):
    checked = set()
    for line in path.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        file = root / name
        check(
            name not in checked and file.resolve().is_relative_to(root.resolve()), name
        )
        check(sha(file) == digest, f"{path.name} differs for {name}")
        checked.add(name)
    check(checked, f"Empty manifest {path}")
    return checked


def label(path, expected=VERSION):
    check(
        expected in path.read_text(encoding="utf-8-sig"),
        f"Missing {expected} in {path}",
    )


def sources():
    check(re.fullmatch(r"v\d+\.\d+\.\d+", VERSION), "VERSION")
    for path in (
        ROOT / "README.md",
        HERE / "README.md",
        HERE / "release.md",
        HERE / "site/index.html",
        HERE / "electronics/bom.md",
        HW / "README.md",
        MECH / "README.md",
        MECH / "preview/assembly.html",
        MECH / "optics/bench.html",
        THERMAL / "index.html",
        MOVIE / "README.md",
        ROOT / "firmware/README.md",
    ):
        label(path)
    files = manifest(ROOT, HW / "verification/SHA256SUMS")
    check(data(PCB / (NAME + ".eprj3"))["name"] == NAME, "EDA project name")
    label(PCB / "pcb/light-ring.epcb2", f'"text":"LIGHT RING {VERSION}"')
    label(PCB / "sch/light-ring/light-ring.esch2", f'Ø74 mm     /     {VERSION}"')
    label(HW / "release" / (NAME + "-process.txt"), f"LIGHT RING {VERSION}")
    verification = HW / "verification"
    board = data(verification / "independent-d/result.json")
    check(
        board["project_name"] == NAME and len(board["project_sha256"]) == 22,
        "EDA audit",
    )
    for name, digest in board["project_sha256"].items():
        check(sha(PCB / name) == digest, name)
    for report in (board, board["repour"]):
        net = report["copper_connectivity"]
        check(
            report["result"] == "PASS"
            and not net["opens"]
            and not net["shorts"]
            and net["connected_nets"] == 150,
            "fabrication connectivity",
        )
    rules, nets, audit = [
        data(verification / f"{key}.json") for key in ("rules", "netlist", "audit46")
    ]
    check(rules["release"] == nets["release"] == VERSION, "EDA reports")
    check(
        rules["erc"]
        == rules["drc"]
        == rules["airwires"]
        == nets["native_drc_failed_items"]
        == 0
        and nets["strict_erc"]
        and nets["strict_drc"],
        "EDA checks",
    )
    check(audit["release"] == NAME and not audit["self_test"], "native export")
    for name, digest in audit["output_sha256"].items():
        check(sha(HW / name) == digest, name)
    inventory = {
        f"{NAME}-{suffix}"
        for suffix in (
            "BOM.xlsx",
            "CPL.xlsx",
            "Gerber.zip",
            "Stencil.zip",
            "process.txt",
            "Manual_NTC.csv",
        )
    }
    check(
        inventory
        == {p.name for p in (HW / "release").iterdir() if not p.name.startswith(".")},
        "production inventory",
    )
    for f in inventory:
        check("hardware/lceda/release/" + f in files, f)
    pricing = HERE / "electronics/pricing"
    estimate = data(pricing / "budget.json")
    check(
        estimate["version"] == VERSION
        and estimate["materials"]
        == len(rows(pricing / "five.csv"))
        == board["release"]["bom_codes"]
        == 46,
        "same BOM in pricing and production",
    )
    check(
        len(rows(HERE / "electronics/placements.csv"))
        == board["release"]["locations"]
        == 250,
        "placement count",
    )
    for ext in ("xlsx", "pdf"):
        check((pricing / f"{NAME}-cost-5.{ext}").is_file(), ext)
    fw = ROOT / "firmware"
    label(fw / "CMakeLists.txt", f'set(PROJECT_VER "{VERSION}")')
    builds = (fw / ("validation-" + VERSION) / "builds.txt").read_text()
    check(
        re.findall(r"^app_version = (\S+)$", builds, re.M) == [VERSION] * 4,
        "firmware builds",
    )
    cad = data(MECH / "output/checks.json")
    fit = data(MECH / "output/fit.json")
    check(
        cad["mechanical_version"]
        == cad["pcb_version"]
        == fit["version"]
        == fit["board_version"]
        == VERSION.removeprefix("v"),
        "mechanical/PCB mismatch",
    )
    lock = data(MECH / "assembly-D.json")
    check(lock["variant"] == f"{VERSION}-{estimate['assembly']}", "assembly selection")
    check(sha(MECH / "output/checks.json") == lock["cad_checks_sha256"], "CAD")
    check(lock["locked_sources"] == cad["locked_sources"], "assembly inputs")
    for name, digest in lock["locked_sources"].items():
        # The mechanical datum is frozen inside the migration archive. The
        # top-level KiCad prototype has a different history and file digest.
        if name == "hardware/light-ring.kicad_pcb":
            with ZipFile(HW / "baseline/LightRing-v0.6-KiCad.zip") as archive:
                actual = hashlib.sha256(archive.read(Path(name).name)).hexdigest()
        else:
            actual = sha(ROOT / name)
        check(actual == digest, name)
    for name, digest in data(ROOT / f"docs/power-{VERSION}/hardware.json").items():
        check(sha(HW / name) == digest, name)
    model = THERMAL / "reference"
    sim = data(model / "audit.json")
    check(
        sim["scenarios"] == len(rows(model / "summary.csv")) == 60
        and sim["checks"] == len(rows(model / "resolution.csv")) == 30,
        "thermal tables",
    )
    check(
        sum(int(row["paths"]) for row in rows(MECH / "optics/data/summary.csv"))
        == 131328000,
        "optical scenarios",
    )
    for suffix in (
        ".mp4",
        "-short.mp4",
        "-inline.mp4",
        ".zh-CN.srt",
        "-short.zh-CN.srt",
    ):
        check((MOVIE / f"Light-Ring-{VERSION}{suffix}").stat().st_size > 0, suffix)
    for page in (ROOT / "README.md", HERE / "site/index.html"):
        other = set(re.findall(r"v\d+\.\d+\.\d+", page.read_text())) - {VERSION}
        check(not other, f"Unexpected active version in {page}: {other}")
    print(
        f"{VERSION} | {len(files)} hardware files, 46 materials, 250 placements, "
        "4 firmware builds, CAD, simulations and media matched."
    )


def pages(web):
    """Verify public artifacts against checked inputs even if a ZIP was renamed."""
    current = manifest(web, web / f"checksums-{VERSION}.txt")
    for path in (
        "index.html",
        f"{VERSION}/index.html",
        f"{VERSION}/optics/bench.html",
        f"thermal/{VERSION}/index.html",
    ):
        check(path in current, path)
        label(web / path)
    for kind, source, prefix, count in (
        ("EDA", PCB, NAME + "/", 22),
        ("production", HW / "release", "", 6),
    ):
        name = f"files/{NAME}-{kind}.zip"
        check(name in current, name)
        with ZipFile(web / name) as archive:
            if prefix:
                eda = data(HW / "verification/independent-d/result.json")[
                    "project_sha256"
                ]
                expected = {prefix + n for n in eda}
            else:
                expected = {
                    p.name for p in source.iterdir() if not p.name.startswith(".")
                }
            check(
                len(archive.namelist()) == count
                and set(archive.namelist()) == expected,
                name,
            )
            for member in archive.namelist():
                raw = (source / member.removeprefix(prefix)).read_bytes()
                check(raw == archive.read(member), member)
                if kind == "production":
                    link = "electronics/release/" + member
                    check(link in current and raw == (web / link).read_bytes(), link)
    for link, src in {
        "index.html": HERE / "site/index.html",
        f"{VERSION}/index.html": MECH / "preview/assembly.html",
        f"{VERSION}/inspection.pdf": MECH / "inspection.pdf",
        f"thermal/{VERSION}/reference/histories.zip": THERMAL
        / "reference/histories.zip",
        f"media/promo-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}.mp4",
        f"media/lite-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}-inline.mp4",
        f"media/short-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}-short.mp4",
        "electronics/pricing/budget.json": HERE / "electronics/pricing/budget.json",
    }.items():
        check(link in current and sha(web / link) == sha(src), link)
    print(
        f"Pages | {len(current)} payloads matched. Both hardware packages match their sources."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path, help="optional generated Pages root")
    args = parser.parse_args()
    sources()
    if args.pages:
        pages(args.pages.resolve())
