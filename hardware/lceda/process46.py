#!/usr/bin/env python3
"""Rebuild Light Ring D assembly tables from a native EDA export. No network or EDA access.
Input files are read-only. Outputs require a new destination folder. Use --self-test for an isolated
in-memory mapping test. A test cannot produce release/ or verification/ files.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import importlib.util
import io
import json
import math
import re
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from copy import copy
from decimal import Decimal as Dec
from pathlib import Path

import openpyxl as xl
from openpyxl.utils import get_column_letter

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PROJECT = "LightRing-v0.6.10"
BARE = {
    f"{p}{i}" for p, start, last in [("TP", 1, 12), ("H", 1, 4), ("J", 2, 16)] for i in range(start, last + 1)
}
DNP = set("C5 C25 C30 C31 D2 Q4 R5 U10 U11".split())
OFF = BARE | DNP
SPEC = {
    "C7468291": (
        "FOJAN",
        "FRP0402F1003TS",
        "100k",
        "R6 R7 R8 R9 R12 R14 R19 R25 R26 R29 R30 R38 R39 R40 R41 R47 R51",
    ),
    "C7468283": ("FOJAN", "FRP0402F1000TS", "100", "R10 R20 R31 R32 R33 R34 R35"),
    "C7468310": ("FOJAN", "FRP0402F1001TS", "1k", "R11"),
    "C7468294": ("FOJAN", "FRP0402F1002TS", "10k", "R13 R21 R28 R44 R53"),
    "C56267418": ("FOJAN", "FRP0402F1503TS", "150k", "R42"),
    "C2076822": ("Panasonic", "ERJ2RKF2493X", "249k", "R24 R27"),
}
MOD = {
    ref: (code, mfr, mpn, val)
    for code, (mfr, mpn, val, rr) in SPEC.items()
    for ref in rr.split()
    if ref != "R27"
}
BOM = ("Comment", "Designator", "Footprint", "编号")
CPL = ("Designator", "Mid X", "Mid Y", "Layer", "Rotation")


def must(ok, msg):
    if not ok:
        raise ValueError(msg)


def unique(d, k, v):
    must(k not in d, f"duplicate entry {k!r}")
    d[k] = v


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def key(r):
    m = re.fullmatch(r"([A-Z]+)(\d+)", r)
    must(m, f"invalid ref {r!r}")
    return m[1], int(m[2])


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p, rows):
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def module(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def clean(v):
    return str(v or "").strip().lstrip("\ufeff") if v != 0 else "0"


def normalized(v):
    return re.sub(r"[\s_#./:()（）\-]+", "", clean(v).casefold())


def num(v):
    v = clean(v).casefold().replace("°", "").replace(" ", "")
    mult = 0.0254 if v.endswith("mil") else 1.0
    x = float(re.sub(r"(?:mil|mm|毫米|deg|度)$", "", v)) * mult
    must(math.isfinite(x), "non-finite numeric input")
    return x


def tidy(v):
    return format(v, ".6f").rstrip("0").rstrip(".") if v else "0"


def where(c):
    return tuple(float(c[k]) * 0.0254 for k in ("x", "y"))


def rot(c):
    a = float(c["angle"]) % 360
    return a if a <= 180 else a - 360


def side(c):
    return {1: "Top", 2: "Bottom"}[c["layerId"]]


def normside(v):
    v = normalized(v)
    return {
        "top": "Top",
        "toplayer": "Top",
        "t": "Top",
        "顶层": "Top",
        "正面": "Top",
        "bottom": "Bottom",
        "bottomlayer": "Bottom",
        "bot": "Bottom",
        "b": "Bottom",
        "底层": "Bottom",
        "背面": "Bottom",
    }[v]


def match_name(s):
    return re.sub(r"[\sΩω]", "", s).casefold().removesuffix("±1%").removesuffix("1%")


def pp(p):
    return next((p / "pcb").glob("*.epcb2"))


def board_read(proj, qc):
    d = qc.load(pp(proj))
    (brd,) = d["PCB"].values()
    attrs = {}
    for k, c in brd["COMPONENT"].items():
        a = brd["attrs"][k]
        r = a["Designator"]
        unique(attrs, r, (c, a))
    return d, attrs


def source(proj, baseline, qc, simulate, log):
    # The native hierarchy must still be traceable to every pre-existing numbered pad.
    nets, pc = qc.expected(baseline / "baseline/pins.csv")
    sch = qc.schematic(proj, {**nets, **qc.RT})
    qc.pcb(proj, dict(sch), nets, pc)
    d, items = board_read(proj, qc)
    d0, old = board_read(baseline / PROJECT, qc)
    must(set(items) == set(old) and len(items) == 290, "source reference set mismatch")
    log["source"] = {
        "pcb_positions": len(items),
        "pcb_pins": len(nets),
        "schematic_pins": len(nets) + len(qc.RT),
        "source_components": len(sch),
        "nc": sum(not v for v in nets.values()),
        "numbered_pads": sum(pc.values()),
    }
    if simulate:
        for ref, (code, mfr, mpn, val) in MOD.items():
            for a in (items[ref][1], sch[ref][1]):
                a.update({"LCSC": code, "Manufacturer": mfr, "Manufacturer Part": mpn})
                if ref in ("R24", "R25"):
                    a["Name"] = a["Value"] = val + " 1%"
    active = set()
    changed = set()
    for ref, (c, a) in items.items():
        c0, b = old[ref]
        sa = sch[ref][1]
        must(
            c["layerId"] == c0["layerId"]
            and abs(rot(c) - rot(c0)) < 1e-6
            and math.dist(where(c), where(c0)) < 1e-6,
            f"{ref} placement differs",
        )
        must(c["attrs"]["Unique ID"] == c0["attrs"]["Unique ID"], f"{ref} unique id differs")
        for f in (
            "Name",
            "Value",
            "Manufacturer",
            "Manufacturer Part",
            "TDK Catalog",
            "LCSC",
            "DNP",
            "Add into BOM",
            "Footprint",
        ):
            must(a.get(f) == sa.get(f), f"{ref} source mismatch {f}")
        for f in ("Footprint", "DNP", "Add into BOM", "TDK Catalog"):
            must(a.get(f) == b.get(f), f"{ref} baseline mismatch {f}")
        fp = d["FOOTPRINT"][a["Footprint"]]
        fp0 = d0["FOOTPRINT"][b["Footprint"]]
        must(fp["PAD"] == fp0["PAD"], f"{ref} footprint pads altered")
        if a.get("DNP") == "yes":
            must(ref in DNP, f"{ref} flagged DNP")
        if a.get("Add into BOM") == "yes" and a.get("DNP") != "yes":
            active.add(ref)
        if ref in MOD:
            code, mfr, mpn, value = MOD[ref]
            must(
                (a.get("LCSC"), a.get("Manufacturer"), a.get("Manufacturer Part")) == (code, mfr, mpn),
                f"{ref} wrong manufacturer / part / LCSC",
            )
            for f in ("Name", "Value"):
                must(match_name(a[f]) == match_name(value), f"{ref} expected {value}, got {a[f]}")
                if ref not in ("R24", "R25"):
                    must(a[f] == b[f], f"{ref} unexpected value change")
        else:
            for f in ("Name", "Value", "Manufacturer", "Manufacturer Part", "LCSC"):
                must(a.get(f) == b.get(f), f"{ref} unexpected change {f}")
        if a.get("LCSC") != b.get("LCSC"):
            changed.add(ref)
    mode = len({old[k][1]["LCSC"] for k in active})
    must(mode in (46, 48), "unexpected production baseline")
    must(
        changed == (set(MOD) if mode == 48 else set()),
        "expected 32 changes vs original, zero vs released D baseline",
    )
    must(active == set(items) - OFF and len(active) == 250, "source fit filters")
    must(Counter(side(items[k][0]) for k in active) == {"Top": 153, "Bottom": 97}, "side count")
    must(
        {k for k in active if items[k][1]["LCSC"] == "C52917434"} == {f"D{i}" for i in range(101, 177)},
        "LED positions",
    )
    must({k for k in active if items[k][1]["Manufacturer"] == "FOJAN"} == set(MOD) - {"R24"}, "FOJAN set")
    log["baseline_parts"] = mode
    log["changed_LCSC"] = sorted(changed, key=key)
    log["omitted"] = {"DNP": sorted(DNP, key=key), "bare": sorted(BARE, key=key)}
    return d, items, {k: a for k, (_, a) in sch.items()}, active


def cells(p):
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        w = xl.load_workbook(p, read_only=True, data_only=True, keep_links=False)
        try:
            return [list(s.values) for s in w.worksheets]
        finally:
            w.close()
    data = p.read_bytes()
    try:
        s = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        s = data.decode("gb18030")
    dialect = csv.Sniffer().sniff(s[:8000], delimiters=",\t;")
    return [list(csv.reader(io.StringIO(s), dialect=dialect))]


aliases = {
    "ref": [
        "Designator",
        "RefDes",
        "Reference",
        "Reference Designator",
        "位号",
        "标识",
        "标识符",
        "元件位号",
        "器件位号",
    ],
    "num": ["Quantity", "Qty", "数量", "个数"],
    "mfr": ["Manufacturer", "制造商", "品牌", "厂商", "厂家"],
    "mpn": [
        "Manufacturer Part",
        "Manufacturer Part Number",
        "MPN",
        "制造商编号",
        "制造商料号",
        "制造商型号",
        "厂商型号",
        "制造商零件编号",
        "制造商零件号",
        "厂家型号",
        "型号",
    ],
    "part": ["LCSC", "LCSC Part", "LCSC Part Number", "立创编号", "立创料号", "嘉立创编号", "立创商城编号"],
    "supplier": ["Supplier Part", "Supplier Part Number", "供应商编号", "供应商料号", "供应商型号"],
    "fp": ["Footprint", "封装", "Package", "封装名称"],
    "value": ["Value", "值", "参数值"],
    "name": ["Name", "名称", "器件名称", "元件名称"],
    "comment": ["Comment", "备注"],
    "mx": ["Mid X", "Mid X(mm)", "中心X", "中心X(mm)", "中点X"],
    "my": ["Mid Y", "Mid Y(mm)", "中心Y", "中心Y(mm)", "中点Y"],
    "rx": ["Ref X", "Ref X(mm)", "参考X", "参考点X", "原点X"],
    "ry": ["Ref Y", "Ref Y(mm)", "参考Y", "参考点Y", "原点Y"],
    "side": ["Layer", "层", "层别", "面别", "Side", "所在层"],
    "deg": ["Rotation", "Rotation(°)", "角度", "旋转", "旋转角度", "Angle"],
    "pins": ["Pins", "引脚数"],
    "bom": ["Add into BOM", "加入BOM", "加入物料清单"],
    "convert": ["Convert to PCB", "转到PCB", "转换到PCB"],
    "smd": ["SMD", "SMD Type", "是否贴片", "贴片", "是否SMD"],
}


def asrecords(p, kind, log):
    candidates = []
    for tab in cells(p):
        for j, h in enumerate(tab[:20]):
            keys = [normalized(v) for v in h]
            cols = {
                k: next((keys.index(normalized(v)) for v in vs if normalized(v) in keys), None)
                for k, vs in aliases.items()
            }
            cols = {k: v for k, v in cols.items() if v is not None}
            if "ref" in cols and (("mx" in cols) == (kind == "cpl")):
                candidates.append((tab, j, cols))
                break
    must(len(candidates) == 1, f"{kind} expected one table, found {len(candidates)}")
    tab, j, cols = candidates[0]
    log["headers"][kind] = [clean(x) for x in tab[j]]
    print(kind, "columns:", log["headers"][kind], flush=True)
    out = []
    for line in tab[j + 1 :]:
        if not any(clean(x) for x in line):
            continue
        row = {k: clean(line[v]) if v < len(line) else "" for k, v in cols.items()}
        must(row["ref"], f"{kind} row without designator {line[:4]}")
        out.append(row)
    return out


def bomcheck(rows, attrs, required, kind, log):
    seen = {}
    filled = Counter()
    for row in rows:
        rr = [x for x in re.split(r"[,，、;\s]+", row["ref"]) if x]
        if row.get("num"):
            must(num(row["num"]) == len(rr), f"{kind} qty mismatch {row['ref']}")
        for r in rr:
            must(r in required, f"{kind} extraneous {r}")
            unique(seen, r, row)
            a = attrs[r]
            for k, f in [
                ("part", "LCSC"),
                ("supplier", "LCSC"),
                ("mpn", "Manufacturer Part"),
                ("mfr", "Manufacturer"),
                ("value", "Value"),
            ]:
                if row.get(k):
                    must(row[k] == a.get(f), f"{kind} {r} {k} {row[k]!r} != {a.get(f)!r}")
                    filled[k] += 1
            if not row.get("mpn") and not row.get("part"):
                candidates = [row.get(z) for z in ("name", "comment", "value") if row.get(z)]
                must(
                    any(v in (a.get("Name"), a.get("Value"), a.get("Manufacturer Part")) for v in candidates),
                    f"{kind} no positive identity check for {r}",
                )
    must(set(seen) == required, f"{kind} missing {sorted(required - set(seen))}")
    log[kind] = {"native_groups": len(rows), "designators": len(seen), "nonblank_checks": dict(filled)}


def native_labels(pcbrows, schrows, coords, d, items, sch, log):
    # These are production records. Never accept the one-line aggregate export as a mapping.
    for label, rows in [("pcb-bom", pcbrows), ("sch-bom", schrows), ("all-cpl", coords)]:
        for row in rows:
            ref = row["ref"]
            must(
                ref in sch and (ref in items or (ref == "RT2" and label == "sch-bom")),
                f"{label}: export a separate line per designator",
            )
            a = sch[ref]
            is_cpl = label == "all-cpl"
            if ref == "RT2":
                expected = "RT2_LeadPair_J6-J7_Manual"
            else:
                fp = d["FOOTPRINT"][items[ref][1]["Footprint"]]
                expected = fp["META"]["META"]["title"]
            must(row.get("fp") == expected, f"{label} footprint mismatch at {ref}")
            for field, tag in [("comment" if is_cpl else "name", "Name"), ("value", "Value")]:
                must(row.get(field) == (a.get(tag) or ""), f"{label} field {field} differs at {ref}")
            if is_cpl:
                must(num(row["pins"]) == len(fp["PAD"]), f"{ref} pins differ")
                if ref not in OFF:
                    must(
                        (row["smd"].casefold() == "yes") == (ref not in ("J1", "U7")),
                        f"{ref} native SMD flag",
                    )
            else:
                must(row["bom"] == "yes" and num(row["num"]) == 1, f"{label} inclusion flag at {ref}")
                if label == "sch-bom":
                    must(row["convert"] == ("no" if ref == "RT2" else "yes"), f"{ref} convert to PCB")
                for field, tag in [("part", "LCSC"), ("mfr", "Manufacturer"), ("mpn", "Manufacturer Part")]:
                    must(row.get(field) == (a.get(tag) or ""), f"{label} field {field} differs at {ref}")
    log["native_labels_verified"] = {"pcb": len(pcbrows), "sch": len(schrows), "cpl": len(coords)}


def cplcheck(rows, items, active, log):
    seen = {}
    dev = {}
    sp = {}
    for row in rows:
        r = row["ref"]
        must(r in items, f"unexpected placement {r}")
        unique(seen, r, row)
        c, a = items[r]
        pt = where(c)
        sd = side(c)
        must(normside(row["side"]) == sd, f"{r} native layer incorrect")
        da = math.remainder(num(row["deg"]) - rot(c), 360)
        must(abs(da) < 0.001, f"{r} rotation differs {row['deg']} vs {rot(c)}")
        xy = (num(row["rx"]), num(row["ry"]))
        mid = (num(row["mx"]), num(row["my"]))
        err = math.dist(pt, xy)
        dmid = math.dist(pt, mid)
        must(err <= 0.0008, f"{r} reference differs by {err} mm")
        if r in active:
            if r in ("J1", "U7"):
                # A mirrored pickup offset has the right length but the wrong direction.
                target_mid = (pt[0], pt[1] + {"J1": 1.513, "U7": -0.3268}[r])
                must(math.dist(mid, target_mid) < 0.001, f"{r} native centroid changed")
                sp[r] = {
                    "exact_mm": pt,
                    "mid_mm": mid,
                    "ref_mm": xy,
                    "delta_mm": round(dmid, 6),
                    "smd": row.get("smd", ""),
                }
            else:
                must(dmid <= 0.0008, f"{r} midpoint differs by {dmid}")
            dev[r] = (err, dmid)
    must(set(seen) == set(items), f"native CPL must include 290 placements, missing {set(items) - set(seen)}")
    log["cpl"] = {
        "raw_rows": len(seen),
        "released_rows": len(dev),
        "max_ref_mm": round(max(e[0] for e in dev.values()), 6),
        "special": sp,
    }
    return dev


def source_paste(proj, d, items, active, log):
    # Active board-side and footprint FILLs are independently enumerated.
    fills = Counter()
    for line in pp(proj).read_text(encoding="utf-8-sig").split("|\n"):
        if not line:
            continue
        h, raw = line.split("||", 1)
        if not raw:
            continue
        typ = json.loads(h)["type"]
        if typ == "DOCHEAD":
            doc = json.loads(raw)
        elif typ == "FILL" and doc["docType"] == "FOOTPRINT" and json.loads(raw).get("layerId") == 7:
            fills[doc["uuid"]] += 1
    counts = {}
    faces = defaultdict(Counter)
    for r, (c, a) in items.items():
        fp = d["FOOTPRINT"][a["Footprint"]]
        n = sum(x["layerId"] == 1 and x.get("topPasteExpansion") != -1000 for x in fp["PAD"].values())
        counts[r] = n + fills[a["Footprint"]]
        faces["active" if r in active else "excluded"][side(c)] += counts[r]
    must(all(not counts[k] for k in BARE), "non-empty bare paste")
    must(all(counts[k] for k in DNP) and sum(counts[k] for k in DNP) == 33, "DNP paste count")
    must(
        faces["active"] == {"Top": 460, "Bottom": 362} and sum(counts.values()) == 855,
        f"paste mismatch {dict(faces)}",
    )
    log["source_paste"] = {"by_side": dict(faces), "omitted": {r: counts[r] for r in sorted(DNP, key=key)}}
    return counts


def gerber_objects(text):
    # Compare flashes by location and actual aperture definition, not transient D-numbers.
    ap = {}
    mode = None
    f = Counter()
    regions = Counter()
    region = None
    must("%FSLAX45Y45*%" in text and "%MOMM*%" in text, "expected EDA mm 4.5 Gerber")
    for x in text.splitlines():
        x = x.strip()
        if not x or x.startswith("G04"):
            continue
        m = re.fullmatch(r"%ADD(\d+)([^*]+)\*%", x)
        if m:
            ap[int(m[1])] = m[2]
            continue
        if x == "G36*":
            region = []
            continue
        if x == "G37*":
            must(region is not None, "unbalanced polygon")
            regions[tuple(region)] += 1
            region = None
            continue
        if region is not None:
            region.append(x)
            continue
        m = re.fullmatch(r"(?:G54)?D(\d+)\*", x)
        if m:
            mode = int(m[1])
            continue
        m = re.fullmatch(r"(?:G01)?X(-?\d+)Y(-?\d+)D03\*", x)
        if m:
            f[(int(m[1]), int(m[2]), ap[mode])] += 1
            continue
        must(not x.endswith(("D01*", "D02*", "D03*")), f"unrecognized flash {x}")
    must(region is None, "unterminated polygon")
    return f, regions


def pad_targets(project, d, items):
    # Assign flashes and custom windows to the board side and exact footprint centers.
    custom = defaultdict(list)
    for ln in pp(project).read_text(encoding="utf-8-sig").split("|\n"):
        if not ln:
            continue
        h, raw = ln.split("||", 1)
        if not raw:
            continue
        typ = json.loads(h)["type"]
        if typ == "DOCHEAD":
            doc = json.loads(raw)
        elif typ == "FILL" and doc["docType"] == "FOOTPRINT":
            v = json.loads(raw)
            if v.get("layerId") != 7:
                continue
            (path,) = v["path"]
            pts = []
            i = 0
            while i < len(path):
                t = path[i]
                if t == "ARC":
                    i += 2
                elif t == "L":
                    i += 1
                else:
                    must(not isinstance(t, str), f"unsupported custom aperture {path}")
                    pts.append((path[i], path[i + 1]))
                    i += 2
            custom[doc["uuid"]].append(pts)
    out = defaultdict(list)
    for ref, (c, a) in items.items():
        fp = a["Footprint"]
        cx, cy = where(c)
        w = math.radians(rot(c))
        co, si = math.cos(w), math.sin(w)
        bottom = side(c) == "Bottom"

        def place(pt):
            x = pt[0] * 0.0254
            y = pt[1] * 0.0254 * (-1 if bottom else 1)
            return (cx + x * co - y * si, cy + x * si + y * co)

        for pad in d["FOOTPRINT"][fp]["PAD"].values():
            if pad["layerId"] != 1 or pad.get("topPasteExpansion") == -1000:
                continue
            out[side(c), "flash"].append((ref, place((pad["centerX"], pad["centerY"]))))
        for path in custom[fp]:
            out[side(c), "fill"].append((ref, center([place(pt) for pt in path])))
    return out


def center(points):
    return tuple((min(dim) + max(dim)) * 0.5 for dim in zip(*points))


def instructions(text):
    # These exports contain explicit coordinate flashes and one region per custom window.
    lines = text.splitlines(keepends=True)
    started = None
    objects = []
    for n, line in enumerate(lines):
        s = line.strip()
        if s == "G36*":
            must(started is None, "nested Gerber polygon")
            started = n
            points = []
            continue
        if s == "G37*":
            must(started is not None and len(points) > 2, "empty Gerber polygon")
            objects.append(("fill", center(points), started, n))
            started = None
            continue
        m = re.search(r"X(-?\d+)Y(-?\d+)", s)
        if m and not s.startswith("%"):
            pt = (int(m[1]) / 1e5, int(m[2]) / 1e5)
            if started is not None:
                points.append(pt)
            elif s.endswith("D03*"):
                objects.append(("flash", pt, n, n))
    must(started is None, "unterminated polygon")
    return lines, objects


def strip_paste(text, face, targets, active, raw=True):
    lines, objects = instructions(text)
    todo = {t: [s for s in targets[face, t] if raw or s[0] in active] for t in ("flash", "fill")}
    counts = Counter()
    skip = set()
    maxerr = 0
    keep = Counter()
    for kind, pt, i, j in objects:
        candidates = todo[kind]
        must(candidates, f"{face} extra {kind} {pt}")
        gap, index = min((math.dist(center_, pt), index) for index, (ref, center_) in enumerate(candidates))
        ref, tar = candidates.pop(index)
        must(gap < 0.0001, f"{face} {kind} unmatched {pt} nearest {ref} {tar} gap={gap} mm")
        maxerr = max(maxerr, gap)
        if ref in active:
            keep[ref] += 1
        else:
            must(raw and ref in DNP, f"unexpected paste {ref}")
            counts[ref] += 1
            skip.update(range(i, j + 1))
    must(not any(todo.values()), f"{face} unaccounted windows {todo}")
    filtered = "".join(s for n, s in enumerate(lines) if n not in skip)
    return filtered, counts, keep, round(maxerr, 8)


def zipread(p):
    data = {}
    with zipfile.ZipFile(p) as z:
        for x in z.infolist():
            if x.is_dir():
                continue
            name = Path(x.filename).name
            unique(data, name, z.read(x))
    return data


def file_body(name, data):
    txt = data.decode("utf-8-sig")
    return [
        s
        for s in txt.splitlines()
        if s.strip() and not s.startswith("G04") and not (name.endswith(".DRL") and s.startswith(";"))
    ]


def canonical(data):
    ap = {}
    used = set()
    body = []
    for x in data:
        m = re.fullmatch(r"%ADD(\d+)([^*]+)\*%", x)
        if m:
            unique(ap, int(m[1]), m[2])
            continue
        m = re.fullmatch(r"(?:G54)?D(\d+)\*", x)
        if m:
            di = int(m[1])
            used.add(di)
            x = "select " + ap[di]
        body.append(x)
    return body, sorted(set(ap) - used)


def duplicate_vias(data, info):
    main = data["Drill_PTH_Through.DRL"].decode("utf8").splitlines()
    via = data["Drill_PTH_Through_Via.DRL"].decode("utf8").splitlines()
    for dr in (main, via):
        must(
            "METRIC,LZ,0000.00000" in dr and "T01C0.30000" in dr and "G90" in dr,
            "unsupported drill units or tool",
        )
        must(dr.count("T01") == 1, "unexpected drill selection")
    src = main[main.index("T01") + 1 : main.index("T02")]
    aux = via[via.index("T01") + 1 : via.index("M30")]
    slots = main[main.index("T02") + 1 : main.index("M30")]
    must(
        src == aux and len(src) == 643 and len(set(src)) == 643,
        "dedicated via file is not identical to first plated drill tool",
    )
    must(len(slots) == 4 and all("G85" in rec for rec in slots), "four J1 slots required")
    info["duplicate_vias_removed"] = len(aux)
    info["J1_plated_slots"] = len(slots)


def steel(args, d, items, active, counts, log):
    targets = pad_targets(args.project, d, items)
    ref = zipread(next((args.baseline / "release").glob("*Gerber.zip")))
    stencil = zipread(next((args.baseline / "release").glob("*Stencil.zip")))
    must(
        len(ref) == 13 and len(stencil) == 3 and all(ref.get(z) == v for z, v in stencil.items()),
        "baseline Gerber/stencil pair",
    )
    info = {}
    log["artwork"] = info
    a = ref if args.self_test else zipread(args.raw_gerber)
    extra = sorted(set(a) - set(ref))
    must(not (set(ref) - set(a)), f"native archive missing {set(ref) - set(a)}")
    allowed = {
        "Drill_PTH_Through_Via.DRL",
        "FlyingProbeTesting.json",
        "Gerber_BottomAssemblyLayer.GBA",
        "Gerber_TopAssemblyLayer.GTA",
        "Gerber_CustomLayer2.GCL",
        "Gerber_CustomLayer5.GCL",
        "Gerber_CustomLayer6.GCL",
        "Gerber_DrillDrawingLayer.GDD",
        "PCB下单必读.txt",
    }
    must(set(extra) <= allowed, f"unreviewed extra files: {set(extra) - allowed}")
    if "Drill_PTH_Through_Via.DRL" in extra:
        duplicate_vias(a, info)
    info["unused_apertures"] = {}
    info["extra_reports_omitted"] = extra
    release = {}
    removed = Counter()
    retained = Counter()
    changes = []
    for name, b0 in ref.items():
        b = a[name]
        if name.endswith((".GTP", ".GBP")):
            face = "Top" if name.endswith("GTP") else "Bottom"
            filtered, c, f, maxerr = strip_paste(
                b.decode("utf-8-sig"), face, targets, active, not args.self_test
            )
            removed.update(c)
            retained.update(f)
            reference = b0.decode("utf-8-sig")

            def macros(body):
                return sorted(x.strip() for x in body.splitlines() if x.startswith("%AM"))

            must(macros(filtered) == macros(reference), f"{face} aperture macros changed")
            must(
                gerber_objects(filtered) == gerber_objects(reference),
                f"{face} paste geometry differs from approved artwork",
            )
            # Ignore comments and unused aperture selection changes only after the object check.
            info[face] = {
                "source": sum(c.values()) + sum(f.values()),
                "retained": sum(f.values()),
                "removed": sum(c.values()),
                "max_center_error_mm": maxerr,
            }
            release[name] = filtered.encode("utf-8")
        else:
            release[name] = b
            x, y = file_body(name, b), file_body(name, b0)
            if not name.endswith(".DRL"):
                x, u1 = canonical(x)
                y, u2 = canonical(y)
                info["unused_apertures"][name] = {"current": u1, "reference": u2}
            if x != y:
                changes.append(name)
    must(retained == Counter({r: counts[r] for r in active}), "reference-level paste assignment differs")
    if not args.self_test:
        must(removed == Counter({r: counts[r] for r in DNP}), "33 omitted windows differ")
    must(not changes, f"manufacturing artwork differs: {changes}")
    info["filtered_refs"] = dict(removed)
    info["preserved_nonpaste"] = len(release) - 2
    info["other_drawings_different"] = changes
    info["paste_pair_verified"] = not args.self_test
    info["released_sha256"] = {n: hashlib.sha256(b).hexdigest() for n, b in release.items()}
    return release, {k: release[k] for k in stencil}


def write_zip(dest, files, stamp):
    with zipfile.ZipFile(dest, "w") as z:
        for n, v in files.items():
            z.writestr(
                zipfile.ZipInfo(n, date_time=stamp.timetuple()[:6]), v, compress_type=zipfile.ZIP_DEFLATED
            )
    must(zipread(dest) == files, f"{dest.name} archive readback")


def old_tables(base):
    src = table(base / "verification/sourcing.csv")
    pl = table(base / "verification/placements.csv")
    orig = {}
    for t in src:
        for r in t["Designator"].split(","):
            unique(orig, r, t)
    pos = {v["Reference"]: v for v in pl}
    must(len(src) in (46, 48) and len(orig) == len(pl) == 250 and set(orig) == set(pos), "baseline tables")
    for f, tag, headers in [("LightRing-v0.6.10-BOM.xlsx", "BOM", BOM), ("LightRing-v0.6.10-CPL.xlsx", "CPL", CPL)]:
        wb = xl.load_workbook(base / "release" / f, read_only=True)
        sh = wb.active
        must(sh.title == tag and len(wb.sheetnames) == 1, f"baseline sheet {f}")
        h, *rows = list(sh.values)
        wb.close()
        must(h == headers, f"baseline headers {h}")
        if tag == "BOM":
            must(
                rows == [(t["MPN"], t["Designator"], t["Package"], t["LCSC"]) for t in src],
                "baseline BOM differs from sourcing",
            )
        else:
            must(
                rows
                == [
                    (v["Reference"], float(v["X_mm"]), float(v["Y_mm"]), v["Side"], float(v["Rotation_deg"]))
                    for v in pl
                ],
                "baseline CPL differs from placements",
            )
    return src, orig, pos


def public_sku(path, code, mpn):
    at, url, text = path.read_text(encoding="utf-8-sig").split("\n", 2)
    must(url == "https://www.jlc-smt.com/lcsc/search?q=" + code, f"{code} invalid source")
    hits = []
    for chunk in text.split("我要邮寄"):
        m = re.search(r"型号：\s*(.*?)\s*编号：\s*(C\d+)\s*品牌：\s*(.*?)\s*封装：\s*([^\n]*)", chunk, re.S)
        if not m or m[2] != code:
            continue
        must(m[1].replace("\u200b", "").strip() == mpn, f"{code} catalog part mismatch")
        front = chunk[: m.start()]
        prices = [(int(n), Dec(p)) for n, p in re.findall(r"(\d+)\+\s*：\s*¥([0-9.]+)", chunk)]
        tail = chunk[m.end() :].split("加入购物车")[0].split("到货提醒")[0].strip()
        qty = re.search(r"\n\s*([\d,]+)\s*$", tail)
        must(qty, f"{code} missing inventory")
        lib = "基础库" if "基础库" in front else "扩展库" if "扩展库" in front else ""
        must(lib, f"{code} missing stock library")
        hits.append(
            dict(
                code=code,
                mpn=mpn,
                qty=int(qty[1].replace(",", "")),
                lib=lib,
                standardOnly="标准型SMT专用" in front,
                at=at,
                source=url,
                tiers=prices,
            )
        )
    must(len(hits) == 1, f"{code} catalog returned {len(hits)} exact hits")
    return hits[0]


def r3_info(p):
    text = p.read_text(encoding="utf-8-sig")
    must(
        "ERJU2RD1201X" in text.replace("-", "") and "Cut Tape (CT)" in text and "起订量：1 个" in text,
        "R3 tape source",
    )
    m = re.search(r"(?:^|\n)50\s*(?:\+|~[^\n]*|-[^\n]*)?\s*\n?\s*￥([0-9.]+)", text)
    must(m, "R3 tape price tier unavailable")
    qty = re.search(r"库存：([\d,]+)", text)
    must(qty and int(qty[1].replace(",", "")) >= 50, "R3 inventory insufficient")
    url = text.splitlines()[1]
    must(
        url.startswith("https://item.szlcsc.com/details/Digikey/10-ERJ-U2RD1201XCT-ND.html")
        and "?" not in url,
        "R3 public source",
    )
    return (
        Dec(m[1]),
        url,
        datetime.datetime.fromisoformat(text.splitlines()[0])
        .astimezone(datetime.timezone(datetime.timedelta(hours=8)))
        .isoformat(timespec="seconds"),
    )


def production(args, active, items, deviations, counts, log):
    base = args.baseline
    old, orig, pos = old_tables(base)
    must(set(pos) == active, "active set differs from baseline")
    price3, retailurl, time3 = r3_info(args.retail) if args.retail else (None, None, None)
    priced = bool(args.market and args.retail)
    if not args.market:
        must(len(old) == 46, "48-to-46 migration requires public catalog exports")
    groups = {}
    placements = []
    bom = []
    cpl = []
    sources = []
    audit = []
    stockhash = {}
    mr = Dec(0)
    buy = 0
    shortages = []
    for r in sorted(active, key=key):
        c, a = items[r]
        o = orig[r]
        p = pos[r]
        code = a["LCSC"]
        mpn = a["Manufacturer Part"]
        mfr = a["Manufacturer"]
        must(re.fullmatch(r"C\d+", code) and mfr and mpn, f"{r} missing part id")
        expect = MOD[r][:3] if r in MOD else (o["LCSC"], o["Manufacturer"], o["MPN"])
        must((code, mfr, mpn) == expect, f"{r} incorrect source mapping")
        pkg = o["Package"]
        tdk = a.get("TDK Catalog", "")
        must(tdk == o["TDK_Catalog"] and pkg == p["Package"], f"{r} package/TDK")
        groups.setdefault((code, mfr, mpn, pkg, tdk), []).append(r)
        x, y = where(c)
        angle = rot(c)
        sd = side(c)
        this = (r, round(x, 6), round(y, 6), sd, round(angle, 6))
        must(
            this == (r, float(p["X_mm"]), float(p["Y_mm"]), p["Side"], float(p["Rotation_deg"])),
            f"{r} CPL position changed",
        )
        must(counts[r] == int(p["Paste_windows"]), f"{r} paste windows differ")
        cpl.append(this)
        dpcb = math.dist((x, y), this[1:3])
        values = (
            r,
            mpn,
            pkg,
            code,
            sd,
            tidy(x),
            tidy(y),
            tidy(angle),
            counts[r],
            format(dpcb, ".6f"),
            *(format(x, ".6f") for x in deviations[r]),
        )
        placements.append(dict(zip(p.keys(), values, strict=True)))
    must(len(groups) == len({v[0] for v in groups}) == 46, "not 46 unique groups")
    for (code, mfr, mpn, pkg, tdk), rr in groups.items():
        k = next(r for r in rr if r not in ("R24", "R25"))
        fallback = orig[k]
        if args.market:
            rowfile = args.market / (code + ".txt")
            stockhash[code] = sha(rowfile)
            q = public_sku(rowfile, code, mpn)
            must(sha(rowfile) == stockhash[code], f"{code} snapshot changed")
        else:
            must(fallback["LCSC"] == code and fallback["MPN"] == mpn, f"{code} needs updated sourcing")
            q = dict(
                qty=int(fallback["SMT_stock_pcs"]),
                lib=fallback["Library"],
                standardOnly=fallback["Standard_SMT_only"] == "yes",
                at=fallback["Checked_at"],
                source=fallback["Source"],
                tiers=[],
            )
        refs = ",".join(rr)
        net = len(rr) * 5
        qty = (
            50
            if k == "R3"
            else max(40, net + 10)
            if code in ("C7468291", "C2076822")
            else int(fallback["Planning_qty_5"])
        )
        must(
            qty >= net and (net == int(fallback["Net_5"]) or code in ("C7468291", "C2076822")),
            f"{code} net quantity",
        )
        if q["qty"] < qty:
            shortages.append(code)
        if priced:
            prices = [(n, p) for n, p in q["tiers"] if qty >= n]
            if k == "R3":
                tier, unit = 50, price3
            else:
                must(prices, f"{code} no tier for qty {qty}")
                tier, unit = prices[-1]
        at = (
            datetime.datetime.fromisoformat(q["at"])
            .astimezone(datetime.timezone(datetime.timedelta(hours=8)))
            .isoformat(timespec="seconds")
        )
        bom.append((mpn, refs, pkg, code))
        vals = (
            code,
            mfr,
            mpn,
            tdk,
            pkg,
            refs,
            len(rr),
            net,
            qty,
            q["qty"],
            q["lib"],
            "yes" if q["standardOnly"] else "",
            at,
            q["source"],
        )
        sources.append(dict(zip(old[0].keys(), vals, strict=True)))
        if priced:
            audit.append(
                dict(
                    LCSC=code,
                    MPN=mpn,
                    Designator=refs,
                    Net_5=net,
                    Plan_5=qty,
                    Source="客供整段" if k == "R3" else "公库",
                    Unit_CNY=str(unit),
                    Tier=tier,
                    Amount_CNY=str(unit * qty),
                    SMT_stock=q["qty"],
                    Checked_at=time3 if k == "R3" else at,
                    URL=retailurl if k == "R3" else q["source"],
                )
            )
            mr += qty * unit
        buy += qty
    must(
        len(bom) == 46 and len(placements) == len(cpl) == 250 and buy == 1895,
        f"D BOM counts {len(bom)} {len(cpl)} {buy}",
    )
    must(
        {t["Designator"].split(",")[0] for t in sources if t["Standard_SMT_only"]}
        == {"D101", "U6", "U7", "U8", "U9"},
        "standard-only set changed",
    )
    log["procurement"] = {
        "quantity_5": buy,
        "net_5": sum(i["Net_5"] for i in sources),
        "amount_5": str(mr) if priced else None,
        "catalog_mode": "supplied" if args.market else "retained dated inventory",
        "short_smt": shortages,
        "R3_tape_count": 50,
        "R3_unit": str(price3) if price3 is not None else None,
        "other_shortages": [c for c in shortages if c != "C543790"],
        "hashes": stockhash,
    }
    return bom, cpl, sources, placements, audit


def product_xlsx(template, path, headers, rows, stamp):
    src = xl.load_workbook(template, read_only=False)
    sheet = src.active
    w = xl.Workbook()
    s = w.active
    s.title = sheet.title
    s.freeze_panes = "A2"
    s.sheet_view.showGridLines = sheet.sheet_view.showGridLines
    for c in range(1, len(headers) + 1):
        x = get_column_letter(c)
        s.column_dimensions[x].width = sheet.column_dimensions[x].width
    for i, vals in enumerate([headers] + rows, 1):
        h = 22
        for j, v in enumerate(vals, 1):
            x = s.cell(i, j, v)
            old = sheet.cell(1 if i == 1 else 2, j)
            for field in ("font", "fill", "border", "alignment", "number_format", "protection"):
                setattr(x, field, copy(getattr(old, field)))
            must(x.data_type in ("s", "n"), f"{x.coordinate} expected static scalar")
        if headers == BOM and i > 1:
            h = max(22, math.ceil(len(vals[1]) / 50) * 16)
        s.row_dimensions[i].height = h
    w.properties.creator = "Light Ring"
    w.properties.title = f"{PROJECT} {sheet.title}"
    w.properties.created = stamp
    buf = io.BytesIO()
    w.save(buf)
    src.close()
    # Normalize archive metadata only. Native source values are never taken from the old tables.
    with zipfile.ZipFile(buf) as raw, zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name in raw.namelist():
            payload = raw.read(name)
            if name == "docProps/core.xml":
                payload = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]*",
                    lambda m: m[1] + stamp.isoformat().encode() + b"Z",
                    payload,
                )
            z.writestr(
                zipfile.ZipInfo(name, date_time=stamp.timetuple()[:6]),
                payload,
                compress_type=zipfile.ZIP_DEFLATED,
            )
    chk = xl.load_workbook(path, read_only=True, data_only=True)
    must(list(chk.active.values) == [headers] + rows, f"{path.name} output readback mismatch")
    chk.close()


def save(args, data, log, archives):
    bom, cpl, src, pl, audit = data
    # Normalize ZIP and document times from the native file so repeated runs are stable.
    times = [
        re.search(rb"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", b)
        for n, b in archives[0].items()
        if n.endswith(".GTP")
    ]
    stamp = (
        datetime.datetime.fromisoformat(times[0][1].decode())
        if times and times[0]
        else datetime.datetime(1980, 1, 1)
    )
    log["artwork"]["native_time"] = stamp.isoformat()
    out = args.out.resolve()
    must(not out.is_relative_to(args.project.resolve()), "choose an output separate from the native project")
    must(not out.exists(), f"output already exists, select --out <fresh-directory>: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        stage = Path(t) / "result"
        stage.mkdir()
        rel = stage / "release"
        v = stage / "verification"
        rel.mkdir()
        v.mkdir()
        for fname, h, values in [("LightRing-v0.6.10-BOM.xlsx", BOM, bom), ("LightRing-v0.6.10-CPL.xlsx", CPL, cpl)]:
            product_xlsx(args.baseline / "release" / fname, rel / fname, h, values, stamp)
        for fname, values in [("sourcing.csv", src), ("placements.csv", pl)]:
            write_csv(v / fname, values)
            must(
                table(v / fname) == [{k: str(w) for k, w in item.items()} for item in values],
                f"{fname} readback failed",
            )
        if audit:
            write_csv(stage / "quote46.csv", audit)
        for group, files in zip(("Gerber", "Stencil"), archives):
            write_zip(rel / (PROJECT + "-" + group + ".zip"), files, stamp)
        log["script_sha256"] = sha(Path(__file__))
        log["output_sha256"] = {str(p.relative_to(stage)): sha(p) for p in stage.rglob("*") if p.is_file()}
        (stage / "audit46.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        stage.rename(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--baseline",
        type=Path,
        default=HERE,
        help="approved hardware/lceda folder with release, verification, baseline and check_v0610.py",
    )
    ap.add_argument(
        "--project", type=Path, help="native project folder, defaults to the D project inside --baseline"
    )
    ap.add_argument("--out", type=Path, default=Path("output"), help="new destination only")
    ap.add_argument(
        "--market",
        type=Path,
        help="optional directory of timestamped public SMT text snapshots by part number",
    )
    ap.add_argument(
        "--retail",
        type=Path,
        help="optional R3 public cut tape text snapshot to price the batch along with --market",
    )
    for k in ["pcb-bom", "sch-bom", "cpl", "raw-gerber"]:
        ap.add_argument("--" + k, type=Path)
    ap.add_argument(
        "--self-test", action="store_true", help="isolated in-memory mapping using historical inputs only"
    )
    a = ap.parse_args()
    log = {"release": PROJECT, "headers": {}, "self_test": a.self_test}
    if a.project is None:
        a.project = a.baseline / PROJECT
    exports = [a.pcb_bom, a.sch_bom, a.cpl, a.raw_gerber]
    if a.self_test:
        a.project = a.baseline / PROJECT
        must(not any(exports), "cannot combine self-test with native export paths")
    else:
        for z in exports:
            must(
                z and z.is_file() and not z.resolve().is_relative_to((a.baseline / "release").resolve()),
                f"fresh native files required: {z}",
            )
        must(len({p.resolve() for p in exports}) == 4, "four distinct native exports required")
        must(a.project.is_dir(), "missing native project directory")

    def fingerprints():
        return (
            {k: sha(p) for k, p in vars(a).items() if isinstance(p, Path) and p.is_file()},
            {
                str(p.relative_to(a.project)): sha(p)
                for p in [pp(a.project)] + sorted((a.project / "sch").glob("*/*.esch2"))
            },
        )

    stamps = fingerprints()
    qc = module("source_validator", a.baseline / "check_v0610.py")
    d, items, sch, active = source(a.project, a.baseline, qc, a.self_test, log)
    counts = source_paste(a.project, d, items, active, log)
    if a.self_test:
        # No production files are exported in this branch.
        native = [
            {
                "ref": r,
                "mpn": a["Manufacturer Part"],
                "mfr": a["Manufacturer"],
                "part": a.get("LCSC", ""),
                "num": "1",
            }
            for r, a in sch.items()
            if r in active | {"RT2"}
        ]
        schrows = native
        pcbrows = [r for r in native if r["ref"] != "RT2"]
        coords = []
        for r, (c, b) in items.items():
            x, y = where(c)
            xx, yy = round(x, 3), round(y, 3)
            if r == "J1":
                yy = y + 1.513
            if r == "U7":
                xx = x
                yy = y - 0.3268
            coords.append(
                dict(
                    ref=r,
                    rx=str(round(x, 3)),
                    ry=str(round(y, 3)),
                    mx=str(xx),
                    my=str(yy),
                    side=side(c),
                    deg=str(rot(c)),
                )
            )
    else:
        pcbrows = asrecords(a.pcb_bom, "pcb_bom", log)
        schrows = asrecords(a.sch_bom, "sch_bom", log)
        coords = asrecords(a.cpl, "cpl", log)
        native_labels(pcbrows, schrows, coords, d, items, sch, log)
    bomcheck(pcbrows, {r: g for r, (c, g) in items.items()}, active, "pcb_bom", log)
    bomcheck(schrows, sch, active | {"RT2"}, "sch_bom", log)
    deviations = cplcheck(coords, items, active, log)
    archives = steel(a, d, items, active, counts, log)
    data = production(a, active, items, deviations, counts, log)
    must(fingerprints() == stamps, "source or raw deliveries changed during validation")
    log["sha256_inputs"], log["source_files"] = stamps
    print("SOURCE", log["source"], "PCB", log["pcb_bom"], "SCH", log["sch_bom"])
    print("CPL", log["cpl"], "PASTE", log["source_paste"])
    print(
        "BOM",
        len(data[0]),
        "CPL",
        len(data[1]),
        "BUY",
        log["procurement"]["quantity_5"],
        "NET",
        log["procurement"]["net_5"],
        "CNY",
        log["procurement"]["amount_5"],
        "SMT shortages",
        log["procurement"]["short_smt"],
    )
    if a.self_test:
        print("SIMULATION PASSED. Production output intentionally disabled.")
    else:
        print("Verified new paste pair:", log["artwork"]["paste_pair_verified"])
        print("SAVED", save(a, data, log, archives))


if __name__ == "__main__":
    main()
