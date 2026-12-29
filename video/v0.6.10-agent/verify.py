"""Verify local or rebuilt Agent cuts. No network, account or attached device."""

import argparse
import hashlib
import json
import subprocess
import wave
from pathlib import Path
from fractions import Fraction

import numpy as np
from PIL import Image
from scipy import signal

from render import (
    COUNT,
    EVENTS,
    FPS,
    HERE,
    RINGS,
    VOICE,
    PEAK,
    camera,
    cues,
    state,
    stroke,
)
from edit import NAME, captions, srt
from studio import Camera  # edit imports the release renderer through overlay

FF = [
    "ffmpeg",
    "-nostdin",
    "-v",
    "error",
    "-xerror",
    "-threads",
    "3",
    "-filter_threads",
    "2",
]
VIDEO = [NAME + ".mp4", NAME + "-lite.mp4"]
AUX = [NAME + x for x in (".jpg", ".zh-CN.srt", ".en.srt")]
SCENE_FILE = HERE.parents[1] / "assembly-mesh/scene/scene.json"
SCENE = json.loads(SCENE_FILE.read_text())
LED = np.asarray(SCENE["leds"])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan():
    require(
        SCENE["mechanical_version"] == SCENE["pcb_version"] == "0.6.10"
        and not SCENE["vents"],
        "Assembly mismatch",
    )
    require(
        LED.shape == (76, 2) and len(PEAK) == COUNT == 2000 and FPS == 50,
        "Timeline or LED geometry",
    )
    require(np.all((PEAK >= 0) & (PEAK <= 1)), "Invalid meter data")
    require(
        [s["at"] for s in EVENTS["scenes"]]
        == [0, 2.5, 6.5, 11, 15.5, 19, 21.5, 24.5, 29, 31, 38],
        "Scene navigation",
    )
    require(
        [s["until"] for s in EVENTS["scenes"]]
        == [s["at"] for s in EVENTS["scenes"][1:]] + [40],
        "Discontinuous timeline",
    )
    require(
        [x["usedPercent"] for x in EVENTS["session"]["sample_limits"]] == [25, 50],
        "Fictional used amounts",
    )
    require(
        len(EVENTS["turns"]) == 6, "Expected three questions/commands and three answers"
    )
    windows = EVENTS["raw_press_windows_s"]
    require(len(windows) == 6, "Button sequence")
    for j, (tap, hold) in enumerate(zip(windows[::2], windows[1::2])):
        d = EVENTS["turns"][2 * j]
        require(
            0 < tap[1] - tap[0] < 0.25
            and 0.1 < hold[0] - tap[1] < 0.35
            and hold[0] + 0.52 <= d["at"] < d["until"] <= hold[1]
            and hold[1] - hold[0] < 8,
            "Press timing",
        )
        require(state(d["at"])["id"] in VOICE and d["role"] == "user", "Voice order")
    for d in EVENTS["turns"]:
        segment = PEAK[int(FPS * d["at"]) : int(FPS * d["until"])]
        require(np.count_nonzero(segment > 0.1) > 25, "Missing voice activity")
    peak, low = 0.0, 0.0
    for i in range(COUNT):
        t = i / FPS
        row = state(t)
        require(0 <= stroke(t) <= 0.35001, "Button travel")
        led = cues(i)
        require(led.shape == (76, 3) and led.dtype == np.uint8, "LED cue")
        ma = float(led.sum()) * 12 / 255
        peak = max(peak, ma)
        if row["id"] == "fetch" or (row["id"] in VOICE and t - row["at"] >= 1):
            low = max(low, ma)
        if 32.3 <= t < 38:
            for ring, expected in zip(RINGS, [27, 12, 0]):
                require(
                    np.array_equal(led[ring].any(1), np.arange(len(ring)) < expected),
                    "LED quota positions",
                )
    require(peak <= 250 and low <= 30, "Animation budget")
    return {
        "rgb_dynamic_peak_ma": round(peak, 3),
        "record_or_fetch_peak_ma": round(low, 3),
        "model": "illustrative RGB channel sum only",
        "led_counts": [36, 24, 16],
        "example_on": [27, 12, 0],
        "turns": 6,
        "chapters": 11,
    }


