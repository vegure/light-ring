# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "Pillow>=10"]
# ///
"""Check the final media, including decoded light hues through the entire delivery chain."""

from pathlib import Path
import argparse
import hashlib
import json
import subprocess

import numpy as np
from PIL import Image

from fields import FPS, Fields, SOURCE, audio_pcm
from cues import Cues
from studio import Camera, check, read_stl
from direction import direct
from portrait import SHORT, portrait
from produce import MASTER, FINAL


def digest(file):
    with open(file, "rb") as f:
        h = hashlib.sha256()
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def audio_hash(file):
    return subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            file,
            "-map",
            "0:a:0",
            "-c:a",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "pipe:1",
        ],
        text=True,
    ).strip()


def analyze(file, width, height, short=False):
    meta = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-show_chapters",
                "-of",
                "json",
                file,
            ]
        )
    )
    v, a = meta["streams"][:2]
    length = 30 if short else 84
    marks = SHORT if short else MASTER
    assert (v["width"], v["height"]) == (width, height)
    assert v["r_frame_rate"] == v["avg_frame_rate"] == f"{FPS}/1" and v["pix_fmt"] == "yuv420p"
    assert int(v["nb_frames"]) == length * FPS and v["codec_name"] == "h264"
    assert all(v[k] == "bt709" for k in ("color_transfer", "color_space", "color_primaries"))
    assert (a["codec_name"], a["sample_rate"], a["channels"]) == ("aac", "48000", 2)
    for item in (v, a):
        assert abs(float(item["duration"]) - length) < 0.001
        assert abs(float(item["start_time"])) < 0.001
    assert len(meta["chapters"]) == len(marks)
    for i, (ch, (t, name)) in enumerate(zip(meta["chapters"], marks)):
        assert abs(float(ch["start_time"]) - t) < 0.001
        assert abs(float(ch["end_time"]) - (length if i == len(marks) - 1 else marks[i + 1][0])) < 0.001
        assert ch["tags"]["title"] == name
    pts = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_packets",
                "-show_entries",
                "packet=pts_time,duration_time,flags",
                "-of",
                "json",
                file,
            ]
        )
    )["packets"]
    assert len(pts) == length * FPS
    times = sorted(float(p["pts_time"]) for p in pts)
    assert np.max(np.abs(np.array(times) - np.arange(length * FPS) / FPS)) < 0.00002
    assert all(abs(float(p["duration_time"]) - 1 / FPS) < 0.00002 for p in pts)
    keyframes = {round(float(p["pts_time"]) * FPS) for p in pts if "K" in p["flags"]}
    assert all(round(t * FPS) in keyframes for t, _ in marks)
    if not short:
        assert audio_hash(file) == audio_hash(SOURCE), "The AAC packet payload changed"
    else:
        pcm = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-xerror",
                "-v",
                "error",
                "-i",
                file,
                "-map",
                "0:a:0",
                "-ar",
                "12000",
                "-ac",
                "1",
                "-t",
                "30",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        src = audio_pcm(22, 30, 12000, "f32le")
        start = 12000 * 2
        corr = np.corrcoef(
            np.frombuffer(pcm, "<f4")[start:-start], np.frombuffer(src, "<f4")[start:-start]
        )[0, 1]
        assert corr > 0.985, corr
    return {
        "size": [width, height],
        "frames": len(times),
        "fps": FPS,
        "duration": length,
        "chapters": len(marks),
        "aac": audio_hash(file) if not short else round(float(corr), 5),
        "sha256": digest(file),
        "bytes": file.stat().st_size,
    }


