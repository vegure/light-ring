"""One cold v0.6.10 rebuild. Never flash a board, upload files or create an order."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

import audit
from audit import HERE, ROOT, DOCS, NAME, RELEASE, TH, PROOF, require, sha
import bootstrap


class Build:
    def __init__(self, args):
        self.out = args.out.resolve()
        self.jobs = str(args.jobs)
        self.environments = args.env.resolve()
        for folder in (self.out, self.environments):
            require(not folder.is_relative_to(ROOT), "use external paths")
        require(not self.out.is_relative_to(self.environments), "separate outputs and dependencies")
        self.sys = {key: self.environments / key / "bin/python" for key in bootstrap.GROUPS}
        self.env = bootstrap.clean_env()
        self.env.update(
            NODE_PATH=str(self.environments / "browser/node_modules"),
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            VECLIB_MAXIMUM_THREADS="1",
            MKL_NUM_THREADS="1",
            NUMEXPR_NUM_THREADS="1",
            PYTHONUNBUFFERED="1",
            GIT_OPTIONAL_LOCKS="0",
            GIT_TERMINAL_PROMPT="0",
        )
        for key in ("PYTHONOPTIMIZE", "LR_PREVIEW_GROUP", "CFLAGS", "CXXFLAGS"):
            self.env.pop(key, None)
        if sys.platform == "darwin":
            self.env.update(CC="/usr/bin/clang", CXX="/usr/bin/clang++", HOST_CC="/usr/bin/clang")
        self.logs = self.out / "logs"
        self.cad = self.out / "cad"
        self.board = self.out / "manufacturing"
        self.thermal = self.out / "thermal"
        self.model = self.thermal / "model" / TH.relative_to(ROOT)
        self.scene = self.cad / "scene"

    def process(self, name, *argv):
        log = self.logs / (name + ".log")
        start = time.monotonic()
        print(f"[{name}] started", flush=True)
        with log.open("xb") as stream:
            code = subprocess.call(
                [str(v) for v in argv], cwd=ROOT, env=self.env, stdout=stream, stderr=subprocess.STDOUT
            )
        if code:
            raise RuntimeError(f"{name} exit {code}. See {log}")
        print(f"[{name}] passed in {time.monotonic() - start:.1f} s", flush=True)

    def py(self, name, file, *args, group="science"):
        self.process(name, self.sys[group], "-B", file, *args)

    def stage(self, key, *args, group="science"):
        folder = self.out / key
        self.py(key, HERE / key / "build.py", "--out", folder, *args, group=group)
        return read(folder / "result.json")

    def preflight(self):
        require(
            sys.platform == "darwin" and platform.machine() == "arm64",
            "Complete render validation needs Apple Silicon. See individual modules for other platforms.",
        )
        for program in ("cmake", "ctest", "git", "node", "pkg-config", "ffmpeg", "ffprobe"):
            require(shutil.which(program) is not None, f"missing {program}")
        require(shutil.disk_usage(self.out).free > 2 * 1024**3, "reserve at least 2 GiB for this build")
        require(
            not audit.git("status", "--porcelain", "--untracked-files=all"), "start from a clean commit"
        )
        self.commit = audit.git("rev-parse", "HEAD")
        self.tools = bootstrap.check(self.environments)
        self.py("baseline", HERE / "audit.py")
        self.py("gates", HERE / "test_repro.py", "-v")
        for name in ("manufacturing", "thermal", "cad"):
            self.py(
                name + "-tests",
                HERE / name / f"test_{name}.py",
                "-v",
                group="cad" if name == "cad" else "science",
            )
        self.tools.update(versions(self.env))

    def thermal_study(self):
        self.stage(
            "thermal",
            "--jobs",
            self.jobs,
            "--scene",
            self.scene,
            "--gerber",
            self.board / "release" / f"{NAME}-Gerber.zip",
            "--placements",
            self.board / "verification/placements.csv",
        )
        self.process("thermal-ui", "node", TH / "check_ui.cjs", self.model / "index.html")

    def optical_study(self):
        self.stage("optics", "--jobs", self.jobs, "--scene", self.scene)
        self.stage("media", "--scene", self.scene, "--optics", self.out / "optics", group="media")

    def rebuild(self, overlap):
        self.preflight()
        self.stage("manufacturing")
        self.py(
            "board-views",
            DOCS / "electronics/board_views.py",
            "--out",
            self.out / "board-views",
            group="media",
        )
        require(sha(self.out / "board-views/pcb.png") == sha(DOCS / "images/pcb.png"), "PCB diagram")
        with ThreadPoolExecutor(2 if overlap else 1) as executor:
            firmware = executor.submit(self.stage, "firmware", "--jobs", self.jobs)
            cad = executor.submit(self.stage, "cad", group="cad")
            firmware.result()
            cad.result()
            heat = executor.submit(self.thermal_study)
            light = executor.submit(self.optical_study)
            heat.result()
            light.result()
        self.stage("viewer", "--cad", self.cad, "--thermal", self.model)
        self.stage(
            "release",
            "--cad",
            self.cad,
            "--thermal",
            self.thermal,
            "--manufacturing",
            self.board,
            "--firmware",
            self.out / "firmware",
        )
        require(
            audit.git("rev-parse", "HEAD") == self.commit
            and not audit.git("status", "--porcelain", "--untracked-files=all"),
            "checkout was modified",
        )
        return finalize(self.out, self.commit, self.tools)


def versions(env):
    result = {"platform": "macOS " + platform.mac_ver()[0] + " " + platform.machine()}
    for key, args in {
        "cairo": ["pkg-config", "--modversion", "cairo"],
        "clang": ["/usr/bin/clang", "--version"],
        "ffmpeg": ["ffmpeg", "-version"],
    }.items():
        result[key] = subprocess.check_output(args, env=env, text=True).splitlines()[0]
    import plistlib

    for key, app in (("chrome", "Google Chrome"), ("libreoffice", "LibreOffice")):
        plist = Path("/Applications") / (app + ".app") / "Contents/Info.plist"
        if plist.is_file():
            values = plistlib.loads(plist.read_bytes())
            result[key] = values.get("CFBundleShortVersionString", values.get("CFBundleVersion"))
    return result


def read(path):
    report = json.loads(path.read_bytes())
    require(
        report["status"] == "PASS" and report["version"].lstrip("v") == RELEASE[1:],
        "incomplete " + path.parent.name,
    )
    return report


def fields(report, *keys):
    return {name: report[name] for name in keys}


def gate(reports):
    board, cad, firmware, optics, media, thermal, view, release = reports
    require(
        board["inputs"] == "review-only"
        and board["release_byte_identical"]
        and board["byte_identical_files"] == board["verified_files"] == 22
        and board["parts"] == 46
        and board["fitted"] == 250
        and board["nets"] == 150
        and board["opens"] == board["shorts"] == 0
        and board["repour"] == "PASS",
        "board",
    )
    require(
        cad["variant"] == "closed"
        and all(
            cad["metrics"][k] == v
            for k, v in {
                "step_files": 31,
                "stl_files": 23,
                "drawings": 3,
                "leds": 76,
                "fixtures": 4,
                "scene_stl": 47,
                "interferences": 0,
                "motion_blocks": 0,
            }.items()
        ),
        "CAD",
    )
    require(
        firmware["inputs"] == 45
        and set(firmware["profiles"]) == {"stock", "led-test", "speaker", "voice"},
        "firmware profiles",
    )
    for profile in firmware["profiles"].values():
        require(
            all(profile[key]["matches_outside_build_metadata"] for key in ("app", "bootloader")),
            "firmware payload comparison",
        )
    require(
        optics["paths"] == 131328000
        and optics["cases"] == 32
        and optics["arrays"] == 70
        and optics["same_chart_pixels"] == 4,
        "optical coverage",
    )
    require(media["frames"] == 5000 and media["rendered_movies"] == 3, "film")
    metrics = thermal["comparison"]
    require(
        metrics["rows"] == 361200
        and metrics["columns"] == 73
        and metrics["layer_images"] == 128
        and metrics["audit"]["scenarios"] == 60
        and metrics["audit"]["checks"] == 30
        and metrics["replays"] == metrics["audit"]["fields"] == 16
        and thermal["geometry"]["arrays_per_grid"] == {"70": 61, "84": 61, "112": 61},
        "thermal coverage",
    )
    require(
        view["sheets"] == 6
        and len(view["image_rms_8bit"]) == 5
        and all(value == 0 for value in view["image_rms_8bit"].values()),
        "assembly",
    )
    require(
        release["pages_files"] == audit.PAGES_FILES
        and set(release["files"]) == audit.EXPECTED
        and release["files"][NAME + "-firmware-stock.zip"] == firmware["stock_sha256"]
        and release["files"][NAME + "-3D.html"] == view["html_sha256"],
        "released payloads",
    )


def finalize(out, commit, tools):
    reports = [
        read(out / name / "result.json")
        for name in (
            "manufacturing",
            "cad",
            "firmware",
            "optics",
            "media",
            "thermal",
            "viewer",
            "release",
        )
    ]
    gate(reports)
    board, cad, firmware, optics, media, thermal, view, release = reports
    metrics = thermal["comparison"]
    info = {
        "version": RELEASE,
        "status": "PASS",
        "commit": commit,
        "design_base": audit.BASE,
        "limits": [
            "Recorded EDA exports, no native editor re-export or fresh ERC/DRC",
            "Numerical prediction, no physical measurement or factory acceptance",
            "Snapshot pricing, no purchase or current stock check",
            "STEP entities and coordinates compared independently of timestamps",
            "Firmware build metadata and video encoding can differ across builds",
        ],
        "tools": tools,
        "board": board,
        "cad": cad["metrics"],
        "firmware": firmware,
        "optics": optics,
        "media": media,
        "viewer": view,
        "thermal": metrics,
        "grid_arrays": thermal["geometry"]["arrays_per_grid"],
        "packages": fields(release, "archive_members", "pages_files", "workbook"),
        "deliverables": release["files"],
    }
    # This allowlist excludes logs, temporary inputs, private originals and build paths.
    stage = out / "release/downloads"
    payload = json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    (stage / PROOF).write_text(payload, encoding="utf-8")
    digest = "".join(f"{sha(p)}  {p.name}\n" for p in sorted(stage.iterdir()))
    (stage / "SHA256SUMS").write_text(digest)
    audit.downloads(stage)
    stage.rename(out / "downloads")
    (out / "result.json").write_text(payload, encoding="utf-8")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory outside repository")
    parser.add_argument("--env", type=Path, required=True, help="bootstrap.py environment directory")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=4)
    parser.add_argument("--overlap", action="store_true", help="run two independent stages at once")
    args = parser.parse_args()
    require(__debug__, "enable Python assertions")
    build = Build(args)
    build.out.mkdir(parents=True)
    build.logs.mkdir()
    build.rebuild(args.overlap)
    print(f"All checks passed at {build.commit}\nDownloads in {build.out / 'downloads'}")


if __name__ == "__main__":
    main()
