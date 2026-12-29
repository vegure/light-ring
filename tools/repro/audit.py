"""Quick read-only checks on the v0.6.10 Git tree and optional release downloads."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "f5132fb6f371051d0934a57cd0e1a8f9060aa7fc"
PRICING = "91903d29c935c01b2aaec92f1a8cf1cb72505fe3"
PCB = "95dd321e9ebe09c1aea18859100b8ad3ade1e78a"
RELEASE = "v0.6.10"
NAME = "LightRing-" + RELEASE
HW = ROOT / "hardware/lceda"
DOCS = ROOT / "docs/industrial-design"
ME = ROOT / "enclosure/product" / RELEASE
TH = ROOT / "docs" / ("thermal-assembly-" + RELEASE)
EXPECTED = {
    NAME + "-" + tail
    for tail in (
        "3D.html",
        "EDA.zip",
        "Fitting.zip",
        "Optics.zip",
        "SLA.zip",
        "STEP.zip",
        "Schematic.pdf",
        "cost-5.pdf",
        "cost-5.xlsx",
        "firmware-stock.zip",
        "inspection.pdf",
        "models.zip",
        "production.zip",
    )
}
PROOF = NAME + "-rebuild.json"

REJECT = {
    "workstation": rb"(?i)/(?:Users|home)/[\w.-]{2,}[/\\]|/private/(?:tmp|var)/[\w.-]{2,}|file:///(?:Users|home|private|tmp)/",
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "account": rb"[\w.+-]{1,64}@[a-zA-Z0-9.-]{2,100}\.[a-zA-Z]{2,9}\b",
    "token": rb"(?:gh[pousr]_|github_pat_|sk-)[\w-]{24,}|(?i:\bBearer\s+[\w.-]{20,})",
    "embedded sign-in": rb"https?://[^/\s]{1,90}:[^/\s]{1,77}@",
    "signed query": rb"(?i)[?&](?:signature|x-amz-signature|x-amz-credential|ossaccesskeyid|access_token|authorization)=",
    "cookie": rb"(?i)\b(?:set-)?cookie:\s*[\w-]+=[^\s]{10,}",
}
RAW = {"pcb-bom.xlsx", "sch-bom.xlsx", "all-cpl.xlsx", "all-gerber.zip", "repoured.zip"}


def require(value, label):
    if not value:
        raise ValueError(label)


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args]).decode().strip()


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, cwd=ROOT, timeout=600):
    subprocess.run([str(k) for k in args], cwd=cwd, check=True, timeout=timeout)


def check_name(name):
    path = PurePosixPath(name)
    require(
        name
        and not path.is_absolute()
        and path.as_posix() == name.rstrip("/")
        and ".." not in path.parts
        and "\\" not in name
        and ":" not in name
        and not any(ord(c) < 32 for c in name)
        and path.name not in RAW
        and not any(s == ".git" or s in {".env", ".DS_Store"} for s in path.parts),
        "unexpected file or archive path",
    )


def inspect_data(name, data, depth=0):
    """Restrict exported paths. Check nested workbooks and CAM/model packages too."""
    check_name(name)
    require(depth <= 6, "archive nesting")
    count = 1
    if data.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            require(len(archive.namelist()) == len(set(archive.namelist())), "duplicate archive entry")
            require(sum(e.file_size for e in entries) <= 1024**3, "archive size")
            for entry in entries:
                require(
                    not entry.flag_bits & 1 and not stat.S_ISLNK(entry.external_attr >> 16),
                    "encrypted entry or symlink",
                )
                count += inspect_data(entry.filename, archive.read(entry), depth + 1)
        return count
    # Skip opaque array / image bodies, but include metadata and full firmware binaries.
    if name.lower().endswith((".png", ".jpg", ".stl", ".npy", ".pcm", ".m4a", ".mp4")):
        data = data[:4096] + data[-2048:]
    for kind, pattern in REJECT.items():
        if kind == "account" and b"@" not in data:
            continue
        require(not re.search(pattern, data), f"review {kind} in {name}")
    return count


def safe_tool_files():
    selected = []
    for p in sorted(HERE.rglob("*")):
        require(not p.is_symlink(), "symlink in repro tools")
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        key = p.relative_to(ROOT).as_posix()
        require(
            p.suffix in {".py", ".json", ".md", ".txt", ".lock", ".in", ".csv", ".cjs"}
            and p.stat().st_size < 2_000_000,
            "review " + key,
        )
        inspect_data(key, p.read_bytes())
        if p.suffix == ".py":
            compile(p.read_bytes(), key, "exec")
        selected.append(p)
    return selected


def baseline():
    require(__debug__ and sys.version_info >= (3, 11), "use Python 3.11+ with assertions")
    require((ROOT / "VERSION").read_text().strip() == RELEASE, "not v0.6.10")
    for ref in (BASE, PRICING, PCB):
        require(
            subprocess.run(
                ["git", "-C", ROOT, "merge-base", "--is-ancestor", ref, "HEAD"], check=False
            ).returncode
            == 0,
            f"Full Git history required ({ref[:7]})",
        )
    paths = git("ls-tree", "-r", "--name-only", "-z", BASE).rstrip("\0").split("\0")
    require(len(paths) == 916, "baseline file count")
    changes = git("diff", "--name-only", "--no-renames", "-z", BASE, "--").rstrip("\0").split("\0")
    for file in filter(None, changes):
        require(
            file == "README.md" or file.startswith("tools/repro/"),
            f"design or published reference changed: {file}",
        )
    for name in paths:
        file = ROOT / name
        require(file.is_file() and not file.is_symlink(), f"baseline path {name}")
    inspect_data("README.md", (ROOT / "README.md").read_bytes())
    tools = safe_tool_files()
    allowed = {p.relative_to(ROOT).as_posix() for p in tools}
    require(
        not any(p.startswith("tools/") and p not in allowed for p in changes), "unexpected tool source"
    )
    return {"base": BASE, "unchanged_excluding_readme": len(paths) - 1, "repro_sources": len(tools)}


def quick():
    result = baseline()
    env = HERE / "env"
    for group, requirement in (
        ("cad", HERE / "cad/requirements.txt"),
        ("science", HERE / "manufacturing/requirements.txt"),
        ("science", HERE / "thermal/requirements.txt"),
        ("science", env / "science.in"),
        ("media", env / "media.in"),
    ):
        lock = (env / (group + ".lock")).read_text().splitlines()
        found = {line.split()[0] for line in lock if line and not line.startswith((" ", "#"))}
        for row in requirement.read_text().splitlines():
            want = row.partition("#")[0].strip()
            require(not want or want in found, f"Missing {want} in {group} lock")
        require(
            all("--hash=sha256:" in row or row.endswith("\\") for row in lock if row),
            "unhashed dependency",
        )
    for path in (
        HW / "check_v0610.py",
        DOCS / "electronics/build_bom.py",
        DOCS / "electronics/pricing/calculate.py",
        ME / "production/verify.py",
        DOCS / "check_release.py",
    ):
        extra = (
            [HW, "--check"]
            if path.name == "build_bom.py"
            else ["--check"]
            if path.name == "calculate.py"
            else []
        )
        run(sys.executable, "-B", path, *extra)
    run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "voice-gateway")
    print("Quick checks only", json.dumps(result, sort_keys=True))
    return result


def downloads(folder):
    require(folder.is_dir() and not folder.is_symlink(), "release directory")
    expected = EXPECTED | {PROOF}
    require({p.name for p in folder.iterdir()} == expected | {"SHA256SUMS"}, "release files")
    rows = (folder / "SHA256SUMS").read_text().splitlines()
    hashes = {line[66:]: line[:64] for line in rows if line[64:66] == "  "}
    require(set(hashes) == expected and len(rows) == len(expected), "release manifest")
    count = 0
    for key in sorted(expected):
        path = folder / key
        require(not path.is_symlink() and path.is_file() and sha(path) == hashes[key], key)
        count += inspect_data(key, path.read_bytes())
    proof = json.loads((folder / PROOF).read_bytes())
    require(
        proof["status"] == "PASS"
        and proof["version"] == RELEASE
        and proof["commit"] == git("rev-parse", "HEAD"),
        "evidence commit",
    )
    require(
        proof["deliverables"] == {name: hashes[name] for name in EXPECTED},
        "release report disagrees with downloads",
    )
    print(
        f"Verified {len(hashes)} release checksums and inspected {count} files including nested packages"
    )
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path)
    args = parser.parse_args()
    quick()
    if args.downloads:
        downloads(args.downloads.resolve())


if __name__ == "__main__":
    main()
