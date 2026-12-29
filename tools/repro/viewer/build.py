"""Render the assembly, inspect the real mesh and exercise the local viewer offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
ME = Path("enclosure/product/v0.6.10")
THERMAL = Path("docs/thermal-assembly-v0.6.10")
SOURCE = ROOT / ME
VIEWER = SOURCE / "viewer"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=1200):
    print("Running", Path(args[0]).name, Path(args[1]).name, flush=True)
    subprocess.run([str(v) for v in args], check=True, timeout=timeout)


def compile_studio(folder, flags):
    # The repository's shared renderer only knows a fixed table. The product
    # renderer defines the 47 actual materials at runtime. Adapt the loader
    # in the private build tree and leave both original sources intact.
    legacy = SOURCE.parent / "render.cpp"
    require(
        hashlib.sha256(legacy.read_bytes()).hexdigest()
        == "16a6e9fcf826980290df0096eca88188fd597c0f1edde5b214975b0e8115bf8a",
        "renderer API",
    )
    text, sep, _ = legacy.read_text().partition("int main(int argc, char **argv)")
    lookup = "const auto &m = materials[id];"
    require(sep and text.count(lookup) == 1, "material mapping")
    text = text.replace(
        "vector<Facet> facets;", "vector<Material> scene;\nbool audio;\nvector<Facet> facets;"
    )
    text = text.replace(lookup, "const auto &m = scene.at(id);")
    (folder / "render.cpp").write_text(text)
    (folder / "product").mkdir()
    source = folder / "product/studio.cpp"
    shutil.copyfile(SOURCE / "studio.cpp", source)
    executable = folder / "studio"
    run(os.getenv("CXX", "c++"), "-O3", "-std=c++17", source, *flags, "-pthread", "-o", executable)
    return executable


def preview(scene, fixtures, dest):
    dest.mkdir()
    html = dest / "assembly.html"
    run(sys.executable, VIEWER / "build_viewer.py", scene, html, "--fixtures", fixtures, "--plain")
    run(sys.executable, VIEWER / "check_preview.py", scene, html, "--fixtures", fixtures)
    require(
        html.read_bytes() == (SOURCE / "preview/assembly.html").read_bytes(), "offline viewer mismatch"
    )
    run("node", VIEWER / "check_ui.cjs", html)
    run("node", VIEWER / "overview.cjs", html, dest / "overview.png")
    flags = shlex.split(
        subprocess.check_output(["pkg-config", "--cflags", "--libs", "cairo"], text=True)
    )
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        studio = compile_studio(Path(tmp), flags)
        for mode in ("assembled", "base", "inside", "stack"):
            image = "exploded" if mode == "stack" else mode
            run(studio, scene, mode, 1440, 20, dest / f"{image}.png", timeout=1800)
    # Browser font rasterization and Cairo can change pixel rounding.
    rms = {}
    for png in sorted((SOURCE / "preview").glob("*.png")):
        with Image.open(png) as a, Image.open(dest / png.name) as b:
            require(a.size == b.size, png.name)
            delta = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
            rms[png.name] = round(max(ImageStat.Stat(delta).rms), 5)
            require(rms[png.name] < (8 if png.name == "overview.png" else 2), png.name)
    require(len(rms) == 5, "missing assembly previews")
    return {"html_sha256": hashlib.sha256(html.read_bytes()).hexdigest(), "image_rms_8bit": rms}


def document(pdf):
    data = pdf.read_bytes()
    require(
        all(key not in data for key in (b"file:", b"/Users/", b"/private/tmp/", b"/home/")),
        "PDF contains a workstation path",
    )
    reader = PdfReader(pdf)
    require(len(reader.pages) == 6, "six sheets required")
    text = []
    for page in reader.pages:
        normalized = re.sub(r"\s+", "", unicodedata.normalize("NFKC", page.extract_text()))
        require("v0.6.10" in normalized and len(normalized) > 400, "sheet content")
        for annot in page.get("/Annots", []):
            uri = annot.get_object().get("/A", {}).get("/URI", "")
            require(not uri or uri.startswith("https://"), "unexpected PDF action")
        text.append(normalized)
    return text


def inspect(out, cad, thermal):
    # inspection.cjs writes next to itself. Mirror its minimal input tree outside the checkout.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        folder = stage / ME
        (folder / "output").mkdir(parents=True)
        th = stage / THERMAL
        (th / "reference").mkdir(parents=True)
        shutil.copyfile(SOURCE / "inspection.cjs", folder / "inspection.cjs")
        for name in ("index.html", "reference/audit.json"):
            shutil.copyfile(thermal / name, th / name)
        for name in ("checks", "fit", "motion", "edge-check"):
            key = "output/" + name + ".json"
            shutil.copyfile(cad / key, folder / key)
        shutil.copytree(out / "preview", folder / "preview")
        run("node", folder / "inspection.cjs", stage / "proof")
        fresh = document(folder / "inspection.pdf")
        require(fresh == document(SOURCE / "inspection.pdf"), "sheet text changed")
        shutil.copyfile(folder / "inspection.pdf", out / "inspection.pdf")
        return len(fresh)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--thermal", type=Path, default=ROOT / THERMAL)
    args = parser.parse_args()
    out = args.out.resolve()
    cad = args.cad.resolve()
    require(__debug__ and not out.is_relative_to(ROOT), "keep asserts, build outside checkout")
    out.mkdir(parents=True)
    result = preview(cad / "scene", cad / "fixtures", out / "preview")
    result["sheets"] = inspect(out, cad, args.thermal.resolve())
    run("node", SOURCE / "check_home.cjs")
    run("node", SOURCE / "check_gauges.cjs")
    result.update(version="v0.6.10", status="PASS")
    (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
