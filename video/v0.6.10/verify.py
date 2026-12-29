# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "Pillow>=10", "scipy>=1.16", "shapely==2.2.0"]
# ///
"""Check the final media, including decoded light hues through the entire delivery chain."""

from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import tempfile

import numpy as np
from PIL import Image

from fields import FPS, Fields, SOURCE, SCENE_SHA, audio_pcm, _inputs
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


def release_inputs(work, scene):
    """Rebuild the actual board textures and 50 Hz lamp cues independently."""
    from board_maps import bake

    root = SOURCE.parents[2]
    version = SOURCE.parent.name
    assert FINAL == "Light-Ring-" + version
    firmware = (root / "firmware/CMakeLists.txt").read_text().splitlines()
    assert f'set(PROJECT_VER "{version}")' in firmware
    assert digest(scene / "scene.json") == SCENE_SHA
    gerber = root / "hardware/lceda/release" / f"LightRing-{version}-Gerber.zip"
    textures = {}
    with tempfile.TemporaryDirectory() as tmp:
        # Reparse the released copper, legends, mask, drills and placements. Do
        # not trust temporary textures left over from a previous rendering.
        bake(Path(tmp), scene / "scene.json")
        for side in ("top", "bottom"):
            name = f"board_{side}.png"
            original = work / "maps" / name
            with Image.open(Path(tmp) / name) as a, Image.open(original) as b:
                assert a.mode == b.mode == "RGBA" and np.array_equal(a, b), name
            textures[name] = digest(original)

    frames = 0
    with np.load(work / "fields/fields.npz", allow_pickle=False) as cache:
        expected = _inputs()
        assert set(expected) == set(cache)
        for key, values in expected.items():
            assert np.array_equal(values, cache[key]), key
            if values.dtype.names and "rgb" in values.dtype.names:
                frames += len(values)
    assert frames == 1800
    return dict(gerber_sha256=digest(gerber), board_texture_sha256=textures,
                stimulus_frames=frames, rgb_values=frames * 76 * 3)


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


def analyze(file, width, height, short=False, fps=FPS):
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
    title = meta["format"]["tags"]["title"]
    assert title.startswith("Light Ring " + SOURCE.parent.name + " · "), title
    movie = file.read_bytes()
    assert 0 < movie.index(b"moov") < movie.index(b"mdat"), "faststart required"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "2",
                    "-i", file, "-map", "0:a:0", "-f", "null", "-"], check=True)
    v, a = meta["streams"][:2]
    length = 28 if short else 48
    marks = SHORT if short else MASTER
    assert (v["width"], v["height"]) == (width, height)
    assert v["r_frame_rate"] == v["avg_frame_rate"] == f"{fps}/1" and v["pix_fmt"] == "yuv420p"
    assert int(v["nb_frames"]) == length * fps and v["codec_name"] == "h264"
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
    assert len(pts) == length * fps
    times = sorted(float(p["pts_time"]) for p in pts)
    assert np.max(np.abs(np.array(times) - np.arange(length * fps) / fps)) < 0.00002
    assert all(abs(float(p["duration_time"]) - 1 / fps) < 0.00002 for p in pts)
    keyframes = {round(float(p["pts_time"]) * fps) for p in pts if "K" in p["flags"]}
    assert all(round(t * fps) in keyframes for t, _ in marks)
    if not short and fps == FPS:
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
                str(length),
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        if short:
            src = audio_pcm(14, 28, 12000, "f32le")
        else:
            assert file.stat().st_size < 9_500_000
            src = subprocess.check_output([
                "ffmpeg", "-nostdin", "-xerror", "-v", "error", "-i", SOURCE,
                "-ar", "12000", "-ac", "1", "-t", str(length), "-f", "f32le", "pipe:1",
            ])
        start = 12000 * 2
        corr = np.corrcoef(
            np.frombuffer(pcm, "<f4")[start:-start], np.frombuffer(src, "<f4")[start:-start]
        )[0, 1]
        assert corr > 0.985, corr
    return {
        "title": title,
        "size": [width, height],
        "frames": len(times),
        "fps": fps,
        "video_bps": int(v["bit_rate"]),
        "audio_bps": int(a["bit_rate"]),
        "duration": length,
        "chapters": len(marks),
        "faststart": True,
        **({"aac_packet_digest": audio_hash(file)} if not short and fps == FPS
           else {"aac_middle_correlation": round(float(corr), 5)}),
        "sha256": digest(file),
        "bytes": file.stat().st_size,
    }


def decode(path, short=False, fps=FPS):
    # Decode every frame, checking the decoder return value as well as pictures.
    w, h = (216, 384) if short else (384, 216)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-filter_threads",
        "2",
        "-threads",
        "3",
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
    n = (28 if short else 48) * fps
    changes = []
    collected = {}
    last = None
    lo = []
    wanted = tests_for(short, fps)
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


