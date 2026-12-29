"""Recheck a local Light Ring v0.6.10 kit. No upload, printing or order operations."""

import argparse
import csv
import json
import os
import re
import hashlib
import sys
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, unquote
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ME = HERE.relative_to(ROOT)
TH = Path("docs/thermal-assembly-v0.6.10")
OUT = HERE / "output"
FW = ROOT / "firmware"
VERSION = "LightRing-v0.6.10"
PARTS = set("rear-closed front button baffle upper".split())
TOOLS = {"cradle", "receiver", "lift"}
SEPARATE_REPORTS = ("optics", "production")
CORE_HASH = "ac0c68a500357a7ac6266f27e2ee200f8fd07fc9431071d2594e5d3770ecd2bf"

# bench.fingerprint() for this release. The numerical summary can be
# identical across versions while the thermal model inputs have changed.
THERMAL_SIGNATURE = "c8e47b2bca019f0e8b31bd56755d31d28e5f29f7b49937ee5abbab0b297c88e3"

# Use the same locked KiCad member as the mechanical generator. The historic
# filename in checks.json is a manifest key, not the top-level KiCad project.
sys.path.insert(0, str(HERE.parent))
from pcb_reference import ARCHIVE, PCB_KEY, source_sha256  # noqa: E402


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(p):
    assert p.is_file() and not p.is_symlink(), p
    return sha(p.read_bytes())


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def matches(folder, records):
    for k, v in records.items():
        assert digest(folder / k) == v, k


