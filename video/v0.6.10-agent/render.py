"""Animate the v0.6.10 assembly from a fictional, deterministic host trace."""

import argparse
import csv
import json
import math
import runpy
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent / "v0.6.10-voice" / "render"
EVENTS = json.loads((HERE / "events.json").read_text(encoding="utf-8"))
FPS = EVENTS["fps"]
DURATION = EVENTS["duration_s"]
COUNT = DURATION * FPS
SIZE = (1920, 1080)
OUT = (8 - np.arange(36)) % 36
MID = 36 + (6 - np.arange(24)) % 24
IN = 60 + (4 - np.arange(16)) % 16
RINGS = (OUT, MID, IN)
VOICE = ("speak", "confirm", "query")
QUOTA = EVENTS["session"]["sample_limits"]
PEAK = np.array(EVENTS["voice_envelope_u8"], dtype=np.float64) / 255.0


def ease(x, a=0.0, b=1.0):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def state(t):
    return next(s for s in EVENTS["scenes"] if s["at"] <= t < s["until"])


def progress(t):
    # The twelfth test is still in flight until the host reports a failure.
    return min(11, max(0, int((t - 6.5) * 12 / 4.5 + 1e-8)))


def remaining(j):
    return 100 - QUOTA[j]["usedPercent"]


def fill(j, elapsed):
    n = QUOTA[j]["leds"]
    return round(n * remaining(j) * ease(elapsed, 0.17 * j, 1.07 + 0.2 * j) / 100)


def stroke(t):
    return 0.35 * sum(
        ease(t, start - 0.06, start) * (1 - ease(t, end, end + 0.06))
        for start, end in EVENTS["raw_press_windows_s"]
    )


def comet(n, angle, tail=0.18):
    # Soft leading edge and a directional, exponentially fading tail.
    d = (angle - np.arange(n) / n + 0.25) % 1 - 0.25
    return np.where(d >= 0, np.exp(-d / tail), np.exp(-0.5 * (d / 0.025) ** 2))[:, None]


def cues(i):
    t = i / FPS
    scene = state(t)
    k = scene["id"]
    u = t - scene["at"]
    a = PEAK[i]
    rgb = np.zeros((76, 3))
    if k in ("sync", "end"):
        for j, ring in enumerate(RINGS):
            pulse = comet(len(ring), 0.32 * u + 0.28 * j + 0.09, 0.27)
            color = ([0, 37, 34], [3, 18, 46], [33, 5, 46])[j]
            rgb[ring] = (0.30 + 0.80 * pulse) * color
        if k == "end":
            rgb *= 1 - ease(u, 1.55, 2.0)
    elif k in VOICE:
        # Distinguish the gesture from the recording that follows the hold.
        if u < 1:
            rgb[IN] = np.array([2, 19, 22]) * (0.30 + 0.68 * stroke(t) / 0.35)
            rgb[MID] = np.array([1, 11, 17]) * (0.25 + 0.75 * ease(u, 0.44, 1))
        else:
            n = min(8, 2 + round(6 * a))
            for mirror in (IN[:n], IN[::-1][:n]):
                rgb[mirror] = np.linspace([1, 19, 17], [1, 25, 26], n)
            rgb[IN[n : 16 - n]] = [0, 3, 3]
    elif k == "run":
        done = 3 * progress(t)
        rgb[OUT[:done]] = [1, 16, 34]
        rgb[OUT[done : done + 3]] = [3, 35, 45]
        rgb[MID] = (0.1 + comet(24, u * 0.64, 0.20)) * [3, 21, 49]
        rgb[IN] = (0.13 + comet(16, u * 0.64 - 0.08, 0.15)) * [1, 35, 42]
    elif k == "ask":
        # Keep the two symmetrical amber arcs stationary while awaiting consent.
        beat = 0.5 + 0.5 * math.cos(2 * math.pi * u / 1.63)
        rgb[OUT[np.r_[5:13, 23:31]]] = np.array([51, 19, 1]) * (0.49 + 0.51 * beat)
        rgb[MID[np.r_[4:9, 16:21]]] = np.array([41, 11, 0]) * (0.34 + 0.66 * beat)
        rgb[IN] = np.array([20, 7, 0]) * (0.35 + 0.65 * a)
    elif k == "retry":
        rgb[OUT[:33]] = [1, 16, 34]
        rgb[OUT[33:]] = np.array([4, 28, 48]) * (
            0.56 + 0.44 * math.cos(6 * math.pi * u)
        )
        for ring in (MID, IN):
            rgb[ring] = (0.09 + comet(len(ring), 0.77 * u, 0.22)) * [3, 29, 48]
    elif k == "done":
        for j, ring in enumerate(RINGS[::-1]):
            pulse = math.exp(-(((u - 0.18 * j - 0.12) / 0.23) ** 2))
            rgb[ring] = np.array([2, 40, 15]) * (0.52 + 0.76 * pulse + 0.22 * a)
    elif k == "fetch":
        for j in range(3):
            rgb[IN] += comet(16, j / 3 + u * 0.36, 0.073) * [28, 7, 53]
            rgb[MID] += comet(24, j / 3 + u * 0.36, 0.073) * [13, 10, 48]
    elif k == "limits":
        rgb[OUT[: fill(0, u)]] = [0, 37, 30]
        rgb[MID[: fill(1, u)]] = [32, 7, 46]
    else:
        raise ValueError(k)
    led = np.rint(rgb).astype(np.uint8)
    # A conservative illustrative dynamic RGB budget. Supply and idle excluded.
    cap = 30 if (k in VOICE and u >= 1) or k == "fetch" else 250
    if 12 * int(led.sum()) > cap * 255:
        led = np.floor(led * (cap * 255 / (12 * int(led.sum())))).astype(np.uint8)
    return led


