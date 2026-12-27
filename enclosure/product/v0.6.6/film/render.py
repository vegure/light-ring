#!/usr/bin/env python3
"""Generate and package the 3D assembly film on a Mac with Metal and FFmpeg."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from assembly import studio
from gfx import W, H, HERE
from scenes import frame, hero
from script import SHOTS, FPS, export


def clip(st, index, target, crf):
    # A cut is always a keyframe, so the interactive manual can seek directly.
    shot = SHOTS[index]
    temporary = target.with_suffix(".part.mp4")
    args = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgba",
        "-video_size",
        f"{W}x{H}",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-preset",
        "slow",
        "-profile:v",
        "high",
        "-level:v",
        "4.1",
        "-g",
        str(2 * FPS),
        "-threads",
        "6",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-video_track_timescale",
        "90000",
        str(temporary),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as enc:
        try:
            for f in range(shot.sec * FPS):
                rgba = frame(st, index, f / FPS)
                enc.stdin.write(rgba.tobytes())
        finally:
            enc.stdin.close()
        if enc.wait():
            raise RuntimeError(shot.key)
    temporary.replace(target)


def movie(st, dest, parts, crf):
    export(dest)
    hero(st).convert("RGB").save(dest / "cover.png", compress_level=7)
    fingerprint = sha256()
    for name in ("gfx.py", "studio.mm", "overlay.py", "assembly.py", "scenes.py", "render.py", "script.py"):
        fingerprint.update((HERE / name).read_bytes())
    fingerprint.update(f"SS{st.ss} CRF{crf}".encode())
    folder = parts / fingerprint.hexdigest()[:20]
    folder.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    files = []
    for index, shot in enumerate(SHOTS):
        target = folder / f"{index + 1:02}-{shot.key}.mp4"
        files.append(f"file '{target.name}'\n")
        if not target.exists():
            clip(st, index, target, crf)
        print(
            f"{index + 1:02} {shot.title}  {shot.sec:2}s   {target.stat().st_size / 1e6:5.2f} MB   "
            f"elapsed {time.monotonic() - start:.1f}s",
            flush=True,
        )
    concat = folder / "list.txt"
    concat.write_text("".join(files))
    tmp = dest / "assembly.part.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-i",
            str(concat),
            "-f",
            "ffmetadata",
            "-i",
            str(dest / "chapters.txt"),
            "-map",
            "0:v",
            "-map_metadata",
            "1",
            "-map_chapters",
            "1",
            "-an",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        check=True,
    )
    tmp.replace(dest / "assembly.mp4")
    subprocess.run([sys.executable, str(HERE / "player.py"), "--out", str(dest / "index.html")], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path)
    ap.add_argument("--fixtures", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--cache", type=Path, help="Optional local shot cache outside the product folder")
    ap.add_argument("--ss", type=int, choices=[1, 2, 3], default=2)
    ap.add_argument("--crf", type=float, default=18.0)
    ap.add_argument("--proof", type=Path, help="Save 5 samples for each shot instead of encoding MP4")
    args = ap.parse_args()
    if not __debug__:
        raise RuntimeError("Do not disable geometry checks")
    st = studio(args.scene, args.fixtures, args.ss)
    if args.proof:
        args.proof.mkdir(exist_ok=True, parents=True)
        hero(st).convert("RGB").save(args.proof / "00.jpg", quality=95)
        for i, shot in enumerate(SHOTS):
            for part in [0.01, 0.20, 0.53, 0.88, 0.99]:
                image = frame(st, i, part * shot.sec)
                image.convert("RGB").save(args.proof / f"{i + 1:02}_{part:.2f}.jpg", quality=95)
        return
    if args.cache and args.cache.resolve().is_relative_to(HERE.parent):
        ap.error("Use a cache outside the product folder.")
    with tempfile.TemporaryDirectory() as directory:
        movie(st, args.out, args.cache or Path(directory), args.crf)


if __name__ == "__main__":
    main()
