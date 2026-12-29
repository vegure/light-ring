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
import struct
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
VOICE = MOVIE.with_name(VERSION + "-voice")
EXCERPT = VOICE / f"Light-Ring-{VERSION}-voice-excerpt.mp4"
EXCERPT_LINK = f"media/voice-{VERSION}.mp4"
AGENT = MOVIE.with_name(VERSION + "-agent")
AGENT_LINK = f"media/agent-{VERSION}"
COMPUTE = ROOT / "docs" / ("compute-" + VERSION) / "index.html"
MODEL = ROOT / "tools/repro/compute/results/model.json"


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


def movie_seconds(path):
    """Read the ISO BMFF movie clock without an external decoder."""
    with path.open("rb") as stream:
        end = path.stat().st_size
        while stream.tell() + 8 <= end:
            pos = stream.tell()
            size, tag = struct.unpack(">I4s", stream.read(8))
            if size == 1:
                size = int.from_bytes(stream.read(8), "big")
            check(stream.tell() <= pos + size <= end, "MP4 box size")
            if tag == b"moov":
                end = pos + size
            elif tag == b"mvhd":
                version = stream.read(1)
                check(version in (b"\0", b"\1"), "movie header version")
                width = 8 if version == b"\1" else 4
                stream.seek(3 + 2 * width, 1)
                scale = int.from_bytes(stream.read(4), "big")
                duration = int.from_bytes(stream.read(width), "big")
                check(scale and duration, "movie clock")
                return duration / scale
            else:
                stream.seek(pos + size)
    raise ValueError("Missing MP4 movie header " + path.name)


def check_excerpt(path):
    check(0 < path.stat().st_size < 800_000, f"Short clip size {path.name}")
    check(abs(movie_seconds(path) - 10) < 0.001, f"Short clip duration {path.name}")


def check_voice():
    check_excerpt(EXCERPT)
    for suffix, seconds in (("", 58), ("-inline", 58), ("-short", 38)):
        stem = f"Light-Ring-{VERSION}-voice{suffix}"
        check(abs(movie_seconds(VOICE / (stem + ".mp4")) - seconds) < 0.125, stem)
        if suffix == "-inline":
            continue
        intro = 25.4 if suffix == "-short" else 44
        for lang in ("zh-CN", "en"):
            srt = VOICE / f"{stem}.{lang}.srt"
            text = srt.read_text(encoding="utf-8-sig")
            cues = re.findall(r"^00:00:(\d{2}),(\d{3}) --> 00:00:(\d{2}),(\d{3})\s*$", text, re.M)
            times = [(int(a)+int(b)/1000, int(c)+int(d)/1000) for a, b, c, d in cues]
            check(len(times) == text.count("-->") and times == sorted(times)
                  and all(0 <= t < u <= seconds for t, u in times)
                  and any(t < intro + 10 and u > intro for t, u in times), srt.name)


def check_agent(home):
    for suffix in (".mp4", "-lite.mp4"):
        movie = AGENT / ("Agent-Sync" + suffix)
        check(abs(movie_seconds(movie) - 40) < 0.04, movie.name)
    image = (AGENT / "Agent-Sync.jpg").read_bytes()
    check(image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"), "Agent poster")
    for lang in ("zh-CN", "en"):
        srt = AGENT / f"Agent-Sync.{lang}.srt"
        text = srt.read_text(encoding="utf-8-sig")
        cues = re.findall(r"^00:00:(\d{2}),(\d{3}) --> 00:00:(\d{2}),(\d{3})\n\S", text, re.M)
        times = [(int(a+b), int(c+d)) for a, b, c, d in cues]
        check(times and len(times) == text.count("-->") and times == sorted(times)
              and all(0 <= t < u <= 40000 for t, u in times), srt.name)
    for token in ('href="#agent"', 'id="agent"', 'id="agent-film"', 'id="agent-play"',
                  'id="agent-language"', f'poster="{AGENT_LINK}.jpg"', f'href="{AGENT_LINK}.mp4"',
                  f'<source src="{AGENT_LINK}-lite.mp4"', f'src="{AGENT_LINK}.zh-CN.vtt"',
                  f'src="{AGENT_LINK}.en.vtt"'):
        check(token in home, "missing Agent entry " + token)
    menu = home.partition('id="agent-jump"')[2].partition("</select>")[0]
    starts = [float(t) for t in re.findall(r'<option value="([^"]+)"', menu)]
    check(starts == [0, 2.5, 6.5, 11, 15.5, 19, 21.5, 24.5, 29, 31, 38], "Agent chapters")


def check_agent_pages(web, current):
    suffixes = (".mp4", "-lite.mp4", ".jpg", ".zh-CN.vtt", ".en.vtt")
    check({p for p in current if p.startswith(AGENT_LINK)} ==
          {AGENT_LINK + suffix for suffix in suffixes}, "Agent media list")
    for suffix in (".mp4", "-lite.mp4", ".jpg"):
        link = AGENT_LINK + suffix
        check(sha(web / link) == sha(AGENT / ("Agent-Sync" + suffix)), link)
    for lang in ("zh-CN", "en"):
        link = f"{AGENT_LINK}.{lang}.vtt"
        original = (AGENT / f"Agent-Sync.{lang}.srt").read_text(encoding="utf-8-sig")
        expected = "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d{3})", r"\1.\2", original)
        track = (web / link).read_text()
        cues = [line for line in track.splitlines() if " --> " in line]
        check(cues and all(line.endswith(" line:1%") for line in cues), "caption location " + link)
        check(track.replace(" line:1%\n", "\n") == expected, link)