def inputs(scene, fixtures):
    cad = load(OUT / "checks.json")
    fit = load(OUT / "fit.json")
    motion = load(OUT / "motion.json")
    edge = load(OUT / "edge-check.json")
    assert cad["mechanical_version"] == fit["version"] == "0.6.10"
    assert cad["pcb_version"] == fit["board_version"] == "0.6.10"
    assert cad["variant"] == edge["variant"] == "closed"
    original = ROOT / "enclosure/product/v0.6.8/output/checks.json"
    # All four manufacturing inputs must match the current CAD record.
    assembly = load(HERE / "assembly-D.json")
    assert assembly["variant"] == VERSION.removeprefix("LightRing-") + "-D"
    assert digest(OUT / "checks.json") == assembly["cad_checks_sha256"]
    locked = assembly["locked_sources"]
    assert locked == cad["locked_sources"]
    assert locked["hardware/lceda/verification/placements.csv"] == cad["source"]["placements_sha256"]
    assert len(locked) == 4 and PCB_KEY in locked
    for key, expected in locked.items():
        source = ARCHIVE if key == PCB_KEY else ROOT / key
        assert not source.is_symlink() and source_sha256(key) == expected, key
    assert len(cad["files_sha256"]) == 54
    matches(OUT, cad["files_sha256"])
    matches(OUT, fit["evidence"])
    assert (
        len(cad["scene_sha256"]) == 48 and motion["scene_sha256"] == cad["scene_sha256"]
    )
    matches(scene, cad["scene_sha256"])
    linked = load(scene / "scene.json")
    assert not linked["vents"] and linked["variant"] == "closed"
    assert linked["mechanical_version"] == linked["pcb_version"] == cad["mechanical_version"]
    assert edge["mechanical_version"] == edge["pcb_version"] == cad["mechanical_version"]
    # Every mechanical clearance is tied to this scene and this board,
    # including the backside legend and the 250 fitted placements.
    edge_sources = {
        k: h for k, h in cad["scene_sha256"].items() if k.endswith(".stl")
    }
    for path, expected in locked.items():
        if path.endswith(("-Gerber.zip", "placements.csv")):
            edge_sources[Path(path).name] = expected
    assert len(edge_sources) == 49 and edge["source_sha256"] == edge_sources
    assert (
        linked["cell_center_xyz_mm"]
        == fit["stack"]["new_centre_mm"]
        == [-1.25, 0.4, -5.35]
    )
    assert (
        len(linked["leds"]) == cad["source"]["led_count"] == 76
        and len(linked["feet"]) == 4
    )
    assert len(linked["edge_angles_deg"]) == 4 and linked["table_z_mm"] == -12.5
    if original.is_file():
        old = load(original)
        prior = old["scene_sha256"]
        now = cad["scene_sha256"]
        assert set(prior) - set(now) == {
            "copper.stl",
            "rim_seat.stl",
            "rim_bond.stl",
            "cu_finish.stl",
            "cu_barrier.stl",
        }
        assert not set(now) - set(prior)
        assert set(k for k in now if now[k] != prior[k]) == {"scene.json", "rear.stl"}
        # The four historic pre-D inputs remain frozen, including their old
        # paths. Their digest differs from the current D manufacturing hashes.
        legacy_inputs = json.dumps(old["locked_sources"], sort_keys=True).encode()
        assert sha(legacy_inputs) == "7eec147167adb937f7e8ceb5b4dd0389e6d3be5aa2a2d4c30474edb66ed1837a"
        assert cad["locked_sources"][PCB_KEY] == old["locked_sources"][PCB_KEY]
        assert cad["source"]["led_count"] == old["source"]["led_count"]
        assert cad["source"]["corrected_xy_angle"] == old["source"]["corrected_xy_angle"]
        assert cad["cell_leads"] == old["cell_leads"]
    assert len([k for k in cad["scene_sha256"] if k.endswith(".stl")]) == 47
    assert {f.stem for f in fixtures.glob("*.stl")} == TOOLS | {"packing"}
    matches(fixtures, edge["handling"]["fixtures_sha256"])
    assert set(cad["printed"]) == PARTS
    for k, v in cad["printed"].items():
        assert v["stl"]["watertight"] and v["step"]["valid"], k
    assert {p.stem for p in (OUT / "stl").glob("*.stl")} == PARTS
    assert {p.stem for p in (OUT / "tools").glob("*.stl")} == TOOLS
    assert {p.stem for p in (OUT / "step").glob("*.step")} == PARTS | {
        "pcb-v0.6.10",
        "light-ring-closed",
    }
    assert cad["pcb_step"]["valid"] and cad["pcb_step"]["solids"] == 834
    for part, label in (
        ("pcb-v0.6.10", b"Light Ring PCB v0.6.10 reference"),
        ("light-ring-closed", b"Light Ring ME v0.6.10 - closed resin base"),
    ):
        data = (OUT / "step" / (part + ".step")).read_bytes()
        assert data.count(label) == 5, part
    asm = cad["assemblies"]["light-ring-closed"]
    assert asm["valid"] and asm["size_mm"] == [84, 84, 20.84]
    assert fit["step"]["solids"] == asm["solids"] == 879
    assert fit["step"]["groups"] == asm["groups"] == 47
    assert len(rows(HERE / "BOM.csv")) == 22
    measurements = rows(HERE / "acceptance.csv")
    assert len(measurements) == 30 and all(x["结论"] == "待验" for x in measurements)
    section = fit["housing"]
    assert (
        section["solid_center_witness_diameter_mm"] == 50
        and section["deck_thickness_mm"] == 3.4
    )
    assert (
        section["closed"]["vents"] == []
        and section["closed"]["projected_slot_area_total_mm2"] == 0
    )
    assert section["foot_standoff_mm"] == 0.50 and section["tape_to_table_mm"] == 0.35
    assert section["plain_symmetric_difference_mm3"] == [0, 0]
    stack = fit["stack"]
    assert stack["limits_mm"] == [53, 34, 6] and stack["free_mm"] == 0.65
    assert (
        abs(
            stack["free_mm"]
            - stack["assumed_extra_thickness_mm"]
            - stack["z_budget_mm"]
            - 0.15
        )
        < 1e-7
    )
    assert (
        stack["south_055_witness_mm3"] > 0 and stack["too_thick_witness_clash_mm3"] > 0
    )
    wiring = fit["wiring"]
    assert wiring["rt2"]["envelope_only"] and wiring["rt2"]["terminal_contact"]
    assert round(wiring["rt2"]["wire_to_wire_mm"], 3) == 0.137
    assert round(wiring["rt2_to_case_derated_mm"], 3) == 0.604
    asm = fit["assembly"]
    assert (
        asm["assembly_pairs"],
        asm["including_functional_envelopes"],
        asm["booleans_including_functional"],
        asm["interferences"],
    ) == (945, 1007, 185, 0)
    assert asm["threshold_mm3"] == 1e-5 and asm["usb_offset_to_case_min_mm"] > 0.15
    assert motion["pairs"] == 1453 and motion["blocks"] == 0
    assert len(motion["contact"]["states"]) == 32
    assert motion["contact"]["min_sampled_pcb_clearance_mm"] > 0.767
    assert fit["loading"]["retained_tab_to_lid_negative_mm3"] > 1
    limits = fit["upper_checks"]["fastener_and_pad_corners"]
    assert limits["unselected"]["foam"]["hard_hit"] == 212
    assert limits["unselected"]["bolt"]["accepted_start_and_end"] == 500
    assert limits["inspected"]["foam"]["hard_hit"] == 0
    assert limits["inspected"]["bolt"]["accepted_start_and_end"] == 512
    assert limits["inspected"]["foam"]["target_10_to_25"] == 256
    assert limits["nominal"]["foam"]["compression_percent"] == [17.5, 17.5]
    rays = rows(OUT / "walls.csv")
    assert (
        len(rays) == 8
        and sum(int(r["rays"]) for r in rays) == fit["wall_rays"] == 4839243
    )
    assert (
        len(edge["segments"]) == 4
        and abs(edge["total"]["total_uL"] - 74.897454) < 0.0001
    )
    art = load(OUT / "drawings/checks.json")["files"]
    assert len(art) == 3
    for k, v in art.items():
        assert (
            v["contours"] == 1
            and digest(OUT / "drawings" / (k + ".dxf")) == v["sha256"]
        )
    for name, key in (("tag.json", "current"), ("tag-archive.json", "original")):
        assert digest(ROOT / TH / "inputs" / name) == assembly[key + "_tag_sha256"]
    matches(ROOT, load(ROOT / TH / "inputs/tag.json"))
    fw_manifest = FW / "validation-v0.6.10/assembly-D-inputs.sha256"
    assert digest(fw_manifest) == CORE_HASH
    source = {
        k: v
        for v, k in (r.split("  ", 1) for r in fw_manifest.read_text().splitlines())
    }
    assert len(source) == 42
    matches(FW, source)
    print(
        "Verified 54 CAD files, 3 DXFs, 47 meshes, 4 placements for feet, 4 bridges,",
        len(locked),
        "board source files, housing, motion, tolerance witnesses and 42 firmware inputs.",
    )
    return cad, source