def tests_for(short, fps=FPS):
    if short:
        st = [1.35, 1.9, 2.14, 8.24, 8.94, 9.54, 10.5, 11.2, 11.86, 12.42,
              13.6, 14.61, 15.18, 15.84, 16.8, 17.86, 18.56, 19.36, 20.52,
              21.64, 22.0, 22.82, 23.44, 24.1, 25.14, 26.0, 26.68, 27.25]
    else:
        st = [2.16, 2.54, 3.32, 4.14, 4.92, 5.82, 20.14, 20.48, 21.32, 22.15,
              22.46, 23.74, 24.36, 24.75, 25.2, 25.58, 26.36, 26.87, 27.44,
              29.71, 30.32, 30.61, 31.13, 31.52, 32.25, 32.68, 33.54, 34.62,
              35.44, 36.12, 36.86, 37.64, 38.56, 39.74, 40.26, 41.04, 41.56,
              42.40, 43.3, 43.86, 44.2, 44.88, 45.22, 46.3, 47.42]
    return {round(x * fps) for x in st}


class Probe:
    """Replay the camera/part transforms on CPU. No framebuffer or GPU readback."""

    def __init__(self, raw, work):
        self.data = check(raw)
        self.field = Fields(work / "fields/fields.npz")
        assert np.allclose(self.field.xy_mm, self.data["leds"], atol=0.0001)
        pts = np.concatenate(
            [
                read_stl(raw / (name + ".stl")).reshape(-1, 3)[:, [0, 2]]
                for name in ("rear", "foot_1", "foot_2", "foot_3", "foot_4")
            ]
        )
        self.contact_profile = np.unique(pts, axis=0)
        self.amplitude = np.zeros(2400)

    def reset(self, t):
        self.camera = Camera(self.w, self.h, 1, t)
        self.board = None
        self.mode = "off"
        return self.camera

    def light(self, mode, t):
        self.mode = mode
        self.rgb = self.field.rgb(mode, t)
        return self.field.pose(mode, t)

    def set(self, parts, m=np.eye(4), nocast=False):
        pass

    def place(self, root=np.eye(4), button=0.0):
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
            u, v = int(168 + x * 4), int(168 - y * 4)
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
    fps = 25 if width == 1280 else FPS
    brief = analyze(video, width, height, short, fps)
    samples, timing = decode(video, short, fps)
    rows = [probe.compare(frame, f / fps, short) for f, frame in samples.items()]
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
    p.add_argument("--check", action="store_true", help="Compare the archived release.json without overwriting it")
    p.add_argument("--version", choices=("main", "short", "inline", "all"), default="all")
    a = p.parse_args()
    if not __debug__:
        p.error("Run without -O to keep the release checks enabled")
    if a.check and a.version != "all":
        p.error("--check requires all three versions")
    folder = a.output or (a.work / "out")
    inputs = release_inputs(a.work, a.raw)
    probe = Probe(a.raw, a.work)
    files = {}
    for kind, suffix, w, h in [
        ("short", "-short", 1080, 1920),
        ("main", "", 1920, 1080),
        ("inline", "-inline", 1280, 720),
    ]:
        if a.version in ("all", kind):
            video = folder / f"{FINAL}{suffix}.mp4"
            files[video.name] = media_check(video, probe, kind == "short", w, h, a.work)
    for key in ("cover", "exploded"):
        with Image.open(folder / f"{FINAL}-{key}-4K.png") as im:
            assert im.size == (3840, 2160)
            im.verify()
        poster = folder / f"{FINAL}-{key}-4K.png"
        files[poster.name] = dict(size=[3840, 2160], sha256=digest(poster), bytes=poster.stat().st_size)
    if a.version == "all":
        import re
        for suffix, duration in [("", 48), ("-short", 28)]:
            subtitle = SOURCE.parent / f"{FINAL}{suffix}.zh-CN.srt"
            lines = subtitle.read_text().strip().split("\n\n")
            assert re.findall(r"v[0-9]+\.[0-9]+\.[0-9]+", subtitle.read_text()) == [SOURCE.parent.name] * 2
            end = 0
            for i, block in enumerate(lines, 1):
                num, stamp, text = block.split("\n", 2)
                assert int(num) == i and text and "：" not in text and "；" not in text
                match = re.fullmatch(r"00:00:(\d{2}),(\d{3}) --> 00:00:(\d{2}),(\d{3})", stamp)
                start, ms, stop, tail = map(int, match.groups())
                assert end <= start * 1000 + ms < stop * 1000 + tail <= duration * 1000
                end = stop * 1000 + tail
            files[subtitle.name] = dict(cues=len(lines), sha256=digest(subtitle), bytes=subtitle.stat().st_size)
        release = dict(mechanical="0.6.10", firmware="0.6.10", board="0.6.10",
                       variant="closed", assembly_groups=47, scene_sha256=digest(a.raw / "scene.json"),
                       scope="Simulated relative light field with an assumed scattering model, no measured resin constants. Image checks only.",
                       optics_sha256=digest(SOURCE.parents[2] / "enclosure/product/v0.6.10/optics/data/nominal.npz"),
                       aac_source_sha256=digest(SOURCE), inputs=inputs, media=files)
        result = folder / "release.json"
        if a.check:
            assert json.loads(result.read_bytes()) == release, "Archive mismatch"
            print("Verified the archived release manifest")
        else:
            result.write_text(json.dumps(release, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