def decode(path, short=False):
    # Decode every frame, checking the decoder return value as well as pictures.
    w, h = (216, 384) if short else (384, 216)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "4",
        "-i",
        path,
        "-map",
        "0:v:0",
        "-vf",
        f"scale={w}:{h}:in_color_matrix=bt709:flags=area",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    n = (30 if short else 84) * FPS
    changes = []
    collected = {}
    last = None
    lo = []
    wanted = tests_for(short)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        for f in range(n):
            blob = p.stdout.read(w * h * 3)
            if len(blob) != w * h * 3:
                raise ValueError(f"bad decoded frame {f} in {path}")
            frame = np.frombuffer(blob, dtype=np.uint8).reshape((h, w, 3))
            if last is not None:
                changes.append(float(np.mean(np.abs(frame[::3, ::3].astype("i2") - last[::3, ::3]))))
            if f > 3 and f < n - 21 and frame.max() < 52:
                lo.append(f)
            last = frame
            if f in wanted:
                collected[f] = frame
        assert not p.stdout.read() and p.wait() == 0
    assert not lo, lo
    still = max_consecutive(np.array(changes) < 0.003)
    assert still < 16, still
    return collected, {
        "unintended_dark_frames": len(lo),
        "longest_static_run": still,
        "decoded_frames": n,
    }


def max_consecutive(seq):
    edges = np.flatnonzero(np.diff(np.r_[False, seq, False]))
    return int((edges[1::2] - edges[::2]).max(initial=0))


def tests_for(short):
    st = (
        [
            1.68,
            8.82,
            9.66,
            10.60,
            11.02,
            12.16,
            13.54,
            14.60,
            15.60,
            16.66,
            17.60,
            18.68,
            19.1,
            19.86,
            20.32,
            21.42,
            22.6,
            24.0,
            25.72,
            27.58,
            28.82,
        ]
        if short
        else [
            2.1,
            3.32,
            4.14,
            5.82,
            26.82,
            27.70,
            28.8,
            29.26,
            30.52,
            31.62,
            32.68,
            33.54,
            34.62,
            35.44,
            37.64,
            38.56,
            39.74,
            40.26,
            41.04,
            41.56,
            42.40,
            43.30,
            44.2,
            44.88,
            45.22,
            46.30,
            47.6,
            48.1,
            49.68,
            51.42,
            52.2,
            52.82,
            53.54,
            54.4,
            55.46,
            56.30,
            57.10,
            58.08,
            59.32,
            62.68,
            64.88,
            66.16,
            69.14,
            71.54,
            72.66,
            74.08,
            77.56,
            79.36,
            80.86,
            82.72,
        ]
    )
    return {round(x * FPS) for x in st}


