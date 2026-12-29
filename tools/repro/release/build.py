"""Rebuild public downloads in isolation, then reopen and verify their contents."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import pricing

ROOT = Path(__file__).resolve().parents[3]
VER = "v0.6.10"
NAME = "LightRing-" + VER
HW = ROOT / "hardware/lceda"
ME = ROOT / "enclosure/product" / VER
DESIGN = ROOT / "docs/industrial-design"
ELEC = DESIGN / "electronics"
TH = Path("docs/thermal-assembly-" + VER)


def require(test, message):
    if not test:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def py(file, *args, cwd=ROOT):
    print(f"Running {file.name}", flush=True)
    subprocess.run([sys.executable, "-B", file, *args], cwd=cwd, check=True, timeout=1800)


def equal(a, b):
    require(sha(a) == sha(b), f"Difference in {a.name}")


def module_costs():
    spec = importlib.util.spec_from_file_location("calculate", ELEC / "pricing/calculate.py")
    costs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(costs)
    return costs.build()


def rebuild_reports(out, model, board):
    parts = out / "electronics"
    py(ELEC / "build_bom.py", HW, "--out", parts)
    for name in ("bom.md", "bom.csv", "placements.csv"):
        equal(parts / name, ELEC / name)
    for file in (HW / "release").iterdir():
        if file.is_file():
            equal(file, board / "release" / file.name)
    for f in ("placements.csv", "sourcing.csv", "via-clearance.csv"):
        equal(HW / "verification" / f, board / "verification" / f)
    for name, data in module_costs().items():
        (parts / name).write_bytes(data)
        equal(parts / name, ELEC / "pricing" / name)
    result = pricing.build(parts / "pricing", json.loads((parts / "budget.json").read_bytes()))
    # The original figure command writes beside its own module. Stage only
    # its scripts and the two solver outputs it uses to draw this figure.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        folder = work / "docs/industrial-design/site"
        folder.mkdir(parents=True)
        (folder.parent / "images").mkdir()
        for name in ("build.py", "figure.py"):
            shutil.copyfile(DESIGN / "site" / name, folder / name)
        (work / TH / "reference").mkdir(parents=True)
        for name in ("summary.csv", "histories.zip"):
            src = model / "reference" / name
            shutil.copyfile(src, work / TH / "reference" / name)
        py(folder / "figure.py", cwd=work)
        figure = "thermal-v0.6.10.svg"
        shutil.copyfile(folder.parent / "images" / figure, out / figure)
        equal(out / figure, DESIGN / "images" / figure)
    return result


def verify_zip(path):
    with ZipFile(path) as z:
        names = set(z.namelist())
        require(z.testzip() is None and len(names) == len(z.namelist()), path.name)
        require(
            not any(Path(k).is_absolute() or ".." in Path(k).parts or "\\" in k for k in names),
            "unsafe archive path",
        )
        if "SHA256SUMS" in names:
            rows = z.read("SHA256SUMS").decode().splitlines()
            entries = [line.split("  ", 1) for line in rows]
            require(
                {name for value, name in entries} == names - {"SHA256SUMS"}
                and len(rows) == len(names) - 1,
                path.name,
            )
            for value, name in entries:
                require(hashlib.sha256(z.read(name)).hexdigest() == value, name)
        return len(names)


def offline(kits, work):
    with ZipFile(kits / (NAME + ".zip")) as z:
        z.extractall(work)  # Internal package already checked for path traversal.
    product = work / "enclosure/product" / VER
    thermal = work / TH
    py(product / "release.py", cwd=work)
    py(
        product / "viewer/check_preview.py",
        work / "assembly-mesh/scene",
        product / "preview/assembly.html",
        "--fixtures",
        work / "assembly-mesh/fixtures",
        cwd=work,
    )
    for script, check in (
        ("prepare", True),
        ("geometry_check", False),
        ("control", False),
        ("probe_error", True),
        ("verify", False),
        ("report", True),
        ("results", True),
    ):
        py(thermal / (script + ".py"), *(["--check"] if check else []), cwd=thermal)


def package(out, cad, model, board, firmware):
    wb = rebuild_reports(out, model, board)
    py(ME / "production/verify.py")
    kits, web = out / "kits", out / "pages"
    # The issued STEP metadata, drawings and PDFs are frozen references.
    # CAD equivalence and report checks are separate from packaging.
    py(ME / "release.py", "--scene", cad / "scene", "--fixtures", cad / "fixtures", "--target", kits)
    py(DESIGN / "site/build.py", web, kits)
    py(DESIGN / "check_release.py", "--pages", web)
    rows = (web / ("checksums-" + VER + ".txt")).read_text().splitlines()
    for line in rows:
        checksum, file = line.split(maxsplit=1)
        require(sha(web / file) == checksum, file)
    names = {}
    for suffix in ("EDA", "Fitting", "Optics", "SLA", "STEP", "production"):
        key = f"{NAME}-{suffix}.zip"
        names[key] = web / "files" / key
    for suffix in ("3D.html", "inspection.pdf"):
        key = NAME + "-" + suffix
        names[key] = kits / key
    for suffix in ("cost-5.xlsx", "cost-5.pdf"):
        key = NAME + "-" + suffix
        names[key] = web / "electronics/pricing" / key
    names[NAME + "-Schematic.pdf"] = web / "electronics" / (NAME + "-Schematic.pdf")
    names[NAME + "-models.zip"] = kits / (NAME + ".zip")
    names[NAME + "-firmware-stock.zip"] = firmware / (NAME + "-firmware-stock.zip")
    require(len(names) == 13, "incomplete package list")
    digests, members = {}, {}
    for name, path in names.items():
        if path.suffix == ".zip":
            members[name] = verify_zip(path)
        digests[name] = sha(path)
    with ZipFile(names[NAME + "-production.zip"]) as z:
        require(len(z.namelist()) == 6, "production package")
        for key in z.namelist():
            require(z.read(key) == (board / "release" / key).read_bytes(), key)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        offline(kits, Path(tmp))
    scratch = out / "downloads"
    scratch.mkdir()
    for name, path in sorted(names.items()):
        shutil.copyfile(path, scratch / name)
        equal(scratch / name, path)
    return {
        "files": digests,
        "archive_members": members,
        "pages_files": len(rows),
        "workbook": wb,
        "status": "PASS",
        "version": VER,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for target in ("out", "cad", "thermal", "manufacturing", "firmware"):
        p.add_argument("--" + target, type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    require(not out.is_relative_to(ROOT) and __debug__, "Keep asserts, build outside checkout")
    out.mkdir(parents=True)
    result = package(
        out,
        a.cad.resolve(),
        a.thermal.resolve() / "model" / TH,
        a.manufacturing.resolve(),
        a.firmware.resolve(),
    )
    (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"Verified {len(result['files'])} release assets")


if __name__ == "__main__":
    main()
