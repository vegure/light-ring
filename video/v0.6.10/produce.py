# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "Pillow>=10"]
# ///
"""Render and encode the Light Ring v0.6.10 promotional masters on macOS."""

import argparse
from pathlib import Path
import subprocess
import time

from fields import SOURCE, FPS, audio_cut
from studio import Studio, HERE
from direction import direct
from typography import overlay

FF = ["ffmpeg", "-nostdin", "-filter_threads", "2", "-v", "error", "-nostats", "-y"]
COLOR = ["-color_primaries", "bt709", "-colorspace", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
MASTER = [
    (0, "Light Ring"),
    (6, "USB-C 与中心键"),
    (8, "整机分解"),
    (14, "三圈 76 颗 RGB 灯珠"),
    (16, "四段绝缘导热件"),
    (18, "封闭底座与低脚垫"),
    (20, "氛围灯"),
    (24, "音乐律动"),
    (32, "水平仪"),
    (36, "转盘"),
    (40, "指南针"),
    (44, "Light Ring · v0.6.10"),
]
FINAL = "Light-Ring-v0.6.10"


def compile_engine(work):
    d = work / "obj"
    d.mkdir(exist_ok=True, parents=True)
    subprocess.run(
        [
            "/usr/bin/clang++",
            "-std=c++17",
            "-O3",
            "-fobjc-arc",
            "-dynamiclib",
            "-framework",
            "Foundation",
            "-framework",
            "Metal",
            HERE / "stage.mm",
            "-o",
            d / "stage.dylib",
        ],
        check=True,
    )


def check_frame_bounds(s, t, vertical=False):
    for text, x, y, u, v in s.boxes:
        w, h = (1080, 1920) if vertical else (1920, 1080)
        if x < 0.025 * w or y < 0.02 * h or u > w * 0.975 or v > h * 0.98:
            raise ValueError(
                f"Caption out of safe area at {t}: {text} ({x:.1f}, {y:.1f})-({u:.1f}, {v:.1f})"
            )


def stills(s, path):
    # Two finished stills at the same lens and lighting as the long film.
    path.mkdir(exist_ok=True, parents=True)
    for t, key in [(3.32, "cover"), (12.40, "exploded")]:
        c = direct(s, t)
        c.samples = 16
        im = s.frame()
        dest = path / f"{FINAL}-{key}-4K.png"
        out = overlay(im, s, t, still=key).convert("RGB")
        out.save(dest)
        check_frame_bounds(s, t)
        print(dest, flush=True)


def run(s, folder, chapters, total, vertical, draft, only):
    folder.mkdir(parents=True, exist_ok=True)
    if vertical:
        from portrait import shoot
    for idx, (begin, label) in enumerate(chapters):
        if only and idx not in only:
            continue
        a = round(begin * FPS)
        b = round(chapters[idx + 1][0] * FPS) if idx + 1 < len(chapters) else total * FPS
        tmp = folder / f"roll-{idx:02d}.incomplete.mp4"
        path = folder / f"roll-{idx:02d}.mp4"
        # High profile AVC with Rec.709 explicitly set on the RGB→YUV conversion.
        # All chapters begin with an IDR and have a common 90 kHz timescale.
        preset = "veryfast" if draft else "fast"
        crf = "20" if draft else "16"
        lvl = "4.2"
        cmd = FF + [
            "-f",
            "rawvideo",
            "-s",
            f"{s.width}x{s.height}",
            "-pix_fmt",
            "rgba",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
            "-an",
            "-vf",
            "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-maxrate",
            "9200k",
            "-bufsize",
            "12000k",
            "-preset",
            preset,
            "-crf",
            crf,
            "-profile:v",
            "high",
            "-level:v",
            lvl,
            "-g",
            str(FPS * 2),
            "-bf",
            "3",
            *COLOR,
            "-video_track_timescale",
            "90000",
            tmp,
        ]
        clock = time.monotonic()
        print(f"[{idx:02d}] {label} / {a}–{b - 1}", flush=True)
        pro = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for i in range(a, b):
                t = i / FPS
                if vertical:
                    im = shoot(s, t, draft)
                else:
                    c = direct(s, t)
                    # More rays on macro shots. Even the stopped-down shots have
                    # sub-pixel jitter to antialias the real component edges.
                    c.samples = (
                        (5 if c.aperture else 1)
                        if draft
                        else (
                            24
                            if c.aperture and t < 2.0
                            else 15
                            if c.aperture
                            else 7
                        )
                    )
                    im = overlay(s.frame(), s, t)
                check_frame_bounds(s, t, vertical)
                pro.stdin.write(im.tobytes())
                if (i - a + 1) % 100 == 0:
                    print(
                        f"  frame {i + 1}/{b}  {(i + 1 - a) / (time.monotonic() - clock):.1f} fps",
                        flush=True,
                    )
        finally:
            pro.stdin.close()
            exit_code = pro.wait()
        if exit_code:
            raise RuntimeError(f"encoder {exit_code}")
        if count(tmp) != b - a:
            raise ValueError(f"Incomplete shot {idx}")
        tmp.replace(path)
        print("  OK", path.name, path.stat().st_size, round(time.monotonic() - clock, 2), flush=True)


def count(path):
    return int(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=nb_frames",
                "-of",
                "csv=p=0",
                path,
            ],
            text=True,
        ).strip()
    )


