#!/usr/bin/env python3
"""Independently compare Light Ring v0.6.10 (assembly D) with the published v0.6.2 four-layer board.

Read two trusted, already available local source trees. Never call the editor,
network, Git, or an external fabricator. Imported geometry routines come from
the trusted baseline tree. Write JSON and CSV evidence under --out only.

Example: python3 check_d.py --base ../previous/hardware/lceda
                            --target hardware/lceda --out build/audit-D
"""

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path
from collections import Counter, defaultdict
import openpyxl
import numpy as np
import shapely as sh
from shapely import Point, LineString
from shapely.affinity import rotate

sys.dont_write_bytecode = True


def setup():
    global a, H, P, J, V, R, base, old, art, report
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--base",
        type=Path,
        required=True,
        help="Trusted pre-D hardware/lceda folder. Its repo must also contain docs/power-v0.6.2 parsers.",
    )
    ap.add_argument(
        "--target",
        type=Path,
        required=True,
        help="Candidate hardware/lceda folder with project, release and verification.",
    )
    ap.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Audit results directory, separate from input trees.",
    )
    ap.add_argument(
        "--mode",
        choices=["baseline", "D"],
        default="D",
        help="Use baseline only for a self-test comparing the original board to itself.",
    )
    ap.add_argument(
        "--raw",
        type=Path,
        help="Optional original unfiltered all-layer Gerber export ZIP.",
    )
    ap.add_argument(
        "--repour",
        type=Path,
        help="Optional separate fresh repour Gerber ZIP including the four copper layers.",
    )
    ap.add_argument(
        "--design-only",
        action="store_true",
        help="Check sources without release exports or inventory.",
    )
    a = ap.parse_args()
    H = a.base.resolve()
    P = a.target.resolve() / ("LightRing-v0.6.10" if a.mode == "D" else "LightRing-v0.6.2")
    J = a.target.resolve() / "release"
    V = a.target.resolve() / "verification"
    base = H / "LightRing-v0.6.2"
    R = a.out.resolve()
    if any(R == inp or R.is_relative_to(inp) for inp in (H, a.target.resolve())):
        ap.error(
            "Choose an output directory outside both hardware/lceda input folders."
        )
    if not H.is_dir() or not P.is_dir():
        ap.error("Both projects must be present.")
    if a.design_only and (a.raw or a.repour):
        ap.error("--raw and --repour require normal release checks.")
    R.mkdir(parents=True, exist_ok=True)
    # The baseline is the trusted local reference. Load parsers from there, never
    # from the candidate project. Reject accidental imports of other modules.
    lib = H.parents[1] / "docs/power-v0.6.2"
    sys.path.insert(0, str(H))
    sys.path.insert(0, str(lib))
    import check_v062 as old
    import copper as art
    import arcgeom

    for mod, root in ((old, H), (art, lib), (arcgeom, lib)):
        req(
            Path(mod.__file__).resolve().parent == root,
            "Unexpected reference parser path",
        )
    report = {
        "scope": a.mode,
        "implementation": {
            "firmware_and_keymap": "not evaluated",
            "native_erc_drc": "not run by this external checker",
            "geometry_library": "shapely " + sh.__version__,
        },
        "warnings": [],
    }
    report["reference_files"] = {
        "pins.csv": sha(H / "baseline/pins.csv"),
        "check_v062.py": sha(H / "check_v062.py"),
        "copper.py": sha(lib / "copper.py"),
        "arcgeom.py": sha(lib / "arcgeom.py"),
        "old_board": sha(single((base / "pcb").glob("*.epcb2"))),
    }


def req(v, msg):
    if not v:
        raise ValueError(str(msg))


def digest(s):
    return hashlib.sha256(s).hexdigest()


def sha(p):
    return digest(p.read_bytes())


def single(z):
    z = list(z)
    req(len(z) == 1, z)
    return z[0]


def csvget(f):
    with f.open(encoding="utf-8-sig", newline="") as g:
        return list(csv.DictReader(g))


