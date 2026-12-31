#!/usr/bin/env python3
"""Offline, read-only with respect to accounts and devices. From any checkout directory."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
BASE = "bd3d53fd410d5753ac7e1bf9133594711901cddd"
VERSION = "v0.7.0"
NEW = ("companion/", "firmware/agent/", "firmware/components/agent/", "hardware/antenna-v0.7.0/",
       "docs/agent-v0.7.0/", "tools/agent-v0.7.0/")
META = {"README.md", "VERSION", "firmware/README.md", "firmware/DIY.md", ".gitignore"}
PY = [sys.executable, "-B"]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/repro"))
import audit  # baseline path, credential and archive checks


def need(value, message):
    if not value:
        raise ValueError(message)


def paths(*args):
    result = subprocess.check_output(["git", *args], cwd=ROOT)
    return set(filter(None, result.decode().split("\0")))


def run(args, timeout=300):
    subprocess.run(list(map(str, args)), cwd=ROOT, check=True, timeout=timeout)


def source():
    need((ROOT / "VERSION").read_text().strip() == VERSION, "wrong version")
    old = paths("ls-tree", "-r", "--name-only", "-z", BASE)
    changes = paths("diff", "--no-renames", "--name-only", "-z", BASE, "--")
    additions = paths("ls-files", "-z", "--others", "--exclude-standard", "--", *NEW)
    additions |= paths("ls-files", "-z", "--", *NEW)
    need(not (changes & (old - META)), "protected baseline modified")
    need(all(f in META or f.startswith(NEW) for f in changes), "unexpected scope")
    checked = set()
    for key in sorted(additions | changes | META):
        p = ROOT / key
        need(p.is_file() and p.resolve() == p and p.stat().st_size < 3_000_000, "unexpected path " + key)
        need(not any(part.startswith("build-") and part != "build-app.sh" for part in p.parts[-3:]),
             "local build product")
        data = p.read_bytes()
        audit.inspect_data(key, data)
        if p.suffix == ".py":
            compile(data, key, "exec")
        if p.suffix == ".json":
            json.loads(data)
        if p.suffix == ".md":
            for dest in re.findall(r"\]\(([^) \n]+)\)", data.decode()):
                if "://" in dest or dest.startswith(("#", "mailto:")):
                    continue
                link = (p.parent / unquote(dest.split("#")[0])).resolve()
                need(link.is_relative_to(ROOT) and link.exists(), "missing link in " + key + " → " + dest)
        checked.add(key)
    for key in ("companion/swiftpm.sh", "companion/build-app.sh"):
        need(os.access(ROOT / key, os.X_OK), key + " must be executable")
    info = plistlib.loads((ROOT / "companion/Info.plist").read_bytes())
    need(info["CFBundleShortVersionString"] == VERSION[1:], "bundle version")
    for k in ("BluetoothAlways", "SpeechRecognition", "Microphone"):
        need(info["NS" + k + "UsageDescription"].strip(), "missing permission purpose")
    for name in ("assembly-D-inputs", "profiles"):
        index = ROOT / f"firmware/validation-v0.6.10/{name}.sha256"
        for line in index.read_text().splitlines():
            digest, relative = line.split("  ", 1)
            need(hashlib.sha256((ROOT / "firmware" / relative).read_bytes()).hexdigest() == digest,
                 "v0.6.10 input drift: " + relative)
    evidence = json.loads((ROOT / "docs/agent-v0.7.0/firmware.json").read_bytes())
    need(evidence["status"] == "PASS" and evidence["version"] == VERSION and
         evidence["cold_builds"] == 2 and evidence["hardware_tested"] is False and
         len(evidence["inputs"]) == 43 and len(evidence["sha256"]) == 5,
         "missing firmware verification evidence")
    for relative, digest in evidence["inputs"].items():
        p = ROOT / "firmware" / relative
        need(p.resolve() == p and p.is_relative_to(ROOT / "firmware") and
             hashlib.sha256(p.read_bytes()).hexdigest() == digest, "stale firmware evidence: " + relative)
    print(f"PASS · {len(old - META)} protected paths, {len(checked)} reviewed paths · {VERSION}", flush=True)
    return evidence


def actual_tests():
    # Exercise the producer with a temporary HOME. There is no connection to a
    # live app, BLE, provider credentials, local settings or actual projects.
    with tempfile.TemporaryDirectory(prefix="ring-progress-") as tmp:
        job = str(uuid.uuid4())
        folder = Path(tmp) / "Library/Application Support/LightRing/Progress" / job
        folder.mkdir(mode=0o700, parents=True)
        frame = folder / "frame.json"
        env = dict(os.environ, HOME=tmp, PYTHONDONTWRITEBYTECODE="1")
        command = PY + ["companion/Scripts/project-checks.py", "--job", job]
        with subprocess.Popen(command, cwd=ROOT, env=env) as child:
            stop = time.monotonic() + 180
            completed, passed, intermediate = 0, 0, False
            while child.poll() is None:
                if time.monotonic() > stop:
                    child.kill()
                    raise TimeoutError("test report")
                if frame.exists() and (data := frame.read_bytes()):
                    state = json.loads(data)
                    need(state["job"] == job and state["total"] == 12 and
                         passed <= state["passed"] <= state["completed"] <= 12 and
                         completed <= state["completed"], "inconsistent counter")
                    completed, passed = state["completed"], state["passed"]
                    intermediate |= not state["final"]
                time.sleep(.02)
        need(child.returncode == 0 and intermediate, "contract test execution")
        last = json.loads(frame.read_bytes())
        need(last["job"] == job and last["final"] and last["successful"] and last["passed"] == 12,
             "contract test result")
        need(stat.S_IMODE(frame.stat().st_mode) == 0o600, "report permissions")
        again = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=15)
        need(again.returncode != 0 and json.loads(frame.read_bytes()) == last, "a reused run was accepted")
    print("PASS · local progress report, 12 contracts and one-shot claim", flush=True)


def check_display_meter(tmp):
    """Exercise both CSV formats on an isolated, short-lived test process."""
    meter = tmp / "measure-display"
    run(["xcrun", "clang", "-Wall", "-Wextra", "-Werror", "-O2",
         "companion/Scripts/MeasureDisplay.c", "-framework", "IOKit", "-framework", "CoreFoundation",
         "-o", meter])
    # No running user app, account, window or connected accessory is needed.
    sleeper = tmp / "LightRing"
    fixture = tmp / "idle.c"
    fixture.write_text("#include <unistd.h>\nint main(void) { sleep(20); return 0; }\n")
    run(["xcrun", "clang", fixture, "-o", sleeper])
    with subprocess.Popen([sleeper]) as target:
        try:
            def measure(seconds, *flags):
                result = subprocess.check_output([meter, str(target.pid), str(seconds), *flags],
                                                 text=True, timeout=seconds + 5)
                return list(csv.DictReader(result.splitlines()))

            summary = measure(1)
            need(len(summary) == 1 and float(summary[0]["footprint_median_MiB"]) > 0, "meter summary")
            rows = measure(6, "--trace")
            need(len(rows) == 2 and abs(float(rows[0]["seconds"]) - 5) < 0.5 and
                 abs(float(rows[-1]["elapsed_s"]) - 6) < 0.5, "meter interval and tail")
            need(all(int(row["fds_end"]) > 0 and int(row["threads_end"]) > 0 and
                     row["source_start"] in ("AC", "Battery", "Unknown") and
                     row["source_end"] in ("AC", "Battery", "Unknown") and
                     row["source_changed"] in ("0", "1", "NA") for row in rows), "meter counters")
        finally:
            if target.poll() is None:
                target.terminate()
    print("PASS · display meter summary and trace", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true", help="C11 / CMake host tests including sanitizers")
    parser.add_argument("--mac", action="store_true", help="compile, test offline providers and check signed bundle")
    parser.add_argument("--science", action="store_true", help="use the v0.6.10 science Python environment")
    parser.add_argument("--idf", action="store_true", help="two isolated ESP-IDF builds with the pinned SDK")
    args = parser.parse_args()
    evidence = source()
    run(PY + ["hardware/antenna-v0.7.0/check.py"])
    run([sys.executable, "-I", "companion/Integration/tests/test_bridge.py"])
    run([sys.executable, "-I", "-B", "companion/Integration/tests/test_install.py"])
    if args.host:
        with tempfile.TemporaryDirectory(prefix="ring-test-") as tmp:
            run(["cmake", "-S", "firmware/agent/test", "-B", tmp])
            run(["cmake", "--build", tmp, "-j", "3"])
            run(["ctest", "--test-dir", tmp, "--output-on-failure"])
            run(PY + ["tools/repro/firmware/build.py", "--host-only", "--out", Path(tmp) / "baseline"])
    if args.science:
        actual_tests()
        run(PY + ["tools/repro/manufacturing/test_manufacturing.py"])
        with tempfile.TemporaryDirectory(prefix="ring-pcb-") as tmp:
            run(PY + ["tools/repro/manufacturing/build.py", "--out", Path(tmp) / "production"], 900)
    if args.mac:
        run(["companion/swiftpm.sh", "test", "-j", "3"], 900)
        run(["companion/build-app.sh"], 900)
        app = ROOT / "companion/dist/Light Ring.app"
        run(["codesign", "--verify", "--strict", app])
        executable = (app / "Contents/MacOS/LightRing").read_bytes()
        need(not any(path in executable for path in (os.fsencode(ROOT), b"/Users/",
                                                      b"/private/var/", b"/private/tmp/")),
             "local build path in signed executable")
        resources = app / "Contents/Resources"
        files = {"AppIcon.icns", "Codex/bridge.py"}
        need(not any(p.is_symlink() for p in resources.rglob("*")) and
             {p.relative_to(resources).as_posix() for p in resources.rglob("*") if p.is_file()} == files,
             "unexpected or missing integration resources")
        need((resources / "Codex/bridge.py").read_bytes() ==
             (ROOT / "companion/Integration/Codex/bridge.py").read_bytes(), "embedded Codex observer drift")
        run(["/usr/bin/python3", "-I", "-B", "companion/Integration/tests/test_turn_replay.py"], 90)
        with tempfile.TemporaryDirectory(prefix="ring-screen-") as tmp:
            check_display_meter(Path(tmp))
            for flag in ("--snapshot", "--snapshot-quota"):
                image = Path(tmp) / (flag[2:] + ".png")
                run([app / "Contents/MacOS/LightRing", flag, image], 30)
                data = image.read_bytes()
                need(len(data) > 50_000 and data.startswith(b"\x89PNG\r\n\x1a\n"), "UI preview " + flag)
    if args.idf:
        with tempfile.TemporaryDirectory(prefix="ring-idf-") as tmp:
            out = Path(tmp) / "build"
            run(PY + ["firmware/agent/verify.py", "--out", out, "--repeat"], 8500)
            rebuilt = json.loads((out / "result.json").read_bytes())
            for field in ("inputs", "sha256", "app_bytes", "diram_static_used", "app_free",
                          "diram_static_free", "host", "version", "status", "cold_builds"):
                need(evidence[field] == rebuilt[field], "firmware reproduction mismatch: " + field)
            print("PASS · both builds match all five recorded firmware files", flush=True)
    print("PASS · selected offline checks only, no device or account validation")


if __name__ == "__main__":
    main()