def assemble(folder, chapters, total, out, vertical):
    shots = folder / "list.ffconcat"
    seq = "ffconcat version 1.0\n"
    ffm = folder / "film.ffmeta"
    title = "Light Ring v0.6.10 · " + ("竖屏短片" if vertical else "三圈光，五种玩法")
    meta = ";FFMETADATA1\ntitle=" + title + "\nartist=Light Ring\ncomment=结构与灯效为模拟画面。\n"
    for i, (t, name) in enumerate(chapters):
        end = chapters[i + 1][0] if i + 1 < len(chapters) else total
        file = folder / f"roll-{i:02d}.mp4"
        if count(file) != round((end - t) * FPS):
            raise RuntimeError(file)
        seq += f"file '{file.name}'\nduration {end - t:.6f}\n"
        meta += f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(t * 1000)}\nEND={round(end * 1000)}\ntitle={name}\n"
    shots.write_text(seq)
    ffm.write_text(meta)
    cmd = FF + ["-f", "concat", "-safe", "1", "-i", shots]
    # Copy the user's AAC packets as-is for the full-length edition. The short
    # edit uses a 28 s excerpt with fades, no new or downloaded music.
    audio, trim = audio_cut(14) if vertical else (["-i", SOURCE], "")
    cmd += [
        *audio,
        "-f",
        "ffmetadata",
        "-i",
        ffm,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_chapters",
        "2",
        "-map_metadata",
        "2",
        "-c:v",
        "copy",
        *COLOR,
        "-bsf:v",
        "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0",
    ]
    if vertical:
        cmd += [
            "-af",
            f"{trim},atrim=duration=28,afade=t=in:st=0:d=0.31,afade=t=out:st=26.73:d=1.27",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
        ]
    else:
        cmd += ["-c:a", "copy"]
    cmd += ["-video_track_timescale", "90000", "-movflags", "+faststart+write_colr", out]
    subprocess.run(cmd, check=True)
    if count(out) != total * FPS:
        raise ValueError("Duration mismatch")
    print("Exported", out, flush=True)


def inline(source, destination, work):
    """README edit. Retain even source frames and every chapter boundary."""
    assert all(round(t * FPS) % 2 == 0 for t, _ in MASTER)
    prefix = work / "inline-x264"
    for iteration in (1, 2):
        command = FF + [
            "-threads", "2", "-i", source, "-map", "0:v:0", "-vf",
            "select='not(mod(n,2))',setpts=N/(25*TB),scale=1280:720:flags=lanczos+accurate_rnd",
            "-r", "25", "-fps_mode", "cfr", "-pix_fmt", "yuv420p", "-c:v", "libx264",
            "-threads:v", "3", "-preset", "medium", "-profile:v", "high", "-level:v", "3.1",
            "-b:v", "1380k", "-g", "50", "-force_key_frames", ",".join(str(t) for t, _ in MASTER),
            "-forced-idr", "1", "-pass", str(iteration), "-passlogfile", prefix, *COLOR,
        ]
        if iteration == 1:
            command += ["-an", "-f", "null", "-"]
        else:
            command += [
                "-map", "0:a:0", "-map_chapters", "0", "-map_metadata", "0",
                "-af", "atrim=duration=48", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                "-video_track_timescale", "90000", "-movflags", "+faststart+write_colr", destination,
            ]
        subprocess.run(command, check=True)
    if count(destination) != 48 * 25 or destination.stat().st_size >= 9_500_000:
        raise ValueError("README clip duration or file size")
    print("Exported", destination, destination.stat().st_size, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", choices=["build", "stills", "render", "mux", "inline"])
    p.add_argument("--raw", type=Path, help="registered assembly scene for v0.6.10")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--draft", action="store_true")
    p.add_argument("--vertical", action="store_true")
    a = p.parse_args()
    if a.job == "build":
        compile_engine(a.work)
        return
    if a.vertical:
        from portrait import SHORT

        chapters = SHORT
    else:
        chapters = MASTER
    total = 28 if a.vertical else 48
    kind = "portrait" if a.vertical else "main"
    folder = a.work / (("draft-" if a.draft else "master-") + kind)
    path = a.output or (a.work / "out")
    path.mkdir(exist_ok=True, parents=True)
    suffix = ("-short" if a.vertical else "") + ("-draft" if a.draft else "")
    movie = path / f"{FINAL}{suffix}.mp4"
    if a.job == "inline":
        if a.vertical or a.draft:
            p.error("inline requires the final full-length master")
        inline(movie, path / f"{FINAL}-inline.mp4", a.work)
        return
    if a.job == "mux":
        assemble(folder, chapters, total, movie, a.vertical)
        return
    if not a.raw:
        p.error("--raw is required for rendering")
    w, h = (1280, 720) if a.draft else (1920, 1080)
    if a.job == "stills":
        w, h = 3840, 2160
    if a.vertical:
        w, h = (720, 1280) if a.draft else (1080, 1920)
    s = Studio(a.work, a.raw, w, h)
    if a.job == "stills":
        stills(s, path)
    else:
        run(s, folder, chapters, total, a.vertical, a.draft, a.only)


if __name__ == "__main__":
    main()