def checked_results():
    p = ROOT / TH / "reference"
    audit = load(p / "audit.json")
    assert audit["signature"] == THERMAL_SIGNATURE, "Thermal archive needs rebuilding"
    assert (audit["scenarios"], audit["checks"], audit["fields"]) == (60, 30, 16)
    assert audit["steps"] >= 300000 and max(audit["errors"].values()) < 1e-5
    results = {r["case"]: r for r in rows(p / "summary.csv")}
    resolution = rows(p / "resolution.csv")
    cases = results.keys() | {r["case"] for r in resolution}
    assert len(results) == 60 and len(resolution) == 30 and len(cases) == 90
    for k, expected in {
        "desk": 33.62,
        "under": 36.82,
        "t35": 37.17,
        "uncal35": 39.27,
        "t35under": 38.51,
        "late35low": 39.40,
        "plug": 32.66,
        "t40": 40.82,
    }.items():
        assert round(float(results[k]["cell_C"]), 2) == expected, k
    assert float(results["desk"]["medium_timeout_s"]) == 900
    assert float(results["t35"]["dim_timeout_s"]) == 302.1
    with ZipFile(p / "histories.zip") as archive:
        assert len(archive.namelist()) == 107 and archive.testzip() is None
        history = json.loads(archive.read("reports.json"))
        assert history.keys() == cases
        for case, record in history.items():
            assert record["signature"] == THERMAL_SIGNATURE and record["id"] == case
            assert case + ".csv" in archive.namelist(), case
    version = VERSION.removeprefix("LightRing-")
    for path in (
        HERE / "index.html",
        HERE / "inspection.pdf",
        HERE / "preview/assembly.html",
        HERE / "gauges.html",
        ROOT / TH / "index.html",
        ROOT / TH / "README.md",
    ):
        assert path.stat().st_size > 1000
        if path.suffix == ".pdf":
            # inspection.cjs prints a Chromium PDF with a UTF-16BE title.
            title = re.search(rb"/Title\s*<([0-9A-Fa-f]+)>", path.read_bytes())
            assert title and bytes.fromhex(title[1].decode()).decode("utf-16").startswith(
                "Light Ring " + version + " "
            ), path
        else:
            text = path.read_text(encoding="utf-8")
            title = (
                text.split("<title>", 1)[1].split("</title>", 1)[0]
                if path.suffix == ".html"
                else text.splitlines()[0]
            )
            assert version in title, path
            if path == ROOT / TH / "index.html":
                payload = text.split('<script id="dataset" type="application/json">', 1)[1]
                dashboard = json.loads(payload.split("</script>", 1)[0])
                assert not dashboard["preview"] and dashboard["audit"] == audit
                assert dashboard["cases"].keys() == results.keys()
    print("Thermal archive and main references checked.", audit["steps"], "steps.")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out = []

    def handle_starttag(self, tag, attrs):
        self.out.extend(v for k, v in attrs if k in {"href", "src"} and v)