class Probe:
    """Replay the camera/part transforms on CPU. No framebuffer or GPU readback."""

    def __init__(self, raw, work):
        self.data = check(raw, "vent")
        check(raw.with_name(raw.name + "-speaker"), "speaker")
        self.field = Fields(work / "fields/fields.npz")
        self.cues = Cues(work / "fields/cues.npz")
        assert np.allclose(self.field.xy_mm, self.data["leds"], atol=0.0001)
        pts = np.concatenate(
            [
                read_stl(raw / (name + ".stl")).reshape(-1, 3)[:, [0, 2]]
                for name in ("rear", "foot_1", "foot_2", "foot_3", "foot_4")
            ]
        )
        self.contact_profile = np.unique(pts, axis=0)
        self.amplitude = np.zeros(4200)

    def reset(self, t):
        self.camera = Camera(self.w, self.h, 1, t)
        self.board = None
        self.mode = "off"
        return self.camera

    def light(self, mode, t):
        self.mode = mode
        self.rgb = self.field.rgb(mode, t)
        return self.field.pose(mode, t)

    def cue(self, t):
        self.rgb, key, self.mode = self.cues.sample(t)
        return 0.14 * float(key)

    def set(self, parts, m, nocast=False):
        pass

    def place(self, root=np.eye(4), speaker=False, button=0.0):
        self.board = root

    def compare(self, frame, t, short):
        self.h, self.w, _ = frame.shape
        if short:
            portrait(self, t)
        else:
            direct(self, t)
        if self.mode == "off" or self.board is None:
            raise ValueError(t)
        # Project all 76 lens centres onto the physical diffuser. Use the
        # firmware RGB, not the rendered image, to predict each colour.
        xy = self.field.xy_mm
        pts = np.column_stack((xy, np.full(len(xy), 7.34), np.ones(len(xy))))
        world = (self.board @ pts.T).T
        centers = np.array([self.camera.project(p[:3]) for p in world])
        patches = []
        for x, y in centers.astype(int):
            assert 1 <= x < self.w - 1 and 1 <= y < self.h - 1, (x, y, t)
            patches.append(frame[y - 1 : y + 2, x - 1 : x + 2].mean((0, 1)))
        patches = np.array(patches)
        # A spot from one diode is visible beyond its package. Test against the
        # diffuser, not a zero-width delta at the source. Convolve at the
        # corresponding 76 physical positions, independent of the GPU pipeline.
        lit = self.field.project(self.rgb)
        measured = []
        for x, y in xy:
            u, v = int(160 + x * 4), int(160 - y * 4)
            measured.append(lit[v - 3 : v + 4, u - 3 : u + 4].mean((0, 1)))
        response = np.array(measured)
        # Approximate sRGB transfer. Compare chromatic and spatial pattern,
        # not photometric output. Subtract the neutral pedestal only for unlit
        # regions; when >half the diodes are off, measure it from this frame.
        sparse = np.sum(self.rgb.max(axis=1) > 0) < 38
        pedestal = np.median(patches, axis=0) if sparse else np.array([44, 50, 58])
        actual = np.maximum(patches - pedestal, 0.0)
        expected = (1.0 - np.exp(-response)) ** 0.5
        m = np.linalg.norm(actual) * np.linalg.norm(expected)
        sim = float(np.sum(expected * actual) / m) if m else 0.0
        angular = None
        if self.mode == "compass":
            weights = np.maximum(actual[:36, 0] - actual[:36, 2], 0.0) ** 2
            north = weights @ world[:36, :2]
            angular = round(float(np.degrees(np.arctan2(north[0], north[1]))), 3)
        return {
            "seconds": t,
            "mode": self.mode,
            "rgb_cosine": round(sim, 5),
            "inner_green_mean": round(float(patches[60:, 1].mean()), 2),
            "red_bearing_error_deg": angular,
        }


def media_check(video, probe, short, width, height, folder):
    brief = analyze(video, width, height, short)
    samples, timing = decode(video, short)
    rows = [probe.compare(frame, f / FPS, short) for f, frame in samples.items()]
    scores = np.array([r["rgb_cosine"] for r in rows])
    bearing = max(abs(r["red_bearing_error_deg"]) for r in rows if r["red_bearing_error_deg"] is not None)
    summary = (
        brief
        | timing
        | {
            "sampled_frames": len(rows),
            "sampled_positions": 76 * len(rows),
            "min_cosine": round(float(scores.min()), 5),
            "median_cosine": round(float(np.median(scores)), 5),
            "compass_error_deg_max": bearing,
        }
    )
    if not short:
        bytime = {r["seconds"]: r for r in rows}
        low, medium = [bytime[t]["inner_green_mean"] for t in (26.82, 27.70)]
        summary["response_green_8bit"] = [low, medium]
        assert medium > low + 15.0
    print(video.name, summary, flush=True)
    (folder / (video.stem + "-review.json")).write_text(
        json.dumps({"summary": summary, "measurements": rows}, indent=2) + "\n"
    )
    assert scores.min() > 0.80 and np.median(scores) > 0.915, sorted(rows, key=lambda x: x["rgb_cosine"])[
        :4
    ]
    assert bearing < 7.0, bearing
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--version", choices=("main", "short", "4K", "all"), default="all")
    a = p.parse_args()
    folder = a.output or (a.work / "out")
    probe = Probe(a.raw, a.work)
    for kind, suffix, w, h in [
        ("short", "-short", 1080, 1920),
        ("4K", "-4K", 3840, 2160),
        ("main", "", 1920, 1080),
    ]:
        if a.version in ("all", kind):
            media_check(folder / f"{FINAL}{suffix}.mp4", probe, kind == "short", w, h, a.work)
    for key in ("cover", "exploded"):
        with Image.open(folder / f"{FINAL}-{key}-4K.png") as im:
            assert im.size == (3840, 2160)
            im.verify()


if __name__ == "__main__":
    main()
