"""Check every frame of a silent 10 s plate against the core and the CAD camera."""

import argparse
import csv
import json
import subprocess
from pathlib import Path

import numpy as np

from render import FPS, STATES, cap, cues
from stage import SCENE, compose_camera, fields
from studio import Camera, read_stl


def verify(folder, frames, current, times):
    path = folder / "clean.mp4"
    stream, = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", path,
    ]))["streams"]
    size = (stream["width"], stream["height"])
    assert stream["codec_type"] == "video" and stream["codec_name"] == "h264"
    assert size == ((1080, 1920) if folder.name == "portrait" else (1920, 1080))
    assert stream["avg_frame_rate"] == "50/1" and int(stream["nb_frames"]) == len(frames)
    assert float(stream["duration"]) == len(frames) / FPS
    assert all(stream[k] == "bt709" for k in ("color_space", "color_transfer", "color_primaries"))
    assert stream["color_range"] == "tv"
    pts = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "packet=pts_time", "-of", "csv=p=0", path,
    ])
    assert sorted(float(t) for t in pts.splitlines()) == [i / FPS for i in range(len(frames))]

    with (folder / "track.csv").open(newline="") as fp:
        trace = list(csv.DictReader(fp))
    assert len(trace) == len(frames)
    with np.load(fields.DATA / "nominal.npz", allow_pickle=False) as data:
        xy = data["xy_mm"]
    top = float(read_stl(SCENE / "button.stl")[:, :, 2].max())
    w, h = (dimension // 6 for dimension in size)
    decoder = [
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path, "-an", "-vf",
        f"scale={w}:{h}:in_color_matrix=bt709:flags=area,format=rgb24",
        "-f", "rawvideo", "pipe:1",
    ]
    with subprocess.Popen(decoder, stdout=subprocess.PIPE) as video:
        for i, (row, cue) in enumerate(zip(trace, frames, strict=True)):
            state = STATES[cue["state"]]
            assert (int(row["frame"]), float(row["seconds"]), row["state"]) == (i, i / FPS, state)
            assert int(row["switch_raw"]) == cue["raw"] and int(row["debounced"]) == cue["down"]
            assert abs(float(row["led_dynamic_mA"]) - current[i]) < 1e-5
            depth = cap(i * 20, times)
            assert abs(float(row["travel_mm"]) - depth) < 1e-6
            c = Camera(*size, 1, i / FPS)
            compose_camera(c, i / FPS, len(trace) / FPS, top)
            measured = np.array([float(row["button_x_px"]), float(row["button_y_px"])])
            assert np.max(np.abs(measured - c.project((0, 0, top - depth)))) < 0.001

            image = np.frombuffer(video.stdout.read(w * h * 3), np.uint8).reshape(h, w, 3)

            def sample(index):
                x, y = (c.project((*xy[index], 7.34)) / 6).astype(int)
                assert 0 < x < w - 1 and 0 < y < h - 1
                return image[y - 1:y + 2, x - 1:x + 2].mean(axis=(0, 1))

            # The outer ring must go dark during voice, then resume ambient.
            edge = max(sample(index).max() for index in (2, 12, 22, 32))
            assert (edge > 155) if state == "ambient" else (edge < 130), (i, edge)
            if state == "ambient":
                continue
            # Project the brightest firmware-driven LED onto the diffuser.
            r, g, b = sample(int(cue["rgb"].sum(1).argmax()))
            if state == "record":
                assert min(g, b) - r > 70 and abs(g - b) < 35, (i, r, g, b)
            elif state == "wait":
                assert r - g > 24 and g - b > 38, (i, r, g, b)
            else:
                assert b - g > 24 and g - r > 25, (i, r, g, b)
        assert not video.stdout.read(1) and video.wait() == 0
    print(f"{folder.name} passed: {len(trace)} frames, no audio, verified timestamps, key, current and colors")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--batch", default="demo")
    p.add_argument("--view", choices=("portrait", "landscape", "both"), default="both")
    p.add_argument("--milliseconds", nargs=5, type=int, default=[1000, 3800, 5000, 9400, 10000])
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("Run with Python checks enabled")
    data, ma = cues(args.work, args.milliseconds)
    for view in (("landscape", "portrait") if args.view == "both" else (args.view,)):
        verify(args.work / args.batch / view, data, ma, args.milliseconds)