def check_links(mapping):
    paths = set(mapping)
    folders = {a.as_posix() for k in paths for a in PurePosixPath(k).parents}
    count = 0
    for k, src in mapping.items():
        if not k.endswith((".md", ".html")):
            continue
        body = src.decode() if isinstance(src, bytes) else src.read_text()
        if k.endswith(".md"):
            refs = re.findall(r"\]\(([^)]+)\)", body)
        else:
            doc = Links()
            doc.feed(body)
            refs = doc.out
        for ref in refs:
            if ref.startswith(("#", "data:")):
                continue
            parts = urlsplit(ref)
            if parts.scheme in ("https", "http"):
                continue
            assert not parts.scheme and not parts.netloc, (k, ref[:160])
            if parts.path:
                path = (
                    (ROOT / PurePosixPath(k).parent / unquote(parts.path))
                    .resolve()
                    .relative_to(ROOT)
                    .as_posix()
                )
                assert path in paths or path in folders, (k, ref, path)
                count += 1
    print(count, "local document links resolved in full kit.")


def tree(root):
    for p in sorted(root.rglob("*")):
        if any(
            i.startswith(".") or i == "__pycache__" for i in p.relative_to(root).parts
        ):
            continue
        if p.is_symlink():
            raise ValueError("Use regular files only")
        if p.is_file():
            yield p


