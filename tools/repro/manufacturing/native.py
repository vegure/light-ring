"""Review-only EDA exports. Only selected tabular fields and CAM edits are public."""
import csv
import difflib
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import openpyxl


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def csv_bytes(rows, bom=False):
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue().encode("utf-8-sig" if bom else "utf-8")


BOM = ("Quantity", "Designator", "Name", "Value", "Footprint", "Manufacturer",
       "Manufacturer Part", "LCSC", "Add into BOM")
CPL = ("Designator", "Footprint", "Mid X", "Mid Y", "Ref X", "Ref Y", "Pins",
       "Layer", "Rotation", "SMD", "Comment", "Value")
TABLES = {
    "pcb-bom": (BOM, 250),
    "sch-bom": (BOM + ("Convert to PCB",), 251),
    "all-cpl": (CPL, 290),
}
EXPORTS = [f"raw/{stem}.xlsx" for stem in TABLES] + [
    "raw/all-gerber.zip", "reflow/repoured.zip",
]
PTH = "Drill_PTH_Through.DRL"
VIA = "Drill_PTH_Through_Via.DRL"
SILK = "Gerber_BottomSilkscreenLayer.GBO"


def check_table(stem, data):
    fields, count = TABLES[stem]
    header, *rows = csv.reader(io.StringIO(data.decode("ascii")), strict=True)
    require(tuple(header) == fields and len(rows) == count, f"export schema: {stem}")
    ref = header.index("Designator")
    seen = set()
    for row in rows:
        require(len(row) == len(fields), f"wrong column count: {stem}")
        require(re.fullmatch(r"[A-Z]+[0-9]+", row[ref]) and row[ref] not in seen,
                f"invalid or duplicate designator: {stem}")
        seen.add(row[ref])
        for value in row:
            require(re.fullmatch(r"[\w :%+,\-./]{0,64}", value, re.ASCII) and
                    not value.startswith("/") and not re.search(r"/(?:Users|home|tmp|var|private)/", value) and
                    not any(part in value for part in ("//", "..", ":/")),
                    f"unexpected characters or path: {stem}")
            if value.startswith(("+", "-")):
                require(value == "+3V3" or re.fullmatch(r"-\d+(?:\.\d+)?(?:mm)?", value),
                        f"unexpected signed value: {stem}")
    return [dict(zip(header, row, strict=True)) for row in rows]


def project_table(stem, path):
    """Build a new CSV. Never serialize the workbook, hyperlinks or its properties."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        require(len(wb.sheetnames) == 1, f"unexpected worksheets: {stem}")
        it = iter(wb.active.values)
        header = next(it)
        fields, _ = TABLES[stem]
        require(all(header.count(k) == 1 for k in fields), f"missing/duplicate fields: {stem}")
        indices = [header.index(k) for k in fields]
        rows = [[row[i] for i in indices] for row in it if any(row)]
    finally:
        wb.close()
    data = csv_bytes([fields, *rows])
    check_table(stem, data)
    return data


def members(path, names=None):
    """Return named byte streams without extracting any archive to disk."""
    result = {}
    with zipfile.ZipFile(path) as src:
        for item in src.infolist():
            name = Path(item.filename).name
            if item.is_dir() or (names is not None and name not in names):
                continue
            require(name not in result and item.file_size <= 16_000_000, "ambiguous CAM archive")
            result[name] = src.read(item)
    if names is not None:
        require(result.keys() == set(names), "missing CAM layers")
    return result


def write_cam(path, files):
    """Temporary archive only. The original *unfiltered* paste must not be released."""
    with zipfile.ZipFile(path, "w") as dst:
        for name, data in files.items():
            dst.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)


STAMP = r"v4\.1\.140, 2026-12-29 \d\d:\d\d:\d\d"
COMMAND = re.compile(
    rf"(?:G04 EasyEDA Pro {STAMP}\*|;EasyEDA Pro Client {STAMP}"
    r"|%ADD\d+(?:C|Rect|RoundRect),[\dX.\-]+\*%|G54D\d+\*|G3[67]\*"
    r"|G01X-?\d+Y-?\d+D0[123]\*|G02X-?\d+Y-?\d+I-?\d+J-?\d+D01\*)",
    re.ASCII,
)


def edits(previous, receipt):
    """Compute reviewable line edits, excluding names, paths and auxiliary reports."""
    result = {}
    for name, data in previous.items():
        before = data.decode("ascii").splitlines()
        after = receipt[name].decode("ascii").splitlines()
        # Repeated drawing commands are deliberately treated as non-anchor tokens.
        ops = difflib.SequenceMatcher(None, before, after).get_opcodes()
        result[name] = [[i, j, after[k:m]] for op, i, j, k, m in ops if op != "equal"]
    require(replay(previous, result) == {k: receipt[k] for k in previous}, "CAM edits mismatch")
    return result


def replay(previous, changes):
    require(len(previous) == 13 and previous.keys() == changes.keys(), "CAM layer set differs")
    result = {}
    for name, data in previous.items():
        before = data.decode("ascii").splitlines()
        after = []
        cursor = 0
        for start, stop, inserted in changes[name]:
            require(cursor <= start <= stop <= len(before), f"invalid edit span: {name}")
            require(all(COMMAND.fullmatch(x) for x in inserted), f"non-approved CAM syntax: {name}")
            after.extend(before[cursor:start])
            after.extend(inserted)
            cursor = stop
        after.extend(before[cursor:])
        if data.endswith(b"\n"):
            after.append("")
        result[name] = "\n".join(after).encode("ascii")
    return result


def via_layer(cam):
    # Recover the separate duplicate via drill file from tool 01 for process46's check.
    plated = cam[PTH].splitlines()
    require(plated[1] == b";Layer: PTH_Through" and plated[7] == b"T01C0.30000" and
            plated[9] == b"T02C0.60000", "unexpected drill file")
    plated[1] = b";Layer: PTH_Through_Via"
    return b"\n".join(plated[:8] + plated[10:plated.index(b"T02")] + [b"M30"])


def receipts(reference, fixtures, originals, scratch, lock):
    """Validate and select raw inputs. Private mode passes all five originals through."""
    if originals:
        for rel in EXPORTS:
            require(sha((originals / rel).read_bytes()) == lock["originals"][rel],
                    f"not the archived native file: {rel}")
    inputs, tables = {}, {}
    for stem in TABLES:
        path = fixtures / f"{stem}.review.csv"
        data = path.read_bytes()
        tables[stem] = check_table(stem, data)
        if originals:
            path = originals / "raw" / f"{stem}.xlsx"
            require(project_table(stem, path) == data, f"native table differs: {stem}")
        inputs[stem] = path
    previous = reference
    patches = json.loads((fixtures / "cam-edits.json").read_text("utf-8"))
    for kind, rel in zip(("raw", "repour"), EXPORTS[-2:], strict=True):
        previous = replay(previous, patches[kind])
        payload = {**previous, VIA: via_layer(previous)}
        require({k: sha(v) for k, v in payload.items()} == lock["layers"][kind],
                f"{kind} native layer digest differs")
        if originals:
            path = originals / rel
            require(members(path, payload) == payload, f"native CAM receipt differs: {kind}")
        else:
            path = scratch / f"{kind}.review-only.zip"
            write_cam(path, payload)
        inputs[kind] = path
    return inputs, tables