def inspect(path, rate):
    data = path.read_bytes()
    require(
        0 < data.find(b"moov") < data.find(b"mdat") and b"ftyp" == data[4:8],
        "MP4 progressive playback",
    )
    doc = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_chapters",
                "-show_format",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    videos = [s for s in doc["streams"] if s["codec_type"] == "video"]
    audios = [s for s in doc["streams"] if s["codec_type"] == "audio"]
    require(len(videos) == len(audios) == 1, "A/V tracks")
    v, a = videos[0], audios[0]
    require(
        v["codec_name"] == "h264"
        and v["pix_fmt"] == "yuv420p"
        and v["color_space"] == "bt709",
        "Video profile",
    )
    require(
        a["codec_name"] == "aac"
        and int(a["sample_rate"]) == 48000
        and a["channels"] == 2,
        "Audio profile",
    )
    require(
        all(
            float(x["start_time"]) == 0 and abs(float(x["duration"]) - 40) < 0.001
            for x in [a, v, doc["format"]]
        ),
        "A/V alignment",
    )
    require(
        Fraction(v["avg_frame_rate"]) == rate and int(v["nb_frames"]) == rate * 40,
        "Running time",
    )
    require(
        (v["width"], v["height"]) == ((1920, 1080) if rate == 50 else (960, 540)),
        "Resolution",
    )
    ch = [
        (float(c["start_time"]), float(c["end_time"]), c["tags"]["title"])
        for c in doc["chapters"]
    ]
    require(
        ch == [(s["at"], s["until"], s["zh"]) for s in EVENTS["scenes"]], "MP4 chapters"
    )
    frames = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time,flags",
                "-of",
                "json",
                str(path),
            ]
        )
    )["packets"]
    timestamps = sorted(float(s["pts_time"]) for s in frames)
    require(
        np.allclose(timestamps, np.arange(rate * 40) / rate, atol=0.00001),
        "Video timestamps",
    )
    keys = {round(float(s["pts_time"]) * rate) for s in frames if "K" in s["flags"]}
    require(all(int(t * rate) in keys for t, _, _ in ch), "Missing chapter keyframe")
    return {
        "bytes": len(data),
        "dimensions": [v["width"], v["height"]],
        "fps": rate,
        "seconds": 40,
    }


def sound(path, reference):
    buf = subprocess.check_output(
        [*FF, "-i", str(path), "-map", "0:a:0", "-f", "f32le", "pipe:1"]
    )
    audio = np.frombuffer(buf, dtype="<f4").reshape(-1, 2)
    require(len(reference) <= len(audio) < len(reference) + 1024, "Decoded AAC length")
    require(np.abs(audio).max() < 1, "Clipped audio")
    audio = audio[: len(reference)].mean(axis=1)
    offsets = []
    sims = []
    for d in EVENTS["turns"]:
        a, b = (round(d[k] * 48000) for k in ("at", "until"))
        x = reference[a:b]
        y = audio[a:b]
        lag = np.argmax(signal.correlate(y, x, mode="full", method="fft")) - (
            len(x) - 1
        )
        offsets.append(int(lag))
        sims.append(float(np.corrcoef(x, y)[0, 1]))
    require(
        max(map(abs, offsets)) <= 2 and min(sims) > 0.97, "Audio shifted or changed"
    )
    return {"aac_lag_samples": offsets, "min_correlation": round(min(sims), 4)}


def sample(image, t):
    # Evaluate the decoded movie, not a second copy of the RGB cue buffer.
    view = Camera(480, 270, 1, t)
    camera(view, t, 8.34)
    at = np.rint([view.project((x, y, SCENE["front_h"])) for x, y in LED]).astype(int)
    return image[at[:, 1], at[:, 0]].astype(int).T