def csvwrite(f, header, rows):
    with (R / f).open("w", encoding="utf-8-sig", newline="") as g:
        w = csv.writer(g, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def xl(f):
    w = openpyxl.load_workbook(f, read_only=True, data_only=False)
    v = list(w.active.values)
    w.close()
    return [dict(zip(v[0], r)) for r in v[1:] if any(i is not None for i in r)]


def natural(k):
    m = re.match(r"^(\D+)(\d+)", k)
    return (m[1], int(m[2])) if m else (k, -1)


def same(x, y, key):
    if x != y:
        raise ValueError(f"{key} differs: {str(x)[:220]} vs {str(y)[:220]}")


def rowset(f):
    text = f.read_text(encoding="utf-8-sig")
    typ = uid = None
    for line in text.split("|\n"):
        if not line:
            continue
        h, buf = line.split("||", 1)
        if not buf:
            continue
        hdr = json.loads(h)
        v = json.loads(buf)
        t = hdr["type"]
        k = hdr.get("id")
        if t == "DOCHEAD":
            typ, uid = v["docType"], v["uuid"]
        yield typ, uid, t, k, v


def indexed(board):
    d = {
        board["attrs"][key]["Designator"]: (key, c, board["attrs"][key])
        for key, c in board["COMPONENT"].items()
    }
    same(len(d), 290, "board count")
    return d


def canonical(i):
    return json.dumps(i, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def expect_d():
    # Independent map of all changed refs. R25 replaces the 1 MΩ FRP in B.
    targets = {}
    for c, m, names in [
        (
            "C7468291",
            "FRP0402F1003TS",
            "R6 R7 R8 R9 R12 R14 R19 R25 R26 R29 R30 R38 R39 R40 R41 R47 R51",
        ),
        ("C7468283", "FRP0402F1000TS", "R10 R20 R31 R32 R33 R34 R35"),
        ("C7468310", "FRP0402F1001TS", "R11"),
        ("C7468294", "FRP0402F1002TS", "R13 R21 R28 R44 R53"),
        ("C56267418", "FRP0402F1503TS", "R42"),
        ("C2076822", "ERJ2RKF2493X", "R24"),
    ]:
        for k in names.split():
            req(k not in targets, k)
            targets[k] = [c, m, "FOJAN" if m.startswith("FRP") else "Panasonic"]
    same(len(targets), 32, "D count")
    return targets if a.mode == "D" else {}


def ohms(value):
    t = str(value).replace(" ", "").replace("Ω", "").replace("ohm", "").replace("±", "")
    match = re.fullmatch(r"([0-9.]+)([KkMmR]?)(?:1%)?", t)
    req(match, ("R value", value))
    n = float(match[1])
    return n * {"": 1, "R": 1, "K": 1000, "k": 1000, "M": 1e6, "m": 1e-3}[match[2]]


def schscan(project):
    # Walk each native page via its own symbol pin coordinates. The existing project
    # loader is reused for parsing IDs and header aliases, not past check results.
    allpins = {}
    out = {}
    pp = {}
    for title, docs, page, inst, rename in old.sheets(project):
        at = old.sch_wires(page)
        for cid, c in page["COMPONENT"].items():
            x = page["attrs"][cid].copy()
            k = x.get("Designator") or ""
            if not k or k.startswith("#"):
                continue
            req(k not in out, k)
            default = docs["DEVICE"][x["Device"]]["META"]["META"]["attributes"]
            x["Footprint"] = x.get("Footprint") or default.get("Footprint")
            out[k] = x
            pp[k] = [
                title,
                cid,
                c["x"],
                c["y"],
                c["rotation"],
                c["isMirror"],
                x["Unique ID"],
            ]
            for pinid, s, p in old.symbol_pins(docs["SYMBOL"][x["Symbol"]], c):
                pair = (k, s["Pin Number"])
                req(pair not in allpins, pair)
                if page["attrs"].get(f"{cid}-{pinid}", {}).get("NO_CONNECT") == "yes":
                    req(not at[p], pair)
                    n = ""
                else:
                    g = single(at[p])
                    n = page["attrs"][g]["NET"]
                    n = rename.get(n, n)
                allpins[pair] = n
    return out, allpins, pp


def geomscan(p):
    blocks = defaultdict(dict)
    fill = defaultdict(list)
    sel_keys = {
        "PCB": {
            "LINE",
            "ARC",
            "VIA",
            "RULE",
            "RULE_SELECTOR",
            "LAYER_PHYS",
            "NET",
            "STRING",
            "REGION",
            "POUR",
            "POURED",
            "PAD_NET",
            "POLY",
            "COMPONENT",
            "SILK_OPTS",
            "PAD",
        },
        "FOOTPRINT": {"PAD", "ARC", "LINE", "FILL", "REGION", "POLY", "STRING", "HOLE"},
        "SYMBOL": {"PIN"},
    }
    for tp, uid, typ, key, v in rowset(p):
        if tp == "FOOTPRINT" and typ == "FILL" and v["layerId"] in (7, 8):
            fill[uid].append(v)
        if typ not in sel_keys.get(tp, set()):
            continue
        if tp == "PCB":
            uid = "board"
        q = (tp, typ)
        k = (uid, key)
        req(k not in blocks[q], k)
        blocks[q][k] = v
    return blocks, fill


def comparegeo(n, o):
    summary = {}
    for t in sorted(n.keys() | o.keys()):
        b1 = o.get(t, {})
        b2 = n.get(t, {})
        diff = [k for k in set(b1) | set(b2) if b1.get(k) != b2.get(k)]
        if diff:
            # Track the shape independently of ID and layer display order.
            def shapes(x):
                return Counter(
                    (k[0], canonical({a: b for a, b in z.items() if a != "zIndex"}))
                    for k, z in x.items()
                )

            if a.mode == "D" and t == ("PCB", "STRING"):
                # One edited string only. Preserve its layer, position, font and stroke.
                same(len(diff), 1, "single revision legend")
                key = diff[0]
                same(b1[key]["text"], "LIGHT RING v0.6.2", "reference legend")
                same(b2[key], {**b1[key], "text": "LIGHT RING v0.6.10"}, "legend only")
            elif t == ("PCB", "POURED"):
                report["warnings"].append(
                    "Regenerated pour records differ. Actual copper XOR is verified separately."
                )
            elif shapes(b1) == shapes(b2):
                report["warnings"].append(
                    str(t) + " changed IDs or z-order, shapes retained."
                )
            else:
                k = diff[0]
                same(b1.get(k), b2.get(k), f"{t} / {k}, total differences {len(diff)}")
        summary[".".join(t)] = {
            "count": len(b2),
            "changed_record_count": len(diff),
            "data_sha256": digest(
                canonical(sorted([(str(k), v) for k, v in b2.items()])).encode()
            ),
        }
    return summary


def point(c, p):
    x = p["centerX"]
    y = p["centerY"] * (1 if c["layerId"] == 1 else -1)
    theta = math.radians(c["angle"])
    s = math.sin(theta)
    co = math.cos(theta)
    return ((c["x"] + x * co - y * s) * 0.0254, (c["y"] + x * s + y * co) * 0.0254)


def chkdesign():
    global \
        nets, \
        counts, \
        pl, \
        padrows, \
        board, \
        docs, \
        body, \
        active, \
        newparts, \
        prevparts, \
        allpins, \
        expected_paste, \
        footprints, \
        allrows, \
        actual
    nets, counts = old.expected(H / "baseline/pins.csv")
    proj_info = single(P.glob("*.eprj3"))
    meta = json.loads(proj_info.read_text(encoding="utf-8-sig"))
    same(meta["name"], P.name, "native project version")
    same(proj_info.stem, P.name, "project filename")
    root_page = P / "sch/light-ring/light-ring.esch2"
    req(root_page.read_bytes().count(("Ø74 mm     /     " + P.name.split("-")[-1]).encode()) == 1,
        "schematic system map revision")
    report["project_name"] = meta["name"]
    report["project_sha256"] = {
        str(s.relative_to(P)): sha(s)
        for s in sorted(P.rglob("*"))
        if s.suffix in (".esch2", ".epcb2", ".eprj3", ".ecfg")
    }
    source = single((P / "pcb").glob("*.epcb2"))
    orig = single((base / "pcb").glob("*.epcb2"))
    docs = old.load(source)
    board = single(docs["PCB"].values())
    body = indexed(board)
    olddocs = old.load(orig)
    oldb = single(olddocs["PCB"].values())
    origbody = indexed(oldb)
    expected = {**nets, **old.RT}
    parts = old.schematic(P, expected)
    old.pcb(P, dict(parts), nets, counts)
    newparts, allpins, where = schscan(P)
    prevparts, baselinepins, where0 = schscan(base)
    same(set(newparts), set(prevparts), "SCH refset")
    same(allpins, expected, "SCH vs KiCad + RT2 pins")
    same(allpins, baselinepins, "SCH vs original")
    same(where, where0, "schematic placements and associated component IDs")
    targets = expect_d()
    roleprops = ["Name", "Value", "LCSC", "Manufacturer", "Manufacturer Part"]
    actrows = []
    codes = Counter()
    mps = Counter()
    changed = set()
    active = {k for k in body if body[k][2].get("Add into BOM") == "yes"}
    for k in sorted(newparts, key=natural):
        ns = newparts[k]
        os0 = prevparts[k]
        if k == "RT2":
            same(os0, ns, "RT2 unchanged")
            continue
        ci, c, n = body[k]
        co, cb, ob = origbody[k]
        same(ci, co, k + " board id")
        same(c, cb, k + " PCB position, UID and linkage")
        for t, v, vo in [("SCH", ns, os0), ("PCB", n, ob)]:
            keysdiff = {
                field for field in set(v) | set(vo) if v.get(field) != vo.get(field)
            }
            if k in targets:
                req(keysdiff <= set(roleprops), (t, k, "unexpected changes", keysdiff))
                sc, sm, sv = targets[k]
                same(v["LCSC"], sc, k + " LCSC")
                same(v["Manufacturer Part"], sm, k + " part")
                same(v["Manufacturer"].casefold(), sv.casefold(), k + " manufacturer")
                for lab in ("Name", "Value"):
                    wanted = {"R24": 249000, "R25": 100000}.get(k, ohms(vo[lab]))
                    same(ohms(v[lab]), wanted, (k, lab))
                req(v.get("Add into BOM") == "yes" and v.get("DNP") != "yes", k)
            else:
                req(not keysdiff, (t, k, "unexpected non-target edits", keysdiff))
        if ob != n:
            changed.add(k)
        for t in roleprops + ["Footprint", "Device", "DNP", "Add into BOM"]:
            same(ns.get(t), n.get(t), (k, "schematic ↔ board", t))
        if k in active:
            codes[n["LCSC"]] += 1
            mps[n["Manufacturer Part"]] += 1
        actrows.append(
            [
                k,
                ns["Unique ID"],
                where[k][0],
                "Top" if c["layerId"] == 1 else "Bottom",
                round(c["x"] * 0.0254, 6),
                round(c["y"] * 0.0254, 6),
                c["angle"],
                k in active,
                k in targets,
                *[ob.get(x, "") for x in roleprops],
                *[n.get(x, "") for x in roleprops],
                n["Footprint"],
            ]
        )
    same(changed, set(targets), "modified placements")
    same(len(codes), 46 if a.mode == "D" else 48, "distinct LCSC")
    same(len(mps), len(codes), "distinct MPN")
    same(codes["C52917434"], 76, "LED count")
    if a.mode == "D":
        same(
            [
                codes[z]
                for z in [
                    "C7468291",
                    "C7468283",
                    "C7468310",
                    "C7468294",
                    "C56267418",
                    "C2076822",
                ]
            ],
            [17, 7, 1, 5, 1, 2],
            "D item counts",
        )
    same(len(newparts), 291, "schematic positions")
    csvwrite(
        "components.csv",
        [
            "reference",
            "UID",
            "source_page",
            "side",
            "x_mm",
            "y_mm",
            "angle",
            "fitted",
            "change",
        ]
        + ["old_" + k for k in roleprops]
        + ["new_" + k for k in roleprops]
        + ["footprint"],
        actrows,
    )
    layerdata, footprints = geomscan(source)
    report["geometry"] = comparegeo(layerdata, geomscan(orig)[0])
    sheets = len(list((P / "sch").glob("*/*.esch2")))
    same(sheets, 10, "expected schematic pages")
    report["sources"] = {
        "schematic_sheets": sheets,
        "schematic_positions": len(newparts),
        "schematic_pins": len(allpins),
        "board_sites": len(body),
        "assembled": len(active),
        "lcsc_types": len(codes),
        "mpn_types": len(mps),
        "changed_count": len(changed),
        "changed_refs": sorted(changed, key=natural),
        "four_layers_3313": True,
    }
    actual = defaultdict(list)
    padrows = []
    allrows = []
    expected_paste = {}
    for k, (ci, c, n) in body.items():
        sd = c["layerId"]
        fp = n["Footprint"]
        f = docs["FOOTPRINT"][fp]["PAD"]
        ext = "topPasteExpansion" if sd == 1 else "bottomPasteExpansion"
        nb = sum(
            1
            for v0 in f.values()
            if v0["num"] and v0["layerId"] in (1, 2) and v0[ext] != -1000
        )
        ff = len(footprints[fp])
        expected_paste[k] = (sd, nb + ff, nb, ff)
        for pi, p in f.items():
            num = p["num"]
            lookup = json.dumps(["PAD_NET", ci, num, pi], separators=(",", ":"))
            net = board["PAD_NET"][lookup]["padNet"]
            xy = point(c, p)
            padrows.append(dict(k=k, n=num, p=p, xy=xy, side=sd, net=net))
            if num:
                actual[k, num].append(net)
            allrows.append([k, num, pi, sd, round(xy[0], 6), round(xy[1], 6), net])
    same(set(actual), set(nets), "PCB vs expected script")
    trace = []
    for k, pin in sorted(allpins, key=lambda x: (natural(x[0]), x[1])):
        key = (k, pin)
        n = allpins[key]
        if k == "RT2":
            label = "manual via " + ("J6" if pin == "1" else "J7")
        else:
            same(len(actual[key]), counts[key], key)
            same(set(actual[key]), {n}, key)
            label = "NC" if not n else "matched"
        trace.append(
            [
                k,
                pin,
                expected[key],
                n,
                actual[key][0] if k != "RT2" else "",
                len(actual.get(key, [])),
                label,
            ]
        )
    csvwrite(
        "pins.csv",
        [
            "ref",
            "pin",
            "reference_net",
            "sch_net",
            "pcb_net",
            "physical_pads",
            "result",
        ],
        trace,
    )
    csvwrite("pads.csv", ["ref", "pin", "id", "layer", "x_mm", "y_mm", "net"], allrows)
    same(
        Counter(
            x["side"]
            for x in padrows
            if x["k"] in active and x["n"] and x["p"]["layerId"] in (1, 2)
        ),
        {1: 460, 2: 353},
        "SMT numbered pads",
    )
    dnp = {k: q[1] for k, q in expected_paste.items() if k not in active and q[1]}
    same(
        dnp,
        dict(C25=2, U10=6, C5=2, C30=2, C31=2, D2=2, Q4=3, R5=2, U11=12),
        "excluded paste",
    )
    raw = {
        sd: sum(v[1] for v in expected_paste.values() if v[0] == sd) for sd in [1, 2]
    }
    same(raw, {1: 468, 2: 387}, "board-derived unfiltered windows")
    report["pins"] = {
        "board": len(actual),
        "physical": sum(map(len, actual.values())),
        "nc": sum(not any(i) for i in actual.values()),
        "nets": len({v[0] for v in actual.values()} - {""}),
        "rt2": 2,
        "rt2_terminal_1": "J6 RT2_BIAS",
        "rt2_terminal_2": "J7 RT2_ADC",
        "NPTH": sum(not i["n"] for i in padrows),
    }
    report["derived_paste"] = {
        "before_DNP": raw,
        "removed": dnp,
        "retained": {
            sd: sum(
                v[1] for k, v in expected_paste.items() if k in active and v[0] == sd
            )
            for sd in [1, 2]
        },
    }
    print("Design", report["sources"], report["pins"], flush=True)


def assemblage():
    bom = xl(J / ("LightRing-v0.6.10-BOM.xlsx" if a.mode == "D" else "Main_BOM.xlsx"))
    cpl = xl(J / ("LightRing-v0.6.10-CPL.xlsx" if a.mode == "D" else "Main_CPL.xlsx"))
    b0 = xl(H / "release/Main_BOM.xlsx")
    c0 = xl(H / "release/Main_CPL.xlsx")
    pkg = {k: r["Footprint"] for r in b0 for k in r["Designator"].split(",")}
    cc0 = {i["Designator"]: i for i in c0}
    bset = {}
    actual_cc = {}
    codes = set()
    same(len(bom), 46 if a.mode == "D" else 48, "BOM rows")
    for row in bom:
        code = row["编号"]
        mpn = row["Comment"]
        req(code not in codes, ("Duplicate LCSC line", code))
        codes.add(code)
        for k in (z.strip() for z in str(row["Designator"]).split(",")):
            req(k in active and k not in bset, ("BOM ref", k))
            att = newparts[k]
            same(
                (code, mpn, row["Footprint"]),
                (att["LCSC"], att["Manufacturer Part"], pkg[k]),
                (k, "BOM"),
            )
            bset[k] = code
    same(set(bset), active, "BOM refs")
    delta = []
    for rec in cpl:
        k = rec["Designator"]
        req(k in active and k not in actual_cc, k)
        cb = body[k][1]
        t = cc0[k]
        xyz = [float(rec[col]) for col in ("Mid X", "Mid Y", "Rotation")]
        d0 = math.dist(xyz[:2], [float(t[col]) for col in ("Mid X", "Mid Y")])
        d1 = math.dist(xyz[:2], [cb["x"] * 0.0254, cb["y"] * 0.0254])
        d2 = max(
            abs(math.remainder(xyz[2] - float(deg), 360))
            for deg in (cb["angle"], t["Rotation"])
        )
        req(
            rec["Layer"] == t["Layer"] == ("Top" if cb["layerId"] == 1 else "Bottom")
            and d0 < 0.00001
            and d1 < 0.00002
            and d2 < 0.0001,
            ("CPL", k, d0, d1, d2),
        )
        delta.append((d0, d1, d2))
        actual_cc[k] = rec
    same(set(actual_cc), active, "CPL set")
    sides = Counter(i["Layer"] for i in cpl)
    same(sides, {"Top": 153, "Bottom": 97}, "side counts")
    t = csvget(J / ("LightRing-v0.6.10-Manual_NTC.csv" if a.mode == "D" else "Manual_NTC.csv"))
    same(t, csvget(H / "release/Manual_NTC.csv"), "manual NTCs")
    same(sum(int(p["每套数量"]) for p in t), 3, "manual NTC positions")
    report["release"] = {
        "bom_codes": len(codes),
        "locations": len(actual_cc),
        "sides": dict(sides),
        "highest_shift_from_original_mm": max(x[0] for x in delta),
        "max_distance_from_board_mm": max(x[1] for x in delta),
        "max_angle_delta_deg": max(x[2] for x in delta),
        "manual_ntc_per_board": sum(int(p["每套数量"]) for p in t),
    }


def getfiles(zfile, raw=False):
    names = {}
    with zipfile.ZipFile(zfile) as z:
        req(not z.testzip(), zfile.name)
        for nm in z.namelist():
            if nm.endswith("/") or nm.startswith("__MACOSX"):
                continue
            p = Path(nm)
            ext = p.suffix.upper()[1:]
            if raw and (
                ext
                not in (
                    "GTL",
                    "GBL",
                    "G1",
                    "G2",
                    "GBO",
                    "GTO",
                    "GKO",
                    "GBP",
                    "GTP",
                    "GBS",
                    "GTS",
                    "DRL",
                )
                or p.name.lower().endswith("_via.drl")
            ):
                continue
            if ext == "DRL":
                ext = "NPTH" if "NPTH" in p.name.upper() else "PTH"
            req(ext not in names, ("Duplicate layer", ext))
            names[ext] = z.read(nm).decode("utf-8-sig").replace("\r", "")
    return names


def commands(ext, text):
    # Keep all non-comment commands, including aperture definitions and order.
    m = ";" if ext in ("PTH", "NPTH") else "G04"
    return "\n".join(
        s.strip() for s in text.splitlines() if s.strip() and not s.startswith(m)
    )


def resolved_drawing(ext, text):
    # Repeated EDA exports inject an unused aperture at a different position in
    # the D-code table. Retain every drawing command. Resolve each tool selection
    # to its aperture type and arguments before comparing; unselected definitions
    # cannot affect the plotted artwork. Leave macros, polarity and units intact.
    if ext in ("PTH", "NPTH"):
        return commands(ext, text), []
    table = {}
    used = set()
    out = []
    for row in commands(ext, text).splitlines():
        ap = re.fullmatch(r"%ADD(\d+)(.+?)\*%", row)
        if ap:
            req(ap[1] not in table, (ext, "duplicate aperture", ap[1]))
            table[ap[1]] = ap[2]
            continue
        call = re.fullmatch(r"(?:G54)?D(\d+)\*", row)
        if call:
            req(call[1] in table, (ext, "missing aperture", call[1]))
            used.add(call[1])
            out.append("SELECT:" + table[call[1]])
        else:
            out.append(row)
    return "\n".join(out), sorted(set(table) - used)


def revision_text(before, after):
    """Pin the exact approved bottom legend strokes and compare all other commands."""
    old, new = before.splitlines(), after.splitlines()
    first = next(i for i, (u, v) in enumerate(zip(old, new)) if u != v)
    tail = next(i for i, (u, v) in enumerate(zip(reversed(old), reversed(new))) if u != v)
    same(old[:first] + old[-tail:], new[:first] + new[-tail:], "other GBO strokes")
    same([v for v in new[:first] if v.startswith("SELECT:")][-1],
         "SELECT:C,0.15", "bottom legend aperture")
    segments = (old[first:-tail], new[first:-tail])
    hashes = [digest("\n".join(part).encode()) for part in segments]
    same(hashes, [
        "db2830a4b54ad102afac4e3954e376f577f2ef30a8fbc46c2af1dc48f9673373",
        "c995dbc47a44ac2d05aab4345c30f8fe245f33f696e2aca365d1576d6ed74fc8",
    ], "approved version strokes")
    bounds = []
    for part in segments:
        pts = []
        for line in part:
            m = re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D0[12]\*", line)
            req(m, "unexpected revision primitive")
            pts.append((int(m[1]) / 1e5, int(m[2]) / 1e5))
        lo, hi = zip(*pts)
        bounds.append([min(lo), min(hi), max(lo), max(hi)])
    return dict(previous="v0.6.2", current="v0.6.10", centreline_bounds_mm=bounds,
                stroke_mm=0.15, command_counts=list(map(len, segments)), sha256=hashes)


def zipcheck():
    global files, origfiles, rawfiles
    gerber = single(J.glob("*Gerber.zip"))
    stencil = single(J.glob("*Stencil.zip"))
    origfiles = getfiles(single((H / "release").glob("*Gerber.zip")))
    files = getfiles(gerber)
    stens = getfiles(stencil)
    same(set(files), set(origfiles), "Gerber layers")
    same(set(stens), {"GKO", "GTP", "GBP"}, "stencil")
    rawfiles = getfiles(a.raw, True) if a.raw else None
    if rawfiles:
        same(set(rawfiles), set(files), "raw layers")
        for s in files:
            if s not in ("GTP", "GBP"):
                same(
                    commands(s, rawfiles[s]),
                    commands(s, files[s]),
                    "raw non-paste commands " + s,
                )
        report["raw_gerber"] = {"sha256": sha(a.raw), "nonpaste_unchanged": 11}
    comments = {}
    for s, u in files.items():
        n = commands(s, u)
        b = commands(s, origfiles[s])
        if s in stens:
            same(n, commands(s, stens[s]), "stencil vs Gerber " + s)
        comments[s] = {
            "identical_no_comments": n == b,
            "original_sha256_no_comments": digest(b.encode()),
            "updated_sha256_no_comments": digest(n.encode()),
        }
        sn, un = resolved_drawing(s, u)
        sb, ub = resolved_drawing(s, origfiles[s])
        comments[s].update(
            {
                "selected_commands_match": sn == sb,
                "unused_tools_native": un,
                "unused_tools_base": ub,
                "selected_sha256": digest(sn.encode()),
                "selected_original_sha256": digest(sb.encode()),
            }
        )
        if s == "GBO" and a.mode == "D":
            comments[s]["version_change"] = revision_text(sb, sn)
        else:
            same(
                digest(sb.encode()),
                digest(sn.encode()),
                "selected primary fabrication commands " + s,
            )
        if s not in ("PTH", "NPTH"):
            req(
                "%FSLAX45Y45*%" in u and "%MOMM*%" in u and u.strip().endswith("M02*"),
                s,
            )
        else:
            req("METRIC,LZ,0000.00000" in u and u.strip().endswith("M30"), s)
    report["artwork"] = comments
    report["release"]["sha256"] = {
        f.name: sha(f)
        for f in (
            gerber,
            stencil,
            J / ("LightRing-v0.6.10-BOM.xlsx" if a.mode == "D" else "Main_BOM.xlsx"),
            J / ("LightRing-v0.6.10-CPL.xlsx" if a.mode == "D" else "Main_CPL.xlsx"),
            J / ("LightRing-v0.6.10-Manual_NTC.csv" if a.mode == "D" else "Manual_NTC.csv"),
        )
    }


class InMem:
    def __init__(self, s):
        self.s = s

    def read_text(self):
        return self.s


def readart(ext, source=None):
    s = (files if source is None else source)[ext]
    # Group labels are comments and do not affect artwork. Include polygonal
    # paste primitives under Pad so the published copper helper can read them.
    if ext in ("GTP", "GBP"):
        s = s.replace("G04 PolygonModel Start", "G04 Pad Start")
    return art.read_layer(InMem(s))


def drillcheck():
    global holes
    holes = {}
    dreport = {}
    out = []
    for typ in ("NPTH", "PTH"):
        h = art.holes(InMem(files[typ]))
        holes[typ] = h
        ho = art.holes(InMem(origfiles[typ]))

        def coords(geom):
            return tuple(sorted(tuple(x) for x in geom.coords))

        cnt = Counter((coords(g), diam) for g, diam in h)
        same(cnt, Counter((coords(g), diam) for g, diam in ho), typ + " drills")
        exp = []
        if typ == "NPTH":
            for p in padrows:
                if not p["n"]:
                    exp.append(
                        (p["k"], Point(p["xy"]), p["p"]["hole"]["width"] * 0.0254)
                    )
        else:
            for vi, v in board["VIA"].items():
                exp.append(
                    (
                        vi,
                        Point(v["centerX"] * 0.0254, v["centerY"] * 0.0254),
                        v["holeDiameter"] * 0.0254,
                    )
                )
            for p in padrows:
                if p["n"] != "SH":
                    continue
                h0 = p["p"]["hole"]
                x, y = p["xy"]
                w, hgt = h0["width"] * 0.0254, h0["height"] * 0.0254
                theta = (p["p"]["relativeAngle"] + body[p["k"]][1]["angle"]) % 180
                g = rotate(
                    LineString([(x - (w - hgt) / 2, y), (x + (w - hgt) / 2, y)]),
                    theta,
                    origin=(x, y),
                )
                exp.append((p["k"] + ".SH", g, hgt))
        ct = Counter()
        err = []
        tree = sh.STRtree([g for g, d in h])
        for k, g, d in exp:
            idx = int(tree.nearest(g))
            phys, diam = h[idx]
            e = max(sh.hausdorff_distance(phys, g), abs(diam - d))
            req(e < 0.00002, ("drill", k, e, d, diam, g, phys))
            ct[idx] += 1
            err.append(e)
            out.append([typ, k, phys.wkt, diam, e])
        same(len(ct), len(h), typ + " bijective")
        same(max(ct.values()), 1, "drill duplicates")
        dreport[typ] = {
            "count": len(h),
            "types": dict(Counter(str(d) + " mm " + g.geom_type for g, d in h)),
            "max_design_delta_mm": max(err),
            "identical_to_original": True,
        }
    report["drills"] = dreport
    csvwrite("drills.csv", ["type", "ref", "geometry", "diameter_mm", "delta_mm"], out)


def pastecheck():
    global features
    features = {}
    summary = {}
    rows = []
    for sd, e in ((1, "GTP"), (2, "GBP")):
        active_pads = [
            p
            for p in padrows
            if p["side"] == sd and p["n"] and p["p"]["layerId"] in (1, 2)
        ]
        pts = [Point(p["xy"]) for p in active_pads]
        at = sh.STRtree(pts)

        # Raw exposed pads U7.3 and U11.9 are intended for split windows. Use
        # expected centres for regular flashes, nearest pad per physical aperture.
        def verify_file(data, raw=False):
            geo = readart(e, data)
            elements = geo["Pad"]
            count = Counter()
            bysite = defaultdict(list)
            same(
                len(elements),
                sum(
                    v[1]
                    for k, v in expected_paste.items()
                    if v[0] == sd and (raw or k in active)
                ),
                e + " count",
            )
            idx = sh.STRtree(elements)
            for p in active_pads:
                if p["k"] not in active and not raw:
                    # Empty DNP copper envelopes must contain no paste on their component face.
                    p0 = p["p"]["defaultPad"]
                    x, y = p["xy"]
                    ww = p0["width"] * 0.0254 / 2
                    hh = p0["height"] * 0.0254 / 2
                    area = rotate(
                        sh.box(x - ww, y - hh, x + ww, y + hh),
                        body[p["k"]][1]["angle"] + p["p"]["padAngle"],
                        origin=(x, y),
                    )
                    req(
                        not len(idx.query(area, predicate="intersects")),
                        ("DNP or bare paste area", p["k"], p["n"]),
                    )
            for g in elements:
                pt = g.centroid
                if sd == 2 and pt.distance(Point(90.2524, -126.7812)) < 0.84:
                    k = "U7"
                else:
                    k = active_pads[int(at.nearest(pt))]["k"]
                count[k] += 1
                bysite[k].append(g)
                if not raw:
                    rows.append(
                        [
                            e,
                            k,
                            round(pt.x, 6),
                            round(pt.y, 6),
                            round(g.area, 8),
                            *(round(z, 6) for z in g.bounds),
                        ]
                    )
            expected = Counter(
                {
                    k: v[1]
                    for k, v in expected_paste.items()
                    if v[0] == sd and v[1] and (raw or k in active)
                }
            )
            same(
                count,
                expected,
                (e, "paste site distribution", count - expected, expected - count),
            )
            return elements, bysite

        elements, by = verify_file(files)
        same(
            len({g.wkb for g in elements}), {1: 460, 2: 358}[sd], "unique paste windows"
        )
        features.update(by)
        rec = {
            "windows": len(elements),
            "unique": len({g.wkb for g in elements}),
            "aligned_components": len(by),
            "DNP_or_testpad_overlaps": 0,
            "independent_stencil_matches": True,
        }
        if rawfiles:
            unclipped, sources = verify_file(rawfiles, True)
            rec.update(raw_count=len(unclipped), removed=len(unclipped) - len(elements))
            same(
                Counter(g.wkb for g in elements),
                Counter(g.wkb for k, gg in sources.items() if k in active for g in gg),
                e + " raw v. kept",
            )
        if not report["artwork"][e]["identical_no_comments"]:
            same(
                Counter(g.wkb for g in elements),
                Counter(g.wkb for g in readart(e, origfiles)["Pad"]),
                e + " paste shapes",
            )
        summary[e] = rec
    for k in ("U9", "C26", "C27"):
        for g in features[k]:
            x, y, u, v = g.bounds
            pair = tuple(round(t, 4) for t in sorted((u - x, v - y)))
            same(
                pair, (0.24, 0.24) if k == "U9" else (0.42, 0.52), ("paste aperture", k)
            )
    same(set(features), active, "all SMT sites have correct number of stencil windows")
    report["paste"] = summary
    csvwrite(
        "paste.csv",
        [
            "layer",
            "reference",
            "x_mm",
            "y_mm",
            "area_mm2",
            "xmin",
            "ymin",
            "xmax",
            "ymax",
        ],
        rows,
    )
    csvwrite(
        "paste_by_site.csv",
        [
            "ref",
            "side",
            "normal",
            "extra_fill",
            "raw_inferred",
            "retained",
            "filtered_out",
        ],
        [
            [
                k,
                *[expected_paste[k][x] for x in (0, 2, 3, 1)],
                len(features.get(k, [])),
                expected_paste[k][1] - len(features.get(k, [])),
            ]
            for k in sorted(body, key=natural)
        ],
    )
    print("Paste", summary, flush=True)


def compare_csv():
    """Cross-check the two published index files using original source and new exports."""
    coordinates = csvget(V / "placements.csv")
    supplies = csvget(V / "sourcing.csv")
    old_qty = {
        r["LCSC"]: int(r["Planning_qty_5"])
        for r in csvget(H / "verification/sourcing.csv")
    }
    if a.mode == "D":
        old_qty.update(
            {
                "C7468291": 95,
                "C7468283": 45,
                "C7468310": 40,
                "C7468294": 40,
                "C56267418": 40,
                "C543790": 50,
            }
        )
    bom = xl(J / ("LightRing-v0.6.10-BOM.xlsx" if a.mode == "D" else "Main_BOM.xlsx"))
    cpl = {i["Designator"]: i for i in xl(J / ("LightRing-v0.6.10-CPL.xlsx" if a.mode == "D" else "Main_CPL.xlsx"))}
    refs = {
        k.strip(): (r["编号"], r["Comment"], r["Footprint"])
        for r in bom
        for k in r["Designator"].split(",")
    }
    byref = {r["Reference"]: r for r in coordinates}
    same(len(coordinates), 250, "placements.csv rows")
    same(set(byref), active, "placements.csv fitted references")
    extra_ref = {}
    for k, r in byref.items():
        c = cpl[k]
        code, part, fp = refs[k]
        same(
            (r["LCSC"], r["MPN"], r["Package"], r["Side"]),
            (code, part, fp, c["Layer"]),
            (k, "placements.csv identification"),
        )
        delta = math.dist(
            [float(r[z]) for z in ("X_mm", "Y_mm")],
            [float(c[z]) for z in ("Mid X", "Mid Y")],
        )
        req(
            delta <= 0.00001
            and abs(
                math.remainder(float(r["Rotation_deg"]) - float(c["Rotation"]), 360)
            )
            < 0.0001,
            (k, "placements.csv coordinate/rotation", delta),
        )
        point0 = body[k][1]
        pcb_delta = math.dist(
            [float(c[z]) for z in ("Mid X", "Mid Y")],
            [point0["x"] * 0.0254, point0["y"] * 0.0254],
        )
        req(
            abs(float(r["CPL_to_PCB_mm"]) - pcb_delta) < 0.000001
            and 0 <= float(r["CPL_to_EDA_Ref_mm"]) < 0.001,
            (k, "placement index coordinate residuals"),
        )
        same(int(r["Paste_windows"]), expected_paste[k][1], (k, "placements.csv paste"))
        if float(r["CPL_to_EDA_Mid_mm"]) > 0.001:
            extra_ref[k] = float(r["CPL_to_EDA_Mid_mm"])
    same(extra_ref, {"J1": 1.513, "U7": 0.3268}, "known pick-point offsets")
    ids = set()
    stock = {}
    minimum = {}
    allowance = 0
    net = 0
    counters = Counter()
    for r in supplies:
        code = r["LCSC"]
        req(code not in ids, ("duplicate purchasing group", code))
        ids.add(code)
        items = [k.strip() for k in r["Designator"].split(",")]
        wanted = sorted(k for k, item in refs.items() if item[0] == code)
        same(sorted(items), wanted, (code, "sourcing.csv membership"))
        same(
            (r["MPN"], r["Package"]),
            refs[items[0]][1:],
            (code, "sourcing.csv MPN and package"),
        )
        for k in items:
            same(
                r["Manufacturer"].casefold(),
                body[k][2]["Manufacturer"].casefold(),
                (code, "manufacturer", k),
            )
        same(int(r["Qty_per_board"]), len(items), (code, "quantity per board"))
        same(int(r["Net_5"]), 5 * len(items), (code, "net five"))
        q = int(r["Planning_qty_5"])
        same(q, old_qty[code], (code, "planning quantity for this snapshot"))
        same(
            r["Standard_SMT_only"] == "yes",
            code in {"C52917434", "C2980299", "C5656610", "C967633", "C404328"},
            (code, "standard-only index"),
        )
        if code == "C49296929":
            same(r["TDK_Catalog"], "C1005X7R1H102K050BE", "TDK C26/27 reference")
        shortage = q - int(r["SMT_stock_pcs"])
        if shortage > 0:
            stock[code] = shortage
        if int(r["Net_5"]) > int(r["SMT_stock_pcs"]):
            minimum[code] = int(r["Net_5"]) - int(r["SMT_stock_pcs"])
        counters[r["Library"]] += 1
        allowance += q
        net += 5 * len(items)
    same(ids, {r["编号"] for r in bom}, "sourcing.csv code set")
    same(counters, {"基础库": 7, "扩展库": len(bom) - 7}, "library counts")
    same(net, 1250, "fitted five")
    same(allowance, 1895 if a.mode == "D" else 1960, "planned five")
    if stock:
        report["warnings"].append(
            "Snapshot SMT shortage vs. planning qty: "
            + str(stock)
            + ". Re-check supply before ordering. This is a data-integrity check, not factory approval."
        )
    report["csv_checks"] = {
        "snapshot_shortage_vs_net": minimum,
        "placements": len(coordinates),
        "codes": len(supplies),
        "net_qty_5": net,
        "planned_qty_5": allowance,
        "library_counts": dict(counters),
        "pick_point_offsets_mm": extra_ref,
        "snapshot_shortage_vs_plan": stock,
        "stock_is_live": False,
        "sha256": {f.name: sha(f) for f in (V / "sourcing.csv", V / "placements.csv")},
    }


def centerline(s):
    # Extract the exact strokes in the artwork's Track group, excluding pad flashes.
    tools = {k: float(w) for k, w in re.findall(r"%ADD(\d+)C,([.0-9]+)\*%", s)}
    within = False
    last = None
    width = None
    for raw in s.splitlines():
        if raw == "G04 Track Start*":
            within = True
        elif raw == "G04 Track End*":
            within = False
        if not within:
            continue
        if mm := re.fullmatch(r"(?:G54)?D(\d+)\*", raw):
            width = tools[mm[1]]
        elif mm := re.match(r"G0([123])X(-?\d+)Y(-?\d+).*D0([12])\*$", raw):
            xy = int(mm[2]) / 100000, int(mm[3]) / 100000
            if mm[4] == "1":
                req(last is not None and width, raw)
                theta = 0 if mm[1] == "1" else int(mm[1])
                yield last, xy, width, theta, raw
            last = xy


def tracks(data):
    import arcgeom

    links = []
    errors = []
    widths = []
    matched = Counter()
    curves = []
    for sd, ext in ((1, "GTL"), (2, "GBL"), (15, "G1"), (16, "G2")):
        xx = [
            (k, t, v)
            for t in ("LINE", "ARC")
            for k, v in board[t].items()
            if v["layerId"] == sd
        ]
        rv = list(centerline(data[ext]))
        same(len(xx), len(rv), (ext, "track primitives"))
        if not xx:
            continue
        mids = []
        for p, q, w, curve, raw in rv:
            mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            mids.append(Point(mid))
        tree = sh.STRtree(mids)
        used = set()
        for idx, t, o in xx:
            p, q = [
                tuple(o[pref + axis] * 0.0254 for axis in ("X", "Y"))
                for pref in ("start", "end")
            ]
            mid = Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            choices = []
            for i in tree.query(mid, predicate="dwithin", distance=0.00002):
                if i in used:
                    continue
                g, h, w, type0, raw = rv[i]
                if bool(type0) != (t == "ARC"):
                    continue
                s0 = max(math.dist(p, g), math.dist(q, h))
                s1 = max(math.dist(p, h), math.dist(q, g))
                d = min(s0, s1)
                err = abs(o["width"] * 0.0254 - w)
                if d < 0.00002 and err < 0.00002:
                    choices.append((d, err, i))
            req(choices, (idx, sd, t, p, q, o["width"] * 0.0254))
            d, err, i = min(choices)
            used.add(i)
            errors.append(d)
            widths.append(err)
            g, h, w, type0, raw = rv[i]
            if t == "ARC":
                arc = arcgeom.gerber_arc(raw, g)
                # Verify the magnitude and sign by matching the exact signed endpoints.
                odeg = o["angle"]
                anorm = abs(math.degrees(arc.sweep))
                req(abs(anorm - abs(odeg)) < 0.04, ("arc angle", idx, anorm, odeg))
                if math.dist(p, g) > math.dist(p, h):
                    arc = arc.reverse()
                arc0 = arcgeom.by_sweep(p, q, math.radians(odeg))
                err_arc = max(
                    math.dist(arc.at(step / 20), arc0.at(step / 20))
                    for step in range(21)
                )
                req(
                    err_arc < 0.00004,
                    (
                        "directed arc mismatch",
                        idx,
                        err_arc,
                        odeg,
                        math.degrees(arc.sweep),
                    ),
                )
                curves.append(err_arc)
            links.append([ext, idx, t, o["netName"], w, d, err])
            matched[t] += 1
        same(len(used), len(xx), (ext, "stroke duplicates"))
    csvwrite(
        "tracks.csv",
        [
            "layer",
            "native_id",
            "type",
            "net",
            "width_mm",
            "max_end_err_mm",
            "width_err_mm",
        ],
        links,
    )
    report["strokes"] = {
        "matched": dict(matched),
        "max_endpoint_mm": max(errors),
        "max_width_mm": max(widths),
        "max_arc_sampled_error_mm": max(curves),
    }


def nettest():
    # Exclude all holes from the copper first. Barrel edges join the connected
    # islands on each layer. NC contacts remain separate electrical identities.
    layers = {1: "GTL", 15: "G1", 16: "G2", 2: "GBL"}
    drilled = sh.union_all(
        [g.buffer(d / 2, quad_segs=48) for hs in holes.values() for g, d in hs]
    )
    report["copper"] = {}
    tindex = {}
    items = {}
    mask = {}
    global_union = {}
    wide = {}
    for k, ext in layers.items():
        objects = readart(ext)
        same(len(objects["Via"]), 643, ext + " via count")
        ps = [p for group in objects.values() for p in group]
        geo = sh.union_all(ps)
        oldsame = report["artwork"][ext]["identical_no_comments"]
        xor = 0.0
        if not oldsame:
            g0 = sh.union_all(
                [p for elements in readart(ext, origfiles).values() for p in elements]
            )
            xor = sh.symmetric_difference(g0, geo).area
            req(xor < 1e-5, ("pour change mm²", ext, xor))
        global_union[k] = geo
        cut = sh.difference(geo, drilled)
        parts = [
            g for g in sh.get_parts(cut) if g.geom_type == "Polygon" and g.area > 1e-8
        ]
        tindex[k] = sh.STRtree(parts)
        items[k] = parts
        report["copper"][ext] = {
            "area_before_drill_mm2": geo.area,
            "area_after_drill_mm2": cut.area,
            "islands": len(parts),
            "geometry_xor_vs_original_mm2": xor,
            "commands_match": oldsame,
        }
        print("copper", ext, report["copper"][ext], flush=True)
        if k not in (1, 2):
            continue
        me = "GTS" if k == 1 else "GBS"
        masklist = [g for z in readart(me).values() for g in z]
        if not report["artwork"][me]["identical_no_comments"]:
            same(
                Counter(g.wkb for g in masklist),
                Counter(g.wkb for z in readart(me, origfiles).values() for g in z),
                me + " mask changes",
            )
        mask[k] = sh.STRtree(masklist)
        wide[k] = sh.STRtree(objects["Pad"])
    req(len(readart("GKO")["Circle"]) == 2, "outline strokes")
    outline = files["GKO"]
    req(
        "X6300000Y-10000000D02*" in outline
        and "X13700000Y-10000000I3700000J0D01*" in outline
        and "X6300000Y-10000000I-3700000J0D01*" in outline,
        "74 mm circle",
    )
    report["gko"] = {"nominal_diameter_mm": 74, "center": [100, -100]}
    parent = {}

    def root(x):
        x = parent.setdefault(x, x)
        while True:
            if parent[x] == x:
                return x
            p = parent[x]
            parent[x] = parent[p]
            x = p

    def link(x, y):
        r1, r2 = root(x), root(y)
        if r1 != r2:
            parent[r2] = r1

    groups = {}
    checks = Counter()
    for i, (hole, dia) in enumerate(holes["PTH"]):
        g = hole.buffer(dia / 2 + 0.0005, quad_segs=64)
        hits = []
        for k in layers:
            near = tindex[k].query(g, predicate="intersects")
            hits.extend((k, int(x)) for x in near)
        # All plated holes on this project touch exactly one island on each layer.
        req(
            len(hits) == 4 and {k for k, _ in hits} == set(layers),
            ("missed or ambiguous barrel", i, hits),
        )
        checks[len(hits)] += 1
        for h in hits[1:]:
            link(hits[0], h)
        groups[i] = hits[0]
    htree = sh.STRtree([h for h, d in holes["PTH"]])
    nodes = defaultdict(set)
    names = defaultdict(set)
    maplist = []
    seen = Counter()

    def register(key, n, tag):
        rid = root(key)
        nodes[n].add(rid)
        names[rid].add(n)
        seen[n] += 1
        maplist.append([tag, n, rid[0], rid[1]])

    for k, v in board["VIA"].items():
        pt = Point(v["centerX"] * 0.0254, v["centerY"] * 0.0254)
        idx = htree.nearest(pt)
        register(groups[idx], v["netName"], "via:" + k)
    sizes = {}
    web = []
    for obj in padrows:
        if not obj["n"]:
            continue
        n = obj["net"]
        k = obj["k"]
        pn = obj["n"]
        side = obj["side"]
        tag = f"{k}.{pn}"
        net = n or "NC:" + tag
        pt = Point(obj["xy"])
        if pn == "SH":
            idx = htree.nearest(pt)
            key = groups[idx]
        else:
            g = tindex[side].query(pt, predicate="intersects")
            req(len(g) == 1, ("no unique copper meeting pin", k, pn, list(g), pt))
            key = side, int(g[0])
            maskhit = mask[side].query(pt, predicate="intersects")
            req(len(maskhit), ("covered pad", k, pn, pt))
            if k in ("U9", "C26", "C27", "R24", "R25"):
                si = []
                for tree in (wide[side], mask[side]):
                    entry = single(tree.query(pt, predicate="intersects"))
                    poly = tree.geometries[entry]
                    x, y, u, v = poly.bounds
                    si.append([round(z, 5) for z in sorted((u - x, v - y))])
                    if k == "U9" and tree is mask[side]:
                        web.append(poly)
                sizes[tag] = si
                if k == "U9":
                    same(si, [[0.23, 0.23], [0.31, 0.31]], tag)
                if k in ("C26", "C27"):
                    same(si, [[0.45, 0.55], [0.45, 0.55]], tag)
        register(key, net, tag)
    csvwrite(
        "net_islands.csv",
        ["object", "net", "connected_layer", "connected_island"],
        maplist,
    )
    opens = {k: sorted(v) for k, v in nodes.items() if len(v) > 1}
    shorts = {str(k): sorted(v) for k, v in names.items() if len(v) > 1}
    report["copper_connectivity"] = {
        "barrel_layer_hits": dict(checks),
        "shorts": shorts,
        "opens": opens,
        "independent_NC": sum(k.startswith("NC:") for k in nodes),
        "connected_nets": sum(not k.startswith("NC:") for k in nodes),
        "terminals": len(maplist),
        "barrel_reach_mm": 0.0005,
    }
    print("connectivity", str(report["copper_connectivity"])[:670], flush=True)
    req(
        not opens and not shorts,
        ("copper mismatch", str(opens)[:130], str(shorts)[:140]),
    )
    same(len(nodes), 174, "150 nets and 24 NC")
    same(len(maplist), 883 + 643, "all numbered pads and vias")
    # Clearance on final exported copper. Reject unassigned floating fragments.
    audit = {}
    distlog = []
    for k, ext in layers.items():
        geoms = np.array(items[k], dtype=object)
        tagged = [
            single(names[root((k, i))]) if root((k, i)) in names else ""
            for i in range(len(geoms))
        ]
        unknown = [g for g, net in zip(geoms, tagged) if not net]
        req(not unknown, (ext, "floating islands", len(unknown)))
        edges = tindex[k].query(geoms, predicate="dwithin", distance=0.35)
        candidates = [
            (int(i), int(j))
            for i, j in zip(*edges)
            if i < j and tagged[i] and tagged[j] and tagged[i] != tagged[j]
        ]
        req(candidates, ext + " no clearance pairs")
        i, j = zip(*candidates)
        gaps = sh.distance(geoms[list(i)], geoms[list(j)])
        pairs = sorted(
            (round(float(d), 7), tagged[u], tagged[v], int(u), int(v))
            for u, v, d in zip(i, j, gaps)
        )
        smallest, net1, net2, u, v = pairs[0]
        req(smallest >= 0.127, (ext, "copper clearance", smallest, net1, net2))
        for d, net1a, net2a, x, y in pairs[:25]:
            distlog.append((ext, d, net1a, net2a, x, y))
        xy = sh.get_coordinates(global_union[k])
        rr = np.hypot(xy[:, 0] - 100, xy[:, 1] + 100)
        audit[ext] = {
            "min_approx_gap_mm": smallest,
            "pair": [net1, net2],
            "approx_edge_mm": round(float(37 - max(rr)), 7),
            "unassigned_islands": len(unknown),
            "unassigned_area_mm2": sum(g.area for g in unknown),
        }
    report["clearance"] = audit
    csvwrite(
        "gaps.csv", ["layer", "min_mm", "net0", "net1", "island0", "island1"], distlog
    )
    print(
        "clearances",
        [
            (k, v["min_approx_gap_mm"], v["unassigned_islands"])
            for k, v in audit.items()
        ],
        flush=True,
    )
    report["selected_sizes"] = sizes
    report["U9_mask_clearance_mm"] = min(
        a.distance(b0) for i, a in enumerate(web) for b0 in web[i + 1 :]
    )
    req(abs(report["U9_mask_clearance_mm"] - 0.09) < 0.00002, "U9 mask web")


def check_repour():
    """Optionally compare a separate receipt from a fresh pour of the same PCB."""
    global files, report, R
    if not a.repour:
        return
    secondary = getfiles(a.repour, True)
    for ext in ("GTL", "G1", "G2", "GBL"):
        req(ext in secondary, ("repour missing layer", ext))
    original = files
    primary = report
    initial = R
    # For a partial receipt use the verified production drills as the reference.
    # In a full receipt also require outline and both drill files to agree.
    for ext in ("GKO", "PTH", "NPTH", "GTS", "GBS", "GTO", "GBO"):
        if ext in secondary:
            same(
                resolved_drawing(ext, secondary[ext])[0],
                resolved_drawing(ext, original[ext])[0],
                ("repour outline/drill/mask/silk change", ext),
            )
    R = initial / "repour"
    R.mkdir(parents=True, exist_ok=True)
    report = {
        "raw_sha256": sha(a.repour),
        "artwork": {},
        "physical_layers": sorted(secondary),
    }
    try:
        files = {**original, **secondary}
        report["fallback_from_primary"] = sorted(set(original) - set(secondary))
        for ext, s in files.items():
            if ext in ("GTP", "GBP"):
                if ext in secondary and rawfiles:
                    same(
                        resolved_drawing(ext, s)[0],
                        resolved_drawing(ext, rawfiles[ext])[0],
                        ("repour unfiltered paste vs original raw", ext),
                    )
                    report.setdefault("unfiltered_paste_matches_primary_raw", {})[
                        ext
                    ] = True
                # Raw paste contains unmounted positions and is never a fabrication stencil.
                continue
            report["artwork"][ext] = {
                "identical_no_comments": commands(ext, s)
                == commands(ext, origfiles[ext]),
                "selected_commands_match": resolved_drawing(ext, s)[0]
                == resolved_drawing(ext, origfiles[ext])[0],
            }
        drillcheck()
        tracks(files)
        nettest()
        for ext in ("GTL", "G1", "G2", "GBL"):
            normal = sh.union_all(
                [g for z in readart(ext, original).values() for g in z]
            )
            fresh = sh.union_all(
                [g for z in readart(ext, secondary).values() for g in z]
            )
            delta = normal.symmetric_difference(fresh).area
            req(delta < 0.00001, ("repour/primary copper XOR mm²", ext, delta))
            report["copper"][ext]["xor_vs_primary_mm2"] = delta
        report["result"] = "PASS"
    finally:
        primary["repour"] = report
        files = original
        report = primary
        R = initial


def write():
    (R / "result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, default=str)
        + "\n",
        encoding="utf-8",
    )


def main():
    setup()
    try:
        chkdesign()
        if not a.design_only:
            assemblage()
            compare_csv()
            zipcheck()
            drillcheck()
            pastecheck()
            tracks(files)
            nettest()
            check_repour()
        report["result"] = "PASS-DESIGN-ONLY" if a.design_only else "PASS"
        print(report["result"], report.get("warnings"))
    except Exception as error:
        report["result"] = "FAIL"
        report["error"] = str(error)[:450]
        raise
    finally:
        write()


if __name__ == "__main__":
    main()
