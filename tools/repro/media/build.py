"""Rebuild all published v0.6.10 clips on Metal and validate their source data and frames."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
FILM = ROOT / "video/v0.6.10"
OPTICS = ROOT / "enclosure/product/v0.6.10/optics"
REFERENCE = json.loads((FILM / "release.json").read_bytes())


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(name, *args):
    print("Running", name, " ".join(str(a) for a in args if isinstance(a, str)), flush=True)
    subprocess.run(
        [sys.executable, "-B", FILM / (name + ".py"), *map(str, args)],
        cwd=FILM,
        check=True,
        timeout=14400,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--scene", required=True, type=Path)
    parser.add_argument("--optics", type=Path, help="Rebuilt optical report")
    parser.add_argument("--decode-only", action="store_true", help="Do not claim new renders")
    args = parser.parse_args()
    require(sys.flags.optimize == 0, "Python assertions are required")
    out, scene = args.out.resolve(), args.scene.resolve()
    require(not out.is_relative_to(ROOT), "build outside checkout")
    out.mkdir(parents=True)
    require(sha(scene / "scene.json") == REFERENCE["scene_sha256"], "CAD inputs")
    if args.optics:
        for file in ("frames.csv", "nominal.npz"):
            require(sha(args.optics / "data" / file) == sha(OPTICS / "data" / file), file)
    for key, value in REFERENCE["media"].items():
        require(sha(FILM / key) == value["sha256"], key)
    for sub in ("maps", "fields"):
        (out / sub).mkdir()
    execute("board_maps", "--scene", scene / "scene.json", "--out", out / "maps")
    execute("fields", "--bake", out / "fields/fields.npz")
    common = ["--work", out]
    execute("produce", "build", *common)
    execute("verify", "--raw", scene, *common, "--output", FILM, "--check")
    result = {"version": "v0.6.10", "decoded_originals": 3, "status": "DECODE_ONLY"}
    if not args.decode_only:
        for action, opts in (
            ("stills", ["--raw", scene]),
            ("render", ["--raw", scene]),
            ("mux", []),
            ("inline", []),
            ("render", ["--vertical", "--raw", scene]),
            ("mux", ["--vertical"]),
        ):
            execute("produce", action, *opts, *common)
        for srt in FILM.glob("*.zh-CN.srt"):
            shutil.copyfile(srt, out / "out" / srt.name)
        execute("verify", "--raw", scene, *common)
        generated = json.loads((out / "out/release.json").read_bytes())
        for key, value in REFERENCE.items():
            if key != "media":
                require(generated[key] == value, key)
        require(sorted(REFERENCE["media"]) == sorted(generated["media"]), "media files")
        frames, same = 0, []
        for name, prior in REFERENCE["media"].items():
            row = generated["media"][name]
            for key in ("size", "duration", "frames", "cues"):
                require(row.get(key) == prior.get(key), f"{name} {key}")
            frames += row.get("frames", 0)
            if row["sha256"] == prior["sha256"]:
                same.append(name)
        require(frames == 5000, "missing video frames")
        result.update(status="PASS", frames=frames, byte_identical=same, rendered_movies=3, posters=2)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