def files(scene, fixtures, cad, application):
    rootfiles = {}

    def add(path, name=None):
        assert path.is_file() and not path.is_symlink(), path
        key = name or path.relative_to(ROOT).as_posix()
        assert key not in rootfiles
        rootfiles[key] = path

    allow = {
        ".py",
        ".c",
        ".cpp",
        ".js",
        ".cjs",
        ".txt",
        ".json",
        ".html",
        ".in",
        ".png",
        ".css",
        ".svg",
        ".csv",
        ".md",
        ".pdf",
        ".dxf",
        ".step",
        ".stl",
        ".npz",
        ".zip",
    }
    for base in (HERE, ROOT / TH):
        for p in tree(base):
            # Published separately, including their own diagnostics and evidence.
            if base == HERE and p.relative_to(HERE).parts[0] in SEPARATE_REPORTS:
                continue
            assert p.suffix in allow, p
            if p.suffix in (".zip", ".pdf"):
                assert p.name in ("histories.zip", "inspection.pdf"), p
            if p.suffix in (".stl", ".step", ".dxf"):
                assert p.is_relative_to(OUT)
                assert (
                    p.suffix == ".dxf"
                    or p.relative_to(OUT).as_posix() in cad["files_sha256"]
                )
            add(p)
    # Keep relative links in the repository. Only the standalone kit points
    # to the two separately published reports on GitHub.
    for page in (HERE / "README.md", ROOT / TH / "README.md"):
        text = page.read_text(encoding="utf-8")
        for folder in SEPARATE_REPORTS:
            report = HERE / folder / "README.md"
            rel = Path(os.path.relpath(report, page.parent)).as_posix()
            marker = f"]({rel})"
            if marker in text:
                assert report.is_file() and not report.is_symlink(), report
                url = "https://github.com/vegure/light-ring/blob/main/" + report.relative_to(ROOT).as_posix()
                text = text.replace(marker, f"]({url})")
        rootfiles[page.relative_to(ROOT).as_posix()] = text.encode("utf-8")
    for k in application:
        add(FW / k)
    for k in [
        "test/CMakeLists.txt",
        "test/test_core.c",
        "sdkconfig.led-test",
        "sdkconfig.speaker",
        "sdkconfig.voice",
        "VALIDATION-v0.6.10.md",
        "README.md",
    ]:
        add(FW / k)
    for p in tree(FW / "validation-v0.6.10"):
        assert p.suffix in (".txt", ".md", ".c", ".sha256")
        add(p)
    for k in (
        "enclosure/product/pcb_reference.py",
        "hardware/lceda/assembly/charge.md",
        "hardware/lceda/assembly/rt2.md",
        "hardware/lceda/assembly/rt2.svg",
        "hardware/lceda/verification/placements.csv",
        "hardware/lceda/release/LightRing-v0.6.10-Gerber.zip",
        "hardware/lceda/LightRing-v0.6.10/pcb/light-ring.epcb2",
        "hardware/lceda/baseline/LightRing-v0.6-KiCad.zip",
        "hardware/lceda/LightRing-v0.6.10/sch/light-ring-power/light-ring-power.esch2",
        "docs/power-v0.6.10/spots.json",
        "voice-gateway/README.md",
    ):
        add(ROOT / k)
    for n in cad["scene_sha256"]:
        add(scene / n, "assembly-mesh/scene/" + n)
    for n in sorted(TOOLS | {"packing"}):
        add(fixtures / (n + ".stl"), "assembly-mesh/fixtures/" + n + ".stl")
    rootfiles["assembly-mesh/README.txt"] = (
        "v0.6.10  装配坐标网格，只用于三维预览和几何复核。禁止作为打印模型。\n"
        "packing.stl 是试装时临时薄片的通道示意。正式打印取 enclosure/product/v0.6.10/output/stl 内的五个自由态单件。\n"
    ).encode()
    rootfiles["index.html"] = (
        '<!doctype html><html lang="zh-CN"><meta charset=utf-8><title>Light Ring · v0.6.10</title>'
        + '<meta http-equiv="refresh" content="0;url='
        + ME.as_posix()
        + '/index.html">'
        + '<p><a href="'
        + ME.as_posix()
        + '/index.html">打开 Light Ring v0.6.10 装配与热仿真</a></p></html>'
    ).encode()
    rootfiles["README.txt"] = (
        "Light Ring  /  v0.6.10  ·  PCB v0.6.10\n"
        "请完整解压，双击 index.html。结构和热模型随包提供，询价与光仿真资料在项目主页单列。\n"
        "打印只取 enclosure/product/v0.6.10/output/stl 的五件，单位 mm。工装、分档备件、试片另选。\n"
        "assembly-mesh 仅供回读。总装 STEP、三维与试装路径参见结构目录。\n"
        "先做无电假包试装。夹持、寿命余量和充电仍须验证，热结果是仿真值。\n"
        "随包附固件源码、编译检查及装配 D 热模型的核验输入。未附烧录镜像。\n"
        "硬件目录用于核对板层和电源。投产须从仓库取同一提交的完整生产包，勿混用历史 KiCad 基准。\n"
        "可用 shasum -a 256 -c SHA256SUMS 复核，再在结构目录运行 python3 release.py。\n"
    ).encode()
    return rootfiles


def split():
    def sel(group, ext):
        return {
            p.relative_to(OUT).as_posix(): p
            for p in sorted((OUT / group).glob("*." + ext))
        }

    sla = {p.name: p for p in sorted((OUT / "stl").glob("*.stl"))}
    assert len(sla) == 5
    sla["print.txt"] = HERE / "print.txt"
    step = sel("step", "step") | sel("reference", "step")
    assert len(step) == 13
    step["README.txt"] = (
        "v0.6.10  封闭塑料底座，单位 mm。整机为 step/light-ring-closed.step。\n"
        "板模型只用于机械装配。reference 中的接口、包络与裁片用于核查，不是硬质打印件。\n"
        "不可把装配体合并送印。请另用 SLA 包或 output/stl 的五个自由态 STL。\n"
    ).encode()
    fit = {
        p.relative_to(OUT).as_posix(): p
        for k in ["coupons", "tools", "adjust", "drawings"]
        for p in tree(OUT / k)
    }
    assert [len(sel(g, "stl")) for g in ("tools", "adjust", "coupons")] == [3, 6, 9]
    assert len(sel("drawings", "dxf")) == 3
    for k in ["acceptance.csv", "print.txt", "BOM.csv"]:
        fit[k] = HERE / k
    for k in ["edge-layout.svg", "edge-dose.csv", "edge-measure.csv"]:
        fit[k] = OUT / k
    fit["README.txt"] = (
        "v0.6.10 首件试验与分档 · 此包不含正式打印件。实测条件和装配路线以整包的 mechanical.md 和 edge-fit.md 为准。\n"
        "tools 通用托具和拆盖楔，coupons 局部试片，adjust 按实测择一替换，drawings 为三种软料二维裁片。\n"
        "STL 与 STEP 属于相同模型的不同格式，不能重复计算套数。单位 mm，DXF 无刀补。\n"
        "务必先用无电假包。热桥用量按实测调整。实物核对前请勿按全套数量复制。\n"
    ).encode()
    return {"-SLA": sla, "-STEP": step, "-Fitting": fit}


