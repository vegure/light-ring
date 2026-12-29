"""Composite the model, animated labels, English audio and both delivery cuts."""

import argparse
import csv
import subprocess
import time
from pathlib import Path

from PIL import Image

from render import COUNT, DURATION, EVENTS, FPS, HERE, SIZE
from overlay import SPEECH, composite, poster

NAME = "Agent-Sync"
FF = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-n", "-filter_threads", "2"]
CHAPTERS = [s["at"] for s in EVENTS["scenes"]]


def captions():
    lines = [
        (
            0,
            2.5,
            "概念演示 · 电脑与灯环同步",
            "Concept demo · Agent linked to Light Ring",
        ),
        (2.5, 3.58, "轻点，再按住中心键", "Tap, then hold the button."),
        (5.72, 6.5, "松开发送", "Release to send."),
        (6.5, 11, "蓝光旋转 · 正在执行 12 项测试", "Blue sweep · Running 12 tests"),
        (15.5, 16.56, "轻点，再按住回复", "Tap, then hold to reply."),
        (19, 21.5, "正在重试第 12 项", "Retrying test 12"),
        (24.5, 25.64, "轻点，再按住提问", "Tap, then hold to ask."),
        (29, 31, "紫光旋转 · 正在查询额度", "Violet sweep · Checking plan usage"),
        (
            36.69,
            38,
            "示例 · 本时段剩 75%，本周剩 50%",
            "Example · 75% left now, 50% this week",
        ),
        (38, DURATION, "Light Ring · Agent 状态同步", "Light Ring · Agent Sync"),
    ]
    for start, end, who, en, zh in SPEECH:
        label = "You" if who == "user" else "Agent"
        role = "你" if who == "user" else "Agent"
        lines.append((start, end, f"【{role}】{zh}", f"[{label}] {en}"))
    return sorted(lines)


def srt(language):
    def fmt(seconds):
        sec, ms = divmod(round(seconds * 1000), 1000)
        return f"00:00:{sec:02d},{ms:03d}"

    blocks = []
    for j, (a, b, zh, en) in enumerate(captions(), 1):
        blocks.append(
            f"{j}\n{fmt(a)} --> {fmt(b)}\n{zh if language == 'zh-CN' else en}\n"
        )
    return "\n".join(blocks)


def chapters():
    meta = [";FFMETADATA1"]
    for s in EVENTS["scenes"]:
        meta.extend(
            (
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={round(s['at'] * 1000)}",
                f"END={round(s['until'] * 1000)}",
                f"title={s['zh']}",
            )
        )
    return "\n".join(meta) + "\n"


def encode(work, target, lite):
    rate = FPS // 2 if lite else FPS
    # A single x264 worker makes the rate-constrained web cut reproducible.
    frames = ",".join(str(int(start * rate) / rate) for start in CHAPTERS)
    source = (
        ["-threads", "3", "-i", str(target / (NAME + ".mp4"))]
        if lite
        else [
            "-f",
            "rawvideo",
            "-s",
            "1920x1080",
            "-pix_fmt",
            "rgba",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
        ]
    )
    convert = (
        "fps=25:start_time=0:round=up,scale=960:540:flags=lanczos:"
        "in_color_matrix=bt709:out_color_matrix=bt709:in_range=tv:out_range=tv"
        if lite
        else "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd"
    )
    convert += ",format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
    return [
        *FF,
        *source,
        "-i",
        str(HERE / "score.wav"),
        "-f",
        "ffmetadata",
        "-i",
        str(work / "chapters.txt"),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata:g",
        "-1",
        "-map_chapters",
        "2",
        "-metadata",
        "title=Light Ring · Agent Sync · Concept",
        "-t",
        str(DURATION),
        "-vf",
        convert,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-threads:v",
        "1" if lite else "4",
        "-crf",
        "20" if lite else "15",
        "-maxrate",
        "640k" if lite else "8500k",
        "-bufsize",
        "1150k" if lite else "16000k",
        "-g",
        str(rate),
        "-force_key_frames",
        frames,
        "-color_range",
        "tv",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-video_track_timescale",
        "90000",
        "-c:a",
        "aac",
        "-b:a",
        "112k" if lite else "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(target / (NAME + ("-lite" if lite else "") + ".mp4")),
    ]


def compose(work, target):
    target.mkdir(parents=True, exist_ok=False)
    data = list(csv.DictReader((work / "track.csv").read_text().splitlines()))
    if len(data) != COUNT:
        raise ValueError("Plate tracking data is incomplete")
    for lang in ("zh-CN", "en"):
        (target / f"{NAME}.{lang}.srt").write_text(srt(lang), encoding="utf-8")
    (work / "chapters.txt").write_text(chapters(), encoding="utf-8")
    decode = [
        *FF,
        "-threads",
        "3",
        "-i",
        str(work / "clean.mp4"),
        "-an",
        "-vf",
        "scale=in_color_matrix=bt709:in_range=tv:out_range=full:flags=bicubic+accurate_rnd,"
        "format=rgba",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    n = SIZE[0] * SIZE[1] * 4
    clock = time.monotonic()
    with (
        subprocess.Popen(decode, stdout=subprocess.PIPE) as src,
        subprocess.Popen(encode(work, target, False), stdin=subprocess.PIPE) as enc,
    ):
        for i, row in enumerate(data):
            if int(row["frame"]) != i:
                raise ValueError("Track frame sequence")
            im = Image.frombytes("RGBA", SIZE, src.stdout.read(n))
            if i == 1765:
                poster(im.copy()).convert("RGB").save(
                    target / (NAME + ".jpg"), quality=94, subsampling=0, optimize=True
                )
            xy = float(row["key_x"]), float(row["key_y"])
            enc.stdin.write(composite(im, i, xy).tobytes())
            if (i + 1) % 250 == 0:
                print(i + 1, f"{time.monotonic() - clock:.1f} s", flush=True)
        enc.stdin.close()
        if src.stdout.read(1) or src.wait() or enc.wait():
            raise RuntimeError("Plate sequence or encoder failure")
    subprocess.run(encode(work, target, True), check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    compose(args.work.resolve(), args.out.resolve())