def watch(path, rate):
    w, h = 480, 270
    thumb = []
    matched = 0
    marked = set()
    with subprocess.Popen(
        [
            *FF,
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            "scale=480:270:flags=area:in_color_matrix=bt709,format=rgb24",
            "-fps_mode",
            "passthrough",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
    ) as p:
        for i in range(40 * rate):
            t = i / rate
            data = p.stdout.read(w * h * 3)
            require(len(data) == w * h * 3, f"Short frame {i}")
            im = np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
            if i % (rate // 25) == 0:
                thumb.append(im[::5, ::5].copy())
            if t < 39.65:
                require(
                    im[:, :220].max() > 185 and im[:, 230:].max() > 70,
                    f"Missing graphics or product at {t}",
                )
            if 32.4 <= t <= 37.5:
                red, green, blue = sample(im, t)
                mask = (green > 150) & (green - red > 85)
                magenta = (red > 150) & (blue > 165) & (blue - green > 55)
                require(
                    set(np.flatnonzero(mask)) == set(RINGS[0][:27]),
                    f"Decoded outer gauge {t}",
                )
                require(
                    set(np.flatnonzero(magenta)) == set(RINGS[1][:12]),
                    f"Decoded middle gauge {t}",
                )
                matched += 1
            if t in (4, 9, 12, 17, 20, 23, 27, 30):
                r, g, b = sample(im, t)
                if t in (4, 17, 27):
                    ok = np.sum((g - r)[RINGS[2]] > 55) >= 3
                elif t in (9, 20):
                    ok = np.count_nonzero(b - r > 65) >= 12
                elif t == 12:
                    ok = np.count_nonzero(r - b > 65) >= 14
                elif t == 23:
                    ok = np.count_nonzero((g - b > 25) & (g - r > 70)) >= 70
                else:
                    ok = np.count_nonzero(b - g > 30) >= 4
                require(ok, f"Unexpected lamp color at {t}")
                marked.add(t)
        require(
            not p.stdout.read(1) and p.wait() == 0, "Extra frames or decoder failure"
        )
    require(matched > 125 and len(marked) == 8, "Missing visual checkpoints")
    return {
        "decoded_frames": 40 * rate,
        "gauge_frames_checked": matched,
        "color_checks_s": sorted(marked),
    }, np.stack(thumb)


def review(folder):
    filenames = VIDEO + AUX
    evidence = {
        "sources": {n: digest(HERE / n) for n in ("score.wav", "events.json")},
        "files": {n: digest(folder / n) for n in filenames},
        "timeline": plan(),
        "movies": {},
    }
    with wave.open(str(HERE / "score.wav"), "rb") as src:
        require(src.getparams()[:4] == (2, 2, 48000, 1920000), "Stereo mix")
        reference = (
            np.frombuffer(src.readframes(src.getnframes()), "<i2")
            .reshape(-1, 2)
            .mean(1)
            / 32768.0
        )
    with Image.open(folder / (NAME + ".jpg")) as poster:
        require(poster.format == "JPEG" and poster.size == (1920, 1080), "Poster")
        poster.verify()
    for lang in ("zh-CN", "en"):
        require(
            (folder / f"{NAME}.{lang}.srt").read_text() == srt(lang),
            "Subtitle text and timing",
        )
    cueset = captions()
    require(
        all(0 <= a < b <= 40 for a, b, *_ in cueset)
        and all(p[1] <= q[0] for p, q in zip(cueset, cueset[1:])),
        "Overlapping subtitles",
    )
    evidence["timeline"]["subtitles_per_language"] = len(cueset)
    thumbs = []
    for name, rate in zip(VIDEO, (50, 25)):
        path = folder / name
        info = inspect(path, rate)
        info.update(sound(path, reference))
        frames, thumb = watch(path, rate)
        info.update(frames)
        evidence["movies"][name] = info
        thumbs.append(thumb)
    per_frame = np.abs(thumbs[0].astype(np.int16) - thumbs[1]).mean((1, 2, 3))
    require(per_frame.max() < 4, "Editions diverged")
    evidence["max_thumbnail_mae_8bit"] = round(float(per_frame.max()), 3)
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=HERE, help="Folder containing the five outputs"
    )
    parser.add_argument(
        "--write", action="store_true", help="Create checks.json in a rebuild folder"
    )
    args = parser.parse_args()
    directory = args.out.resolve()
    result = review(directory)
    report = directory / "checks.json"
    if args.write:
        with report.open("x", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    else:
        baseline = json.loads(report.read_text())
        for key in ("sources", "files", "timeline"):
            require(baseline[key] == result[key], f"Manifest differs for {key}")
    print(json.dumps(result["movies"], ensure_ascii=False))