def as_bytes(p):
    return p if isinstance(p, bytes) else p.read_bytes()


def summed(table):
    return "".join(f"{v}  {k}\n" for k, v in sorted(table.items())).encode()


def manifest(mapping):
    return {k: sha(as_bytes(v)) for k, v in sorted(mapping.items())}


def write_package(path, mapping):
    tags = manifest(mapping)
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=6) as z:
        for name, entry in sorted((mapping | {"SHA256SUMS": summed(tags)}).items()):
            assert (
                not PurePosixPath(name).is_absolute()
                and ".." not in PurePosixPath(name).parts
            )
            item = ZipInfo(name, date_time=(2026, 12, 29, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            body = as_bytes(entry)
            if name != "SHA256SUMS":
                assert sha(body) == tags[name]
            if name.endswith(
                (
                    ".py",
                    ".md",
                    ".txt",
                    ".html",
                    ".csv",
                    ".json",
                    ".svg",
                    ".c",
                    ".js",
                    ".in",
                    ".cjs",
                    ".h",
                )
            ):
                for suspect in (
                    b"/Users" + b"/",
                    b"/private" + b"/var/",
                    b"file:" + b"//" + b"/",
                    b"BEGIN OPENSSH " + b"PRIVATE KEY",
                ):
                    assert suspect not in body, (name, suspect)
            z.writestr(item, body, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as z:
        assert len(z.namelist()) == len(tags) + 1 and z.testzip() is None
        assert z.read("SHA256SUMS") == summed(tags)
        for k, v in tags.items():
            assert sha(z.read(k)) == v, k
    print(path.name, len(tags), "payloads", path.stat().st_size, "bytes")
    return digest(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene", type=Path, default=ROOT / "assembly-mesh/scene")
    ap.add_argument("--fixtures", type=Path, default=ROOT / "assembly-mesh/fixtures")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--target", type=Path, help="empty directory outside the project")
    mode.add_argument(
        "--preflight", action="store_true", help="geometry and control inputs only"
    )
    args = ap.parse_args()
    if not __debug__:
        raise SystemExit("Keep Python assertions enabled")
    cad, app = inputs(args.scene, args.fixtures)
    parts = split()
    if args.preflight:
        print("Input checks only. Thermal acceptance and delivery files not checked.")
        return
    checked_results()
    kit = files(args.scene, args.fixtures, cad, app)
    check_links(kit)
    sums = ROOT / "SHA256SUMS"
    if sums.exists():
        assert summed(manifest(kit)) == sums.read_bytes(), (
            "Extract to a clean directory for verification."
        )
    if args.target:
        d = args.target.resolve()
        if d.is_relative_to(ROOT.resolve()) or (d.exists() and any(d.iterdir())):
            raise SystemExit("Choose a fresh empty folder outside this source tree.")
        d.mkdir(parents=True, exist_ok=True)
        tags = {}
        for suffix, group in (parts | {"": kit}).items():
            out = d / (VERSION + suffix + ".zip")
            tags[out.name] = write_package(out, group)
        for name, p in (
            ("inspection.pdf", HERE / "inspection.pdf"),
            ("3D.html", HERE / "preview/assembly.html"),
        ):
            dst = d / (VERSION + "-" + name)
            with dst.open("xb") as f:
                f.write(p.read_bytes())
            assert digest(dst) == digest(p)
            tags[dst.name] = digest(dst)
        with (d / "SHA256SUMS").open("xb") as f:
            f.write(summed(tags))
        matches(d, tags)
    print("Delivery checks passed.")


if __name__ == "__main__":
    main()
