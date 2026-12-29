"""Rebuild silent 50 fps voice-interaction plates from the released assembly."""

import argparse
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

from stage import ORIGINAL, ROOT, SCENE, Product, ease, fields, np

HERE = Path(__file__).resolve().parent
FPS = fields.FPS
STATES = ("ambient", "record", "wait", "play")
SAMPLES = (0, 35, 66, 122, 211, 265, 363, 490)
RGB = np.dtype([("state", "u1"), ("raw", "u1"), ("down", "u1"), ("rgb", "u1", (76, 3))])


def prepare(work):
    """Compile the unmodified host core, build Metal and rasterize the PCB."""
    obj = work / "obj"
    obj.mkdir(parents=True, exist_ok=True)
    (work / "maps").mkdir(exist_ok=True)
    core = fields.CORE
    subprocess.run(["cc", "-std=c11", "-O2", "-I", core / "include", HERE / "voice.c",
                    *sorted((core / "src").glob("*.c")), "-lm", "-o", obj / "voice"], check=True)
    subprocess.run(["/usr/bin/clang++", "-std=c++17", "-O3", "-fobjc-arc", "-dynamiclib",
                    "-framework", "Foundation", "-framework", "Metal", ORIGINAL / "stage.mm",
                    "-o", obj / "stage.dylib"], check=True)
    subprocess.run([sys.executable, "-B", ORIGINAL / "board_maps.py", "--scene",
                    SCENE / "scene.json", "--out", work / "maps"], check=True)


def cues(work, times):
    data = subprocess.check_output([work / "obj/voice", *map(str, times)])
    frames = np.frombuffer(data, RGB)
    assert len(frames) == times[-1] // 20
    assert not frames["rgb"][frames["state"] > 0, :60].any()
    current = frames["rgb"].sum((1, 2)) * 12.0 / 255.0
    for state, name in enumerate(STATES):
        batch = current[frames["state"] == state]
        assert 0 < batch.min() <= batch.max() <= (30 if state else 250)
        print(f"{name}: {len(batch)} frames, {batch.min():.3f}..{batch.max():.3f} mA", flush=True)
    print(f"Fixture SHA-256 {hashlib.sha256(data).hexdigest()}", flush=True)
    return frames, current


def cap(t, times):
    # mechanical.md: 0.10 mm free travel, then 0.25 mm on the switch plunger.
    hold = times[0] - 510
    tap = hold - 370
    release = times[1] - 30

    def press(start, finish):
        return ease(t, start - 60, start) * (1 - ease(t, finish, finish + 60))

    return 0.35 * (press(tap, hold - 230) + press(hold, release))


def encode(path, width, height):
    return subprocess.Popen([
        "ffmpeg", "-v", "error", "-nostdin", "-n", "-filter_threads", "2",
        "-f", "rawvideo", "-s", f"{width}x{height}", "-pix_fmt", "rgba",
        "-r", str(FPS), "-i", "pipe:0", "-an",
        "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,"
               "format=yuv444p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
        "-c:v", "libx264", "-crf", "10", "-threads", "3", "-preset", "fast",
        "-g", "50", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-colorspace", "bt709", "-color_range", "tv", "-video_track_timescale", "90000",
        "-movflags", "+faststart", path,
    ], stdin=subprocess.PIPE)


def shoot(args):
    times = args.milliseconds
    frames, current = cues(args.work, times)
    width, height = ((1280, 720) if args.action == "stills" else (1920, 1080))
    if args.vertical:
        width, height = height, width
    view = "portrait" if args.vertical else "landscape"
    prod = Product(args.work, width, height)
    out = args.work / args.batch / view
    out.mkdir(parents=True, exist_ok=False)
    mov = None
    start = time.monotonic()
    with (out / "track.csv").open("x", newline="") as fp:
        trace = csv.writer(fp)
        trace.writerow(["frame", "seconds", "state", "switch_raw", "debounced", "travel_mm",
                        "button_x_px", "button_y_px", "led_dynamic_mA"])
        if args.action == "movie":
            mov = encode(out / "clean.mp4", width, height)
        try:
            for i, row in enumerate(frames):
                travel = cap(i * 20, times)
                x, y = prod.compose(i / FPS, len(frames) / FPS, row["rgb"], travel, args.samples)
                trace.writerow([i, f"{i / FPS:.2f}", STATES[row["state"]], row["raw"], row["down"],
                                f"{travel:.6f}", f"{x:.3f}", f"{y:.3f}", f"{current[i]:.5f}"])
                if not mov and i not in args.frames:
                    continue
                image = prod.frame()
                if mov:
                    mov.stdin.write(image.tobytes())
                else:
                    image.save(out / f"frame-{i:03d}.png")
                if not mov or (i + 1) % 50 == 0:
                    print(f"{view} {i:03d} at {time.monotonic()-start:.2f} s", flush=True)
        finally:
            if mov:
                mov.stdin.close()
                if mov.wait():
                    raise RuntimeError("Video encode failed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "stills", "movie"))
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--batch", default="demo")
    p.add_argument("--vertical", action="store_true")
    p.add_argument("--samples", type=int, default=7, choices=range(1, 25))
    p.add_argument("--frames", nargs="+", type=int, default=SAMPLES)
    p.add_argument("--milliseconds", nargs=5, type=int, default=[1000, 3800, 5000, 9400, 10000],
                   metavar=("RECORD", "WAIT", "PLAY", "RETURN", "END"))
    args = p.parse_args()
    if not __debug__ or FPS != 50:
        raise RuntimeError("Use 50 fps and enable Python checks")
    if args.batch in ("", ".", "..") or args.batch != Path(args.batch).name:
        p.error("batch must be a new name directly within work")
    if any(t % 20 for t in args.milliseconds):
        p.error("timings must fall on 50 fps frame boundaries")
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(args.work)
    os.environ["CLANG_MODULE_CACHE_PATH"] = str(args.work / "clangcache")
    if args.action == "prepare":
        prepare(args.work)
    else:
        shoot(args)


if __name__ == "__main__":
    main()