def compute_data():
    model = data(MODEL)
    modes = model["modes"]
    check(model["version"] == VERSION and model["period_us"] == 10000, "compute period")
    check(len(modes) == 8 and {m["id"] for m in modes} == {
        "ambient", "sound", "level", "spin", "compass", "record", "wait", "play",
    }, "compute scenarios")
    check({"loaded", "stress"} <= {m["id"] for m in model["scenarios"]}, "linked loads")
    return {"period_us": model["period_us"], "modes": [
        {k: m[k] for k in ("id", "label", "profile")}
        | {k: next(p for p in m["scenarios"] if p["id"] == "loaded")[k]
           for k in ("floor_us", "peak_us", "slack_us")}
        | {"events": m["algorithm"]["total_ops"]} for m in modes
    ]}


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
        COMPUTE,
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
    check_voice()
    compute_data()
    home = (HERE / "site/index.html").read_text()
    check_agent(home)
    for token in ('id="voice"', 'id="compute"', 'href="#compute"', 'href="#voice"',
                  'data-time="44"', 'data-vertical="25.4"', f'href="compute/{VERSION}/"',
                  f'href="{EXCERPT_LINK}"', '英语问答短片 · 10 秒',
                  f'<source src="media/promo-{VERSION}-voice.mp4"'):
        check(token in home, "missing homepage entry " + token)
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
        f"compute/{VERSION}/index.html",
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
        "ring610.css": HERE / "site/ring610.css",
        "ring610.js": HERE / "site/ring610.js",
        f"compute/{VERSION}/index.html": COMPUTE,
        f"{VERSION}/index.html": MECH / "preview/assembly.html",
        f"{VERSION}/inspection.pdf": MECH / "inspection.pdf",
        f"thermal/{VERSION}/reference/histories.zip": THERMAL
        / "reference/histories.zip",
        f"media/promo-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}.mp4",
        f"media/lite-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}-inline.mp4",
        f"media/short-{VERSION}.mp4": MOVIE / f"Light-Ring-{VERSION}-short.mp4",
        f"media/promo-{VERSION}-voice.mp4": VOICE / f"Light-Ring-{VERSION}-voice.mp4",
        f"media/lite-{VERSION}-voice.mp4": VOICE / f"Light-Ring-{VERSION}-voice-inline.mp4",
        f"media/short-{VERSION}-voice.mp4": VOICE / f"Light-Ring-{VERSION}-voice-short.mp4",
        EXCERPT_LINK: EXCERPT,
        "electronics/pricing/budget.json": HERE / "electronics/pricing/budget.json",
    }.items():
        check(link in current and sha(web / link) == sha(src), link)
    check_excerpt(web / EXCERPT_LINK)
    check_agent_pages(web, current)
    check("ringData610.js" in current, "homepage data")
    script = (web / "ringData610.js").read_text()
    payload = json.loads(script.removeprefix("window.ringData610=").strip().removesuffix(";"))
    check(payload["compute"] == compute_data(), "stale homepage timing data")
    for folder, suffix, languages in ((MOVIE, "", ("zh-CN",)), (VOICE, "-voice", ("zh-CN", "en"))):
        for role in ("promo", "short", "lite"):
            if role == "lite" and not suffix:
                continue
            cut = "-short" if role == "short" else ""
            for lang in languages:
                link = f"media/{role}-{VERSION}{suffix}.{lang}.vtt"
                source = folder / f"Light-Ring-{VERSION}{suffix}{cut}.{lang}.srt"
                text = source.read_text(encoding="utf-8-sig")
                expected = "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d{3})", r"\1.\2", text)
                track = (web / link).read_text()
                if suffix:
                    check(track.count(" line:1%") == 5, "voice subtitle placement")
                    first = 25.4 if cut else 44
                    cues = [line for line in track.splitlines() if " --> " in line]
                    check(all(line.endswith(" line:1%") == (first <= float(line[6:12]) < first+10)
                              for line in cues), "caption location " + link)
                    track = track.replace(" line:1%\n", "\n")
                check(link in current and track == expected, link)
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
