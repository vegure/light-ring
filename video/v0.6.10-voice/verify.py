"""Decode both generations. Check every frame, the two speech intervals and chapter/track metadata."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess as sp

import numpy as np
from scipy.signal import correlate

from captions import generate
from edit import HERE, BASE, ORIGINAL, NAME, FF, pcm, probe

SPEECH = ((1.23, 3.38), (5.36, 8.42))
SR = 48000


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def sample_strip(f, size, colors=False, at=None):
    w, h = size
    spec = ["-ss", str(at)] if at is not None else []
    span = ["-t", "10"] if at is not None else []
    fmt = "rgb24" if colors else "gray"
    raw = sp.check_output(
        [
            *FF,
            "-xerror",
            *spec,
            "-i",
            f,
            *span,
            "-map",
            "0:v:0",
            "-vf",
            f"scale={w}:{h}:in_color_matrix=bt709:flags=area,format={fmt}",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    return np.frombuffer(raw, dtype=np.uint8).reshape((-1, h, w, 3 if colors else 1))


def picture(base, new, tall, start, rate):
    # Same scale on either side of the two edits, preserving the original frame order.
    dims = (90, 160) if tall else (160, 90)
    a, b = sample_strip(base, dims), sample_strip(new, dims)
    n = int(start * rate)
    length = 28 if tall else 48
    require(len(a) == length * rate and len(b) == (length + 10) * rate, "decoded length")
    worst = 0
    for i, x in enumerate(a):
        y = b[i if i < n else i + 10 * rate]
        worst = max(worst, np.square(x.astype(np.float32) - y).mean())
    psnr = 10 * math.log10(255**2 / max(float(worst), 1e-12))
    require(psnr > 32, "retained shots")
    # Use a fixed region inside the lamp only. Titles and waveform cannot pass this check.
    c = sample_strip(new, (180, 320) if tall else (320, 180), True, start)
    require(len(c) == 10 * rate, "voice frames")
    cx, cy = (90, 141) if tall else (216, 76)
    for i, frame in enumerate(c):
        y, x = np.ogrid[: len(frame), : frame.shape[1]]
        radius = ((x - cx) ** 2 + ((y - cy) / 0.74) ** 2) ** 0.5
        body = frame[(radius >= 19) & (radius < 49)].astype(int)
        r, g, b = body.T
        t = i / rate
        if 1 <= t < 3.8:
            ok = np.count_nonzero((np.minimum(g, b) > r + 48) & (abs(g - b) < 49)) > 24
        elif 3.8 <= t < 5:
            ok = np.count_nonzero((r > g + 18) & (g > b + 20)) > 24
        elif 5 <= t < 9.4:
            ok = np.count_nonzero((b > g + 33) & (b > r + 55)) > 24
        else:
            ok = np.max(r) > 156 and np.max(g) > 156 and np.max(b) > 156
        require(ok, f"unexpected lamp colour at +{t:.3f}s")
    return round(psnr, 2)


def sound(base, new, start, length):
    a = pcm(base)[: SR * (length - 10)].mean(1)
    b = pcm(new)
    require(len(b) >= SR * length and np.abs(b).max() < 1, "missing audio or clipping")
    b = b[: SR * length].mean(1)
    original = pcm(HERE / "dialogue.wav").mean(1)
    require(len(original) == 10 * SR, "dialogue duration")
    cut = round(start * SR)
    for aa, bb in ((a[:cut], b[:cut]), (a[cut:], b[cut + 10 * SR :])):
        require(np.corrcoef(aa, bb)[0, 1] > 0.97, "retained soundtrack")
    timings = []
    for first, last in SPEECH:
        x, y = round(first * SR), round(last * SR)
        clip = original[x:y].astype(np.float64)
        mixed = b[cut + x : cut + y].astype(np.float64)
        similarity = np.corrcoef(clip, mixed)[0, 1]
        delay = int(correlate(mixed, clip, method="fft").argmax() - (len(clip) - 1))
        require(similarity > 0.90 and abs(delay) < 48, "speech delay or level")
        timings.append(
            {
                "at_s": round(start + first, 2),
                "delay_samples": delay,
                "correlation": round(float(similarity), 4),
            }
        )
    return timings


def tracks(new, size, fps, length, channels):
    info = probe(new)
    v, a = info["streams"][:2]
    require((v["width"], v["height"]) == size and v["avg_frame_rate"] == f"{fps}/1", "size and rate")
    require(
        v["codec_name"] == "h264"
        and v["pix_fmt"] == "yuv420p"
        and v["color_range"] == "tv"
        and all(v[k] == "bt709" for k in ("color_space", "color_primaries", "color_transfer")),
        "colour",
    )
    require(a["codec_name"] == "aac" and int(a["sample_rate"]) == SR and a["channels"] == channels, "AAC")
    require(
        all(abs(float(i["duration"]) - length) < 0.001 for i in (v, a, info["format"])), "track durations"
    )
    body = new.read_bytes()
    require(0 < body.index(b"moov") < body.index(b"mdat"), "progressive playback")
    frames = json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "frame=best_effort_timestamp_time,key_frame",
                "-of",
                "json",
                new,
            ]
        )
    )["frames"]
    require(
        len(frames) == length * fps
        and all(
            abs(float(f["best_effort_timestamp_time"]) - i / fps) < 0.00001 for i, f in enumerate(frames)
        ),
        "presentation timestamps",
    )
    return info["chapters"], frames


def metadata(base, new, size, start, fps, length):
    after, frames = tracks(new, size, fps, length, 2)
    if fps == 25:
        require(new.stat().st_size < 10_000_000, "inline size")
    before = probe(base)["chapters"]
    require(
        len(after) == len(before) + 1
        and float(after[-2]["start_time"]) == start
        and float(after[-2]["end_time"]) == start + 10,
        "chapter",
    )
    for i, ch in enumerate(before):
        c = after[i] if i != len(before) - 1 else after[-1]
        require(
            ch["tags"] == c["tags"]
            and all(
                int(ch[k]) + (10000 if i == len(before) - 1 else 0) == int(c[k]) for k in ("start", "end")
            ),
            "chapter order",
        )
    for t in (start, start + 1, start + 3.8, start + 5, start + 10):
        require(frames[round(t * fps)]["key_frame"], f"seek {t}")
    return len(after)


def excerpt(master, new):
    chapters, frames = tracks(new, (960, 540), 25, 10, 1)
    require(not chapters and new.stat().st_size < 800_000, "standalone excerpt")
    for t in (0, 1, 3.8, 5, 9.4):
        require(frames[round(t * 25)]["key_frame"], f"excerpt seek {t}")
    expected = sample_strip(master, (160, 90), at=44)[::2]
    actual = sample_strip(new, (160, 90))
    require(len(expected) == len(actual) == 250, "excerpt frame count")
    worst = np.square(expected.astype(np.float32) - actual).mean(axis=(1, 2, 3)).max()
    psnr = 10 * math.log10(255**2 / max(float(worst), 1e-12))
    require(psnr > 28, f"excerpt picture {psnr:.2f} dB")
    reference = pcm(master)[44 * SR : 54 * SR].mean(1)
    audio = pcm(new)[: 10 * SR].mean(1)
    require(len(audio) == 10 * SR and np.max(np.abs(audio)) < 1, "excerpt audio")
    similarity = float(np.corrcoef(audio, reference)[0, 1])
    delay = int(correlate(audio, reference, method="fft").argmax() - len(reference) + 1)
    require(similarity > 0.95 and abs(delay) < 48, "excerpt sound and alignment")
    print(f"PASS {new.name} | 250 frames | {psnr:.2f} dB | correlation {similarity:.4f} | offset {delay}")
    return dict(
        name=new.name,
        size=[960, 540],
        bytes=new.stat().st_size,
        fps=25,
        duration_s=10,
        frames=len(frames),
        min_thumbnail_psnr_db=round(psnr, 2),
        correlation=round(similarity, 4),
        delay_samples=delay,
    )


def verify(folder, subtitles):
    result = {"version": "v0.6.10", "kind": "simulated voice interaction", "films": [], "sha256": {}}
    for tail, size, fps in (
        ("", (1920, 1080), 50),
        ("-inline", (1280, 720), 25),
        ("-short", (1080, 1920), 50),
    ):
        tall = tail == "-short"
        length, start = (38, 25.4) if tall else (58, 44)
        src = ORIGINAL / (BASE + tail + ".mp4")
        dst = folder / (NAME + tail + ".mp4")
        chapters = metadata(src, dst, size, start, fps, length)
        psnr = picture(src, dst, tall, start, fps)
        timing = sound(src, dst, start, length)
        result["films"].append(
            dict(
                name=dst.name,
                size=list(size),
                bytes=dst.stat().st_size,
                fps=fps,
                duration_s=length,
                frames=length * fps,
                voice_start_s=start,
                chapters=chapters,
                min_thumbnail_psnr_db=psnr,
                dialogue=timing,
            )
        )
        result["sha256"][dst.name] = sha256(dst.read_bytes()).hexdigest()
        print(f"PASS {dst.name} | {length * fps} frames | {psnr:.2f} dB | {timing}", flush=True)
    clip = folder / (NAME + "-excerpt.mp4")
    result["excerpt"] = excerpt(folder / (NAME + ".mp4"), clip)
    result["sha256"][clip.name] = sha256(clip.read_bytes()).hexdigest()
    for tail in ("", "-short"):
        for lang in ("en", "zh-CN"):
            file = subtitles / (NAME + tail + "." + lang + ".srt")
            require(file.read_text() == generate(bool(tail), lang == "en"), file.name)
            result["sha256"][file.name] = sha256(file.read_bytes()).hexdigest()
    result["sha256"]["dialogue.wav"] = sha256((HERE / "dialogue.wav").read_bytes()).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--films", type=Path, help="test new encodes without requiring identical hashes")
    parser.add_argument("--subtitles", type=Path, default=HERE, help="folder of generated SRT files")
    parser.add_argument("--report", type=Path, help="write the measurements to a new file")
    opts = parser.parse_args()
    data = verify(opts.films or HERE, opts.subtitles)
    if opts.report:
        with opts.report.open("x") as out:
            out.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    elif not opts.films:
        reference = json.loads((HERE / "checks.json").read_text())
        require(data["sha256"] == reference["sha256"], "media hashes")
        for key in ("name", "size", "bytes", "fps", "duration_s", "frames"):
            require(data["excerpt"][key] == reference["excerpt"][key], f"excerpt {key}")
        for measured, saved in zip(data["films"], reference["films"], strict=True):
            for key in ("name", "size", "bytes", "fps", "duration_s", "frames", "voice_start_s", "chapters"):
                require(measured[key] == saved[key], f"metadata {key}")
            require(
                abs(measured["min_thumbnail_psnr_db"] - saved["min_thumbnail_psnr_db"]) < 1,
                "thumbnail reference",
            )
            for a, b in zip(measured["dialogue"], saved["dialogue"], strict=True):
                require(
                    a["at_s"] == b["at_s"]
                    and abs(a["delay_samples"] - b["delay_samples"]) < 48
                    and abs(a["correlation"] - b["correlation"]) < 0.02,
                    "dialogue reference",
                )
