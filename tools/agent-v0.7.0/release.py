#!/usr/bin/env python3
"""Prepare or verify the two v0.7.0 release ZIPs on macOS. No publishing or flashing."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[2]
APP = "Light Ring.app"
MAC = "LightRing-v0.7.0-macOS-arm64-codex.zip"
FW = "LightRing-v0.7.0-firmware-agent.zip"
EXEC = "MacOS/LightRing"
FILES = ("Info.plist", EXEC, "Resources/AppIcon.icns", "Resources/Codex/bridge.py",
         "_CodeSignature/CodeResources")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def checksums(folder):
    return "".join(f"{digest((folder / name).read_bytes())}  {name}\n" for name in sorted((MAC, FW)))


def check_app(app):
    contents = app / "Contents"
    tree = list(app.rglob("*"))
    need(not app.is_symlink() and not any(p.is_symlink() for p in tree), "Unexpected link in app")
    need({p for p in tree if p.is_file()} == {contents / name for name in FILES}, "Unexpected app contents")
    subprocess.run(["codesign", "--verify", "--strict", "--deep", app], check=True)
    arch = subprocess.check_output(["lipo", "-archs", contents / EXEC], text=True).strip()
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    need(arch == "arm64" and os.access(contents / EXEC, os.X_OK), "Expected Apple Silicon executable")
    need(info["CFBundleShortVersionString"] == "0.7.0" and info["LSMinimumSystemVersion"] == "14.0"
         and info["CFBundleIdentifier"] == "io.github.vegure.LightRing", "Application metadata")
    need((contents / "Resources/Codex/bridge.py").read_bytes() ==
         (ROOT / "companion/Integration/Codex/bridge.py").read_bytes(), "Unexpected hook helper")
    for name in FILES:
        data = (contents / name).read_bytes()
        for private in (os.fsencode(ROOT), b"/Users/", b"/private/tmp/", b"/private/var/",
                        b"ghp_", b"github_pat_", b"sk-proj-", b"BEGIN PRIVATE KEY"):
            need(private not in data, "Review private path or credential marker in " + name)


def check_firmware(path):
    evidence = json.loads((ROOT / "docs/agent-v0.7.0/firmware.json").read_bytes())
    need(digest(path.read_bytes()) == evidence.pop("zip_sha256"), "Firmware ZIP differs from verified builds")
    with ZipFile(path) as z:
        need(not z.testzip() and json.loads(z.read("verification.json")) == evidence, "Firmware metadata")
        need(evidence["hardware_tested"] is False and evidence["cold_builds"] == 2, "Build evidence")
        for name, expected in evidence["sha256"].items():
            need(digest(z.read(name)) == expected, "Firmware file mismatch " + name)
        for name, expected in evidence["inputs"].items():
            need(digest((ROOT / "firmware" / name).read_bytes()) == expected, "Source drift " + name)


def prepare(folder, firmware):
    app = ROOT / "companion/dist" / APP
    check_app(app)
    check_firmware(firmware)
    folder.mkdir(parents=True, exist_ok=False)
    # Archive the signed payload only. Omit local timestamps, file attributes and AppleDouble files.
    with ZipFile(folder / MAC, "x") as z:
        for name in sorted(FILES):
            info = ZipInfo(f"{APP}/Contents/{name}")
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (0o755 if name == EXEC else 0o644)) << 16
            z.writestr(info, (app / "Contents" / name).read_bytes(), compress_type=ZIP_DEFLATED)
    shutil.copyfile(firmware, folder / FW)
    (folder / "SHA256SUMS").write_text(checksums(folder), encoding="ascii")


def verify(folder):
    need(checksums(folder) == (folder / "SHA256SUMS").read_text(encoding="ascii"), "Release hash mismatch")
    check_firmware(folder / FW)
    with ZipFile(folder / MAC) as z:
        need(sorted(z.namelist()) == sorted(f"{APP}/Contents/{name}" for name in FILES), "Unexpected entries")
        need(all(stat.S_ISREG(i.external_attr >> 16) for i in z.infolist()) and not z.testzip(),
             "Non-regular file or damaged ZIP")
    with tempfile.TemporaryDirectory() as work:
        subprocess.run(["ditto", "-x", "-k", folder / MAC, work], check=True)
        check_app(Path(work) / APP)
    print(checksums(folder), end="")
    print("PASS · signed Mac app, Codex observer, firmware and SHA256SUMS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--firmware", type=Path, help="Create a new directory from verified firmware and built app")
    args = parser.parse_args()
    if args.firmware:
        prepare(args.directory, args.firmware)
    verify(args.directory)
