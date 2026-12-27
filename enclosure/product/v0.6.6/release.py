# /// script
# requires-python = ">=3.11"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Validate v0.6.6 locally, then optionally write three portable, verified archives.
Requires ffmpeg, ffprobe, pdfinfo and pdftotext. Does not download anything.
"""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED
import csv
import json
import math
import re
import subprocess
import sys
import tempfile

import openpyxl

import guide

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pcb_reference import source_sha256

ROOT = HERE.parents[2]
OUT = HERE / "output"
OLD = HERE.with_name("v0.6.5")
OPT = HERE / "optics"
DATA = OPT / "data"
BUY = HERE / "procurement"
PURCHASE = "LightRing-v0.6.6-purchase"
SKU = ("front", "button", "baffle", "upper", "rear-vent")
FAMILY = ("vent", "closed", "speaker")
STEM = "LightRing-ME-v0.6.6"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def parse(p):
    return json.loads(p.read_text(encoding="utf8"))


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


def checked_geometry(scene=None, fixtures=None):
    d = {f.stem: parse(f) for f in OUT.glob("*.json")}
    c = d["checks"]
    need(c["mechanical_version"] == "0.6.6" and c["pcb_version"] == "0.6.2", "version")
    prior = parse(OLD / "output/checks.json")
    need(
        len(c["locked_sources"]) == 4
        and c["locked_sources"] == prior["locked_sources"],
        "PCB lock",
    )
    for p, h in c["locked_sources"].items():
        need(source_sha256(p) == h, p)
    resolved = {}
    for report, start in [
        ("checks", OUT),
        ("adjust", OUT / "adjust"),
        ("aids", OUT / "tools"),
    ]:
        for rel, digest in d[report]["files_sha256"].items():
            p = start / rel
            need(not p.is_symlink() and sha(p) == digest and p not in resolved, p)
            resolved[p] = digest
    cad = {p for p in OUT.rglob("*") if p.suffix in (".step", ".stl")}
    need(
        cad == set(resolved)
        and Counter(p.suffix for p in cad) == {".step": 29, ".stl": 25},
        "CAD file roster",
    )
    for p in cad:
        if p.suffix == ".stl":
            with p.open("rb") as f:
                f.seek(80)
                n = int.from_bytes(f.read(4), "little")
            need(n > 0 and p.stat().st_size == 84 + 50 * n, p)
        if p.name in {
            "pcb-v0.6.2.step",
            "front.stl",
            "button.stl",
            "front.step",
            "button.step",
        }:
            need(sha(OLD / p.relative_to(HERE)) == resolved[p], p)
    e = c["envelope_mm"]
    need(
        e["body"] == 19.34
        and e["diameter"] == 80
        and e["exterior_bottom"] == -12
        and e["interior_floor"] == -8.60
        and e["battery_limit_xyz"] == [53, 34, 6]
        and e["battery_center_xy"] == [-1.25, 0.40],
        e,
    )
    need(c["lock"]["film_face_z_mm"] == -12, "flat retainer")
    q = [0, 0, 0]
    for v in FAMILY:
        a = c["variants"][v]
        fit = a["fit"]
        m = d["motion"]["variants"][v]
        evidence = d["proof"]["variants"][v]
        step = a["assembly_step"]
        need(
            step["valid"]
            and step["solids"]
            == evidence["solids"]
            == (873 if v == "speaker" else 867),
            v,
        )
        need(
            all(x["bodies"] == 4 for x in evidence["groups"].values())
            and len(evidence["groups"]) == 5,
            v + " materials",
        )
        need(
            evidence["symmetric_difference_vs_065_mm3"][
                "internal_to_cell_floor_except_bosses"
            ]
            == [0, 0],
            "battery cavity",
        )
        need(
            evidence["tip_to_seal_mm"] == 1.30
            and evidence["nominal_gross_extension_mm"] == 1.20,
            "screw tip",
        )
        need(
            a["unloaded_table_gap_at_film_mm"] == 2.35
            and a["seats"]["min_film_radial_land_at_025_mm"] > 1
            and a["seats"]["film_land_per_tape_mm2"] > 31,
            "retainer material",
        )
        identical = d["interfaces"]["unchanged_vs_065"][v]["identical"]
        need(
            {
                "leds",
                "pcb",
                "battery",
                "cell_terminations",
                "ntc_10k",
                "ntc_100k",
                "front",
                "button",
                "tube",
                "rt2",
            }
            <= set(identical),
            v + " references",
        )
        need(m["blocks"] == fit["collisions"] == 0, v + " collisions")
        for i, x in enumerate(
            [fit["pairs_checked"], fit["exact_intersections"], m["pairs"]]
        ):
            q[i] += x
        if scene:
            s = scene if v == "vent" else scene.with_name(scene.name + "-" + v)
            need(
                {f.stem: sha(f) for f in s.glob("*.stl")}
                == d["motion"]["scene_hashes"][v],
                v + " stale motion",
            )
    need(q == [2527, 444, 1734], q)
    need(c["variants"]["speaker"]["fit"]["clear_grille_channels"] == 5, "grille")
    need(
        d["proof"]["cradle"][-1]["holder_tray_clash_mm3"] > 0.10, "wrong jig must fail"
    )
    need(
        len(d["interfaces"]["light_well_offset_tests"]) == 6
        and d["interfaces"]["solid_head_envelopes"]["large"]["under_hood_mm"] == 0.74,
        "heads",
    )
    need(
        d["registration"]["board"]["leds"] == d["registration"]["board"]["caps"] == 76
        and d["registration"]["lower_solder_budget_mm"] > 0.31,
        "pad clearances",
    )
    need(
        d["motion"]["contact"]["section_samples"] == 3001
        and d["motion"]["contact"]["min_sampled_pcb_clearance_mm"] > 0.38,
        "snap test",
    )
    need(
        len(d["spring"]["mesh_runs"]) == 5
        and d["aids"]["variants"]["vent"]["seated_nut_end_gap_mm"] == 0.40,
        "springs or support",
    )
    for item in d["adjust"]["variants"].values():
        need(
            item["outside_four_seats_mm3"] < 1e-5
            and item["unchanged_gap_to_upper_mm"] == 0.40,
            "trim changes unapproved geometry",
        )
    tol = d["tolerances"]
    bolts = tol["bolts"]["broad"]
    need(
        bolts["corners"] == 256
        and bolts["cradle_states"] == 512
        and bolts["cannot_start_without_cradle"] == 78
        and bolts["thread_beyond_nut_mm"] == [0.36, 2.04]
        and bolts["tip_to_bowed_film_mm"] == [0.47, 1.93]
        and bolts["below_trial_goals"] == 0,
        "joint extremes",
    )
    need(
        tol["stack"]["broad"]["hard_hit"] == 0
        and tol["stack"]["broad"]["target_10_to_25"] == 144
        and tol["stack"]["broad"]["no_preload"] == 128,
        "foam extremes",
    )
    need(
        [
            tol["latch"][name]["failed_2kPa_1g_duct_20mN"]
            for name in ("trial_moderate", "common_first_020_moderate", "loose")
        ]
        == [0, 2, 138],
        "snap sensitivity",
    )
    layers = d["layers"]
    by_stl = (
        layers["contours"]
        | layers["additional"]
        | {k: x["layers"] for k, x in d["adjust"]["variants"].items()}
    )
    need(set(by_stl) == {p.stem for p in cad if p.suffix == ".stl"}, "missing layers")
    need(
        all(x["one_body"] and x["closed_sections"] > 0 for x in by_stl.values())
        and sum(x["closed_sections"] for x in by_stl.values()) == 1649,
        "open slices",
    )
    need(
        layers["trial_button"]["switch_gaps"]["button"] == 0
        and layers["trial_z_mm"]["screw_to_flat_film"] == 1.34
        and layers["recommended_trial"]["foam_stack"] == 0.8,
        "selected layer combination",
    )
    need(
        len(d["fdm"]["rear"]) == 3
        and all(len(x["clips"]) == 3 for x in d["fdm"]["rear"].values()),
        "missing FDM latch data",
    )
    if scene:
        need(fixtures, "supply tool scene")
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(HERE / "viewer/check_preview.py"),
                str(scene),
                str(HERE / "preview/assembly.html"),
                "--fixtures",
                str(fixtures),
            ],
            check=True,
        )
    print(
        "CAD: 4 locked inputs, 54 native outputs, 3 assemblies, 1649 sections, pairs", q
    )
    return d, cad


def check_light(d, scene=None):
    c = d["checks"]
    q, s, t = (parse(DATA / (name + ".json")) for name in ("new", "sweep", "trim"))
    need(
        q["geometry"]["lock"] == c["lock"] and q["geometry"]["variant"] == "vent",
        "optical source",
    )
    need(
        q["cpl"] == c["locked_sources"]["hardware/lceda/verification/placements.csv"],
        "optical placement revision",
    )
    if scene:
        need(q["scene"] == sha(scene / "scene.json"), "optical scene")
    need(
        len(q["mesh"]) == 15
        and all(
            h == d["motion"]["scene_hashes"]["vent"][name]
            for name, h in q["mesh"].items()
        ),
        "optical meshes",
    )
    for name, h in q["results"].items():
        need(h == sha(DATA / name), name)
    for name, h in q["reference"].items():
        need(h == sha(OLD / "optics/data" / name), name)
    need(
        q["driver"] == sha(OPT / "simulate.py")
        and q["transport"]
        == s["transport"]
        == t["transport"]
        == sha(OPT / "trace.cpp"),
        "tracer mismatch",
    )
    need(
        s["sweep"] == sha(OPT / "sweep.py")
        and s["raw"] == sha(DATA / "sweep.npz")
        and t["baseline"] == sha(DATA / "sweep.json"),
        "sweep mismatch",
    )
    need(
        t["driver"] == sha(OPT / "trim.py")
        and t["raw"] == sha(DATA / "trim.npz")
        and t["nominal"] == s["base"] == sha(DATA / "new.json"),
        "trim mismatch",
    )
    for name, files in t["inputs"].items():
        p = (
            OUT / "stl/baffle.stl"
            if name == "nominal"
            else OUT / "adjust" / ("baffle-" + name + ".stl")
        )
        need(sha(p) == files["print"], p)
    rows = table(DATA / "new.csv")[1:]
    for name in q["cases"]:
        led = [r[1] for r in rows if r[0] == name]
        need(
            sorted(led) == ["D" + str(v) for v in range(101, 177)], "LED group " + name
        )
    need(all(int(r[4]) == sum(map(int, r[5:15])) for r in rows), "photon balance")
    counts = (
        sum(int(r[4]) for r in rows),
        len(s["changes"]) * s["samples_per_led"] * 76,
        len(t["inputs"]) * t["samples_per_led"] * 76,
    )
    need(
        counts == (30768000, 72960000, 36480000)
        and len(table(DATA / "trim.csv")) == 126,
        "trace count",
    )

    def probe(name):
        return json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=width,height,codec_name,nb_frames,avg_frame_rate,duration",
                    "-of",
                    "json",
                    str(name),
                ],
                text=True,
            )
        )["streams"]

    v = OPT / "light.mp4"
    streams = probe(v)
    need(len(streams) == 1, "unexpected soundtrack")
    u = streams[0]
    need(
        [u[k] for k in ["width", "height", "codec_name", "avg_frame_rate", "nb_frames"]]
        == [1920, 1080, "h264", "50/1", "1600"]
        and float(u["duration"]) == 32,
        "MP4 format",
    )
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-xerror",
            "-i",
            str(v),
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    print(
        "Optics:", sum(counts), "packets, 76 LED fields per case, 32 s fully decoded."
    )


def check_shopping():
    p = parse(BUY / "catalog.json")
    x = BUY / (PURCHASE + ".xlsx")
    pdf = BUY / (PURCHASE + ".pdf")
    computed = openpyxl.load_workbook(x, data_only=True)
    original = openpyxl.load_workbook(x, data_only=False)
    need(len(computed.sheetnames) == 4, "procurement tabs")
    links = []
    formulas = 0
    for s in original:
        for row in s:
            for cell in row:
                if cell.hyperlink:
                    links.append(cell.hyperlink.target)
                if cell.data_type == "f":
                    formulas += 1
                    v = computed[s.title][cell.coordinate]
                    need(v.value is not None and v.data_type != "e", v)
    need(formulas == 42 and len(links) == 31, "recalculate workbook")

    def run(*cmd):
        return subprocess.check_output(cmd, text=True)

    pdf_urls = [
        line.split()[-1]
        for line in run("pdfinfo", "-url", str(pdf)).splitlines()
        if "Annotation" in line
    ]
    need(
        Counter(links) == Counter(pdf_urls) and len(set(links)) == 17,
        "PDF or XLSX sources",
    )
    content = run("pdftotext", "-layout", str(pdf), "-")
    need(
        content.count("\f") == 4
        and all(x in content for x in ("45.18", "217.45", "0.24", "0.20", "0.10"))
        and "###" not in content,
        "PDF pages or stale data",
    )
    a = computed["打样预算"]
    need(
        [a[cell].value for cell in ("B4", "E4", "J4", "E14", "E15", "E16")]
        == [5, 45.18, 9.036, 5, 35.88, 9.3],
        "purchase budget",
    )
    b = computed["打印与工具"]
    need(b["E12"].value == 25 and b["F12"].value == 217.45, "print quantities or mass")
    spec = parse(OUT / "checks.json")
    mass = sum(spec["printed"][k]["stl"]["volume_mm3"] for k in SKU) * 1.27 * 5 / 1000
    need(abs(b["F12"].value - mass) < 0.005, "material estimate")
    rows = table(BUY / "purchase.csv")[1:]
    need(len(rows) == len(p["items"]) == 7 and p["units"] == 5, "seven lines")
    total = Decimal(0)
    for r, item in zip(rows, p["items"]):
        (
            key,
            name,
            description,
            unit,
            per,
            spare,
            yield_per_pack,
            minimum,
            price,
            state,
            note,
        ) = item
        qty = max(minimum, math.ceil((5 * per + spare) / yield_per_pack))
        amount = Decimal(str(price)) * qty
        need(
            r[:3] == [key, name, description]
            and int(r[4]) == per * 5
            and int(r[8]) == qty
            and Decimal(r[11]) == amount
            and r[14] in links,
            key,
        )
        total += amount
    need(total == Decimal("45.18"), total)
    log = table(HERE / "trial.csv")
    need(
        len(log) == 78
        and len({r[0] for r in log}) == 78
        and all(len(r) == 13 and not any(r[5:]) for r in log[1:]),
        "trial sheet",
    )
    print(
        "Procurement: 7 lines,",
        total,
        "CNY, 31 links, 42 cached formulas and 77 blank acceptance checks per unit.",
    )


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if "id" in props:
            need(props["id"] not in self.anchors, ("duplicate ID", props["id"]))
            self.anchors.add(props["id"])
        for key in ("href", "src", "poster"):
            if key in props:
                self.links.append((tag, props[key]))


md_pattern = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")


def files():
    paths = [
        p
        for p in HERE.rglob("*")
        if p.is_file()
        and not any(
            x.startswith(".") or x == "__pycache__" for x in p.relative_to(HERE).parts
        )
    ]
    need(all(not p.is_symlink() for p in paths), "symlink in package")
    return sorted(paths)


def validate_pages():
    need(
        guide.stamp() in (HERE / "manual.html").read_text(),
        "run guide.py after doc changes",
    )
    docs = {}
    for name in (
        "index.html",
        "manual.html",
        "measure.html",
        "preview/assembly.html",
        "film/index.html",
        "optics/bench.html",
    ):
        p = HERE / name
        doc = Page()
        doc.feed(p.read_text(encoding="utf8"))
        doc.close()
        docs[p] = doc
    total = 0
    for p, x in docs.items():
        for tag, url in x.links:
            u = urlsplit(url)
            if u.scheme == "https":
                need(tag == "a", url)
                continue
            if u.scheme in ("data", "blob"):
                continue
            need(not u.scheme and not u.netloc and not u.path.startswith("/"), url)
            target = (p.parent / unquote(u.path)).resolve() if u.path else p
            need(target.exists() and target.is_relative_to(HERE), (p, url))
            if u.fragment:
                need(
                    target in docs and unquote(u.fragment) in docs[target].anchors,
                    (p, url),
                )
            total += 1
    print("Web:", total, "offline links and anchors checked.")


def kit():
    data = {}
    for p in files():
        rel = p.relative_to(HERE).as_posix()
        raw = p.read_bytes()
        if p.suffix == ".md":

            def repl(m):
                title, url = m.groups()
                u = urlsplit(url)
                if u.scheme == "https":
                    return m[0]
                target = (p.parent / unquote(u.path)).resolve()
                need(target.exists() and target.is_relative_to(ROOT), url)
                if target.is_relative_to(HERE):
                    return m[0]
                return (
                    title + "（完整仓库 " + target.relative_to(ROOT).as_posix() + "）"
                )

            raw = md_pattern.sub(repl, raw.decode("utf8")).encode("utf8")
        data[rel] = raw
    # Keep all CAD, software, pictures and numbers unchanged. Source-only
    # Markdown links into earlier repository revisions become plain paths.
    stamp = sha256(b"".join(data[k] for k in guide.DOCS)).hexdigest().encode()
    data["manual.html"] = data["manual.html"].replace(guide.stamp().encode(), stamp)
    data["先读.txt"] = (
        "LIGHT RING   /   结构 v0.6.6    +    PCB v0.6.2\n\n"
        "完整解压后，双击 index.html 开始。不要在压缩包内直接打开网页。\n"
        "离线手册 manual.html    三维装拆 preview/assembly.html    四孔选配 measure.html\n"
        "分步装配 film/index.html    直接播放 film/assembly.mp4    中文字幕 film/assembly.zh-CN.srt\n"
        "备料采购 procurement/    打印卡 print.txt    首件记录 trial.csv\n"
        "光学对照 optics/bench.html    灯效短片 optics/light.mp4\n"
        "整机与单件 output/step/    打印件 output/stl/    工装及短键帽 output/tools/\n"
        "四种备用平座高度 output/adjust/    各项检查 output/*.json\n\n"
        "默认普通通风版，先装一套。螺钉原长使用。不可混用旧底座。\n"
        "五件正式件每台各一件。工具、试片和替换件不计入本体。\n"
        "本包离线查阅无需安装软件，STEP 或 STL 需 CAD 或切片器。外部购买链接需联网。\n"
        "重建与复算需完整项目。跨版本资料在 Markdown 中标为原仓库路径。\n"
        "本版没有修改电子生产资料、采购或下单。请先实测合盖、软垫反力和温升。\n"
    ).encode()
    return data


def classify(p):
    s = p.stem
    if s.startswith("light-ring-"):
        return "00-总装"
    if s.startswith("pcb-"):
        return "00-主板参考"
    if s.startswith("test-"):
        return "01-试片/" + (
            "底座首层024"
            if s in ("test-latch-rear", "test-stack-rear", "test-nut-fit")
            else "其他首层020"
        )
    if s in ("cradle", "lift"):
        return "02-工装"
    if s in SKU:
        return "03-通风主版/" + ("底座首层024" if s == "rear-vent" else "其他首层020")
    if s.startswith("rear-"):
        return "04-备选/底座首层024"
    if s.startswith("button-minus-"):
        return "04-备选/短键帽"
    if s.startswith("baffle-"):
        return "04-备选/下架调节"
    need(s == "spacer", s)
    return "05-仅作量规"


def parts(cad, ext):
    data = {
        classify(p) + "/" + p.name: p.read_bytes()
        for p in sorted(cad)
        if p.suffix == "." + ext
    }
    need(len(data) == (29 if ext == "step" else 25), "duplicate export")
    a = (
        "00-总装内的 light-ring-vent.step 为首选。总装暗扣已锁定，单件为自由状态。\n00-主板参考为装配用三维模型，不作电子生产数据。\n"
        if ext == "step"
        else "打印文件单位 mm，已按打印朝向落床，100% 导入。\n"
    )
    data["先读.txt"] = (
        "Light Ring 结构 v0.6.6    /    "
        + ext.upper()
        + "\n\n"
        + a
        + "01  局部试件 9 个，先各一份。\n"
        "02  整批共用 cradle 一件，lift 三件。\n"
        "03  默认只做 rear-vent、front、button、baffle、upper，首件每种各一件。\n"
        "04  备用件仅按需要替换相应单件，底座、下架和键帽每台分别只装一件。\n"
        "05  spacer 仅作量规，装机请用外购 2.5×5×0.50 硬质绝缘平垫。\n\n"
        "024 表示首层 0.24 mm，020 表示首层 0.20 mm，后续均 0.10 mm。\n"
        "先读 print.txt，再核对实物、切片路径与局部试件。勿将所有文件批量打印。\n"
        "原长 M2×12 黄铜半圆头内六角，配本版底座。未进行实物验证。\n"
    ).encode()
    for rel in (
        "print.txt",
        "trial.csv",
        "preview/overview.png",
        "preview/mount.png",
        "preview/pads.png",
        "preview/tools.png",
        "preview/fit.png",
        "procurement/" + PURCHASE + ".pdf",
    ):
        data[rel] = (HERE / rel).read_bytes()
    return data


def package(destination, mode, items):
    name = STEM + "-" + mode
    sums = {rel: sha256(value).hexdigest() for rel, value in sorted(items.items())}
    items["SHA256SUMS.txt"] = "".join(
        h + "  " + k + "\n" for k, h in sums.items()
    ).encode("utf8")
    with tempfile.TemporaryDirectory(dir=destination) as td:
        out = Path(td) / (name + ".zip")
        with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
            for rel, raw in sorted(items.items()):
                need(
                    not PurePosixPath(rel).is_absolute()
                    and ".." not in PurePosixPath(rel).parts,
                    rel,
                )
                z.writestr(name + "/" + rel, raw)
        with ZipFile(out) as z:
            need(
                len(z.infolist()) == len(items) and z.testzip() is None,
                "corrupt archive",
            )
            lines = z.read(name + "/SHA256SUMS.txt").decode().splitlines()
            need(len(lines) == len(items) - 1, "incomplete digest")
            for line in lines:
                digest, rel = line.split("  ", 1)
                need(sha256(z.read(name + "/" + rel)).hexdigest() == digest, rel)
        target = destination / out.name
        out.replace(target)
    print(target.name, len(items), "files", target.stat().st_size, "bytes", sha(target))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene", type=Path, help="Newly generated vent scene")
    ap.add_argument(
        "--fixtures", type=Path, help="Assembly-frame lift and cradle from aids.py"
    )
    ap.add_argument(
        "--out", type=Path, help="Optional output directory outside repository"
    )
    args = ap.parse_args()
    validate_pages()
    subprocess.run([sys.executable, "-B", str(HERE / "film/verify.py")], check=True)
    check_shopping()
    d, cad = checked_geometry(args.scene, args.fixtures)
    check_light(d, args.scene)
    if args.out:
        need(args.scene and args.fixtures, "Full scene required for packaging")
        out = args.out.resolve()
        need(not out.is_relative_to(ROOT), "Build outside repository")
        out.mkdir(parents=True, exist_ok=True)
        package(out, "print", parts(cad, "stl"))
        package(out, "step", parts(cad, "step"))
        package(out, "kit", kit())