def camera(c, t, top):
    from direction import light, smoother, sweep

    push = smoother(t, 0, 4)
    read = smoother(t, 24.5, 31.7)
    close = smoother(t, 37.55, 39.8)
    arc = smoother(t, 1.8, 23.6)
    az = -111 + 27 * arc + 5 * push - 11 * read - 13 * close
    el = 33 + 14 * push + 8 * arc + 22 * read - 43 * close
    span = 193 - 15 * push - 4 * arc + 19 * read - 4 * smoother(t, 31, 38) - 5 * close
    sweep(
        c,
        az,
        el,
        span,
        (0.704, 0.423 + 0.021 * push + 0.017 * read - 0.028 * close),
        aim=(0, 0, top),
        roll=-2 + 3 * arc - read,
        d=267 + 24 * read,
    )
    c.studio = 0.089
    light(c, "0088C8", "6A62F8", (0.055, 0.059), 1, 0.23)


def shoot(work, stills, samples):
    # Import only here so a reviewer can verify the cues without Metal.
    sys.path.insert(0, str(LEGACY))
    base = runpy.run_path(str(LEGACY / "render.py"))
    product = base["Product"](work, *SIZE)
    for ring in RINGS:
        xy = product.field.xy_mm[ring]
        theta = np.unwrap(np.arctan2(xy[:, 0], xy[:, 1]))
        expected = np.arange(len(ring)) * (360 / len(ring))
        if len(ring) == 36:
            # The released outer row is deliberately irregular near USB.
            expected += 5
            expected[17:19] = [176.628, 183.372]
        assert np.allclose(np.degrees(theta), expected, atol=0.002)
    started = time.monotonic()
    path = work / "still"
    if stills:
        path.mkdir(exist_ok=True)
    trace = work / ("stills.csv" if stills else "track.csv")
    with trace.open("w" if stills else "x", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["frame", "cue", "key_mm", "key_x", "key_y", "rgb_mA"])
        movie = None if stills else base["encode"](work / "clean.mp4", *SIZE)
        try:
            for i in stills or range(COUNT):
                t = i / FPS
                led = cues(i)
                product.compose(t, DURATION, led, stroke(t), samples)
                camera(product.camera, t, product.top)
                x, y = product.project("button", (0, 0, product.top))
                writer.writerow(
                    [
                        i,
                        state(t)["id"],
                        round(stroke(t), 6),
                        round(x, 3),
                        round(y, 3),
                        round(int(led.sum()) * 12 / 255, 4),
                    ]
                )
                frame = product.frame()
                if movie:
                    movie.stdin.write(frame.tobytes())
                else:
                    frame.save(path / f"{i:04}.png")
                if stills or (i + 1) % 100 == 0:
                    print(i, f"{time.monotonic() - started:.1f} s", flush=True)
        finally:
            if movie:
                movie.stdin.close()
                if movie.wait():
                    raise RuntimeError("Plate encoder failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--samples", default=7, type=int)
    parser.add_argument("--stills", type=int, nargs="+")
    args = parser.parse_args()
    shoot(args.work.resolve(), args.stills, args.samples)
