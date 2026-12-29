"""Recreate the audited five-board workbook from its public historical template."""

import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile

from openpyxl import load_workbook
import pypdf
import pypdfium2

ROOT = Path(__file__).resolve().parents[3]
PRICING = Path("docs/industrial-design/electronics/pricing")
TEMPLATE = "91903d29c935c01b2aaec92f1a8cf1cb72505fe3"
DIGEST = "720c5c8cb251acf713b99481a578ee272b2a2aff3c21abd81801cca0288a331f"
NAME = "LightRing-v0.6.10-cost-5"
CHANGES = (
    (
        "LIGHT RING     /     v0.6.2  ·  D     五块主板成本",
        "LIGHT RING     /     v0.6.10     五块主板成本",
        1,
    ),
    (
        "Light Ring     /     v0.6.2  ·  D     /     2026.12.29",
        "Light Ring     /     v0.6.10     /     2026.12.29",
        8,
    ),
    ("较 D 多付", "较新版多付", 1),
    ("D 节省率", "新版节省率", 1),
    ("装配 D", "v0.6.10", 1),
    (
        "本表供本地预算复算。不要将成本表当作机贴 BOM 上传。实际制造需使用正式 Main_BOM.xlsx、Main_CPL.xlsx 和对应生产 Gerber 文件。",
        "本表仅供预算。贴装使用 LightRing-v0.6.10-BOM.xlsx 和 LightRing-v0.6.10-CPL.xlsx，制板使用 LightRing-v0.6.10-Gerber.zip。",
        1,
    ),
    (
        "https://github.com/vegure/light-ring/blob/eda/lceda-v0.6.2-d/",
        "https://github.com/vegure/light-ring/blob/main/",
        22,
    ),
    ("Manual_NTC.csv", "LightRing-v0.6.10-Manual_NTC.csv", 3),
)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def encode(s):
    return s.encode("ascii", errors="xmlcharrefreplace")


def migrate(book):
    ref = TEMPLATE + ":" + (PRICING / "LightRing-v0.6.2-D-cost-5.xlsx").as_posix()
    data = subprocess.check_output(["git", "-C", ROOT, "show", ref])
    require(hashlib.sha256(data).hexdigest() == DIGEST, "historic workbook")
    counts = [0] * len(CHANGES)
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(book, "x") as out:
        for info in src.infolist():
            body = src.read(info)
            if info.filename == "docProps/core.xml":
                body = body.replace(
                    "Light Ring  v0.6.2  ·  D 方案五块 PCBA 预算".encode(),
                    "Light Ring  v0.6.10  ·  五块 PCBA 预算".encode(),
                )
                body = re.sub(
                    rb"(<dcterms:modified[^>]+>)[^<]+", lambda m: m[1] + b"2026-12-29T07:04:39Z", body
                )
            else:
                for i, (before, after, _) in enumerate(CHANGES):
                    counts[i] += body.count(encode(before))
                    body = body.replace(encode(before), encode(after))
            require(b"v0.6.2" not in body, info.filename)
            out.writestr(info, body)
    require(counts == [v for _, _, v in CHANGES], "template fields")
    with zipfile.ZipFile(book) as a, zipfile.ZipFile(ROOT / PRICING / book.name) as b:
        require(sorted(a.namelist()) == sorted(b.namelist()), "xlsx parts")
        for member in a.namelist():
            require(a.read(member) == b.read(member), member)


def workbook(book, recalculated, budget):
    wb = load_workbook(book)
    previous = load_workbook(book, data_only=True)
    actual = load_workbook(recalculated, data_only=True)
    require(len(wb.sheetnames) == 8 and wb.sheetnames == actual.sheetnames, "worksheets")
    formulas, links = 0, 0
    for sheet in wb:
        for row in sheet:
            for c in row:
                if c.hyperlink:
                    links += 1
                fresh = actual[sheet.title][c.coordinate]
                require(c.data_type != "e" and fresh.data_type != "e", f"{sheet.title} {c.coordinate}")
                if c.data_type == "f":
                    formulas += 1
                    expected = previous[sheet.title][c.coordinate].value
                    same = fresh.value == expected
                    if isinstance(expected, (int, float)) and isinstance(fresh.value, (int, float)):
                        same = math.isclose(expected, fresh.value, rel_tol=1e-9, abs_tol=1e-9)
                    require(same and expected is not None, f"recalculation {sheet.title} {c.coordinate}")
    require(formulas == 625 and links == 310, "unexpected formula or link count")
    for cell, value in (
        ("B8", budget["pcb"]),
        ("B9", budget["plan"]["total_CNY"]),
        ("B10", budget["smt_exact"]),
        ("B12", budget["plan"]["PCBA_exact_CNY"]),
        ("B15", budget["probes_separate_CNY"]),
    ):
        require(math.isclose(actual.worksheets[0][cell].value, float(value), abs_tol=1e-8), cell)
    return {"formulas": formulas, "links": links, "sheets": len(wb.sheetnames)}


def check_pages(path):
    reader = pypdf.PdfReader(path)
    pages = pypdfium2.PdfDocument(path)
    require(len(reader.pages) == len(pages) == 12, "budget pagination")
    result = []
    for n, page in enumerate(reader.pages):
        text = re.sub(
            r"\s+", "", unicodedata.normalize("NFKC", page.extract_text(extraction_mode="layout"))
        )
        require("v0.6.10" in text and "###" not in text and "#REF!" not in text, f"sheet {n + 1}")
        pixels = pages[n].render(scale=1).to_pil().convert("L")
        require(pixels.getextrema()[0] < 100, f"empty page {n + 1}")
        result.append((text, len(page.get("/Annots", []))))
    pages.close()
    return result


def build(folder, budget):
    folder.mkdir(parents=True)
    book = folder / (NAME + ".xlsx")
    migrate(book)
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    binary = os.getenv("SOFFICE") or (str(mac) if mac.is_file() else shutil.which("soffice"))
    require(binary, "LibreOffice 26.2.4.2 needed for the workbook and its Chinese PDF")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        profile = (Path(tmp) / "profile").as_uri()
        for target, where in (("xlsx", tmp), ("pdf:calc_pdf_Export", folder)):
            subprocess.run(
                [
                    binary,
                    "-env:UserInstallation=" + profile,
                    "--headless",
                    "--norestore",
                    "--convert-to",
                    target,
                    "--outdir",
                    where,
                    book,
                ],
                cwd=tmp,
                check=True,
                timeout=180,
            )
        result = workbook(book, Path(tmp) / book.name, budget)
    generated = book.with_suffix(".pdf")
    require(
        check_pages(generated) == check_pages(ROOT / PRICING / generated.name), "PDF page text or links"
    )
    result.update(pdf_pages=12, template=TEMPLATE)
    return result


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]).resolve()
    require(not target.is_relative_to(ROOT), "use an external output directory")
    print(build(target, json.loads((ROOT / PRICING / "budget.json").read_bytes())))
