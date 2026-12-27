# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "scipy>=1.10"]
# ///
"""Light Ring v0.6.6, assembled vent model. PCB front = +Z, USB-C = -Y.

    python fields.py --bake /path/to/fields.npz     # C11, FFmpeg, NumPy, SciPy
    f = Fields(cache="/path/to/fields.npz")        # runtime: NumPy only
    linear_rgb = f.linear("compass", 1.0, gain=1.)   # shape (320,320,3), float32
    tilt_y, yaw_z, magnetic_north = f.pose("compass", 1.0)

Texture pixel (row, col) is centred on x=(col+.5)/4-40, y=40-(row+.5)/4 mm.
Place on the light-facing surface at nominal Z=7.34, r<=40. Flip rows if
texture memory starts at the bottom. Geometry must clip holes and edges.
The optical map is the projected exitance within 30 degrees of the normal,
not a light field measured for every viewing angle. One exposure (235) for
all modes. No display transform, gamma, current boost or per-frame gain.
To match the optics report on axis, apply max(0,1-exp(-linear_rgb)-.002)
then sRGB at display time. The baked data contains no audio samples.

Dynamic promo shots use battery power, 25 °C and the medium brightness setting:
    00-06 rainbow     28-32 ambient (pre-shaken warm breathing)
    32-40 music       40-44 level     44-48 flick     48-52 compass
    52-80 voice       first 0.50 s idle, then 2.60 s recording, 0.90 s waiting
                      + 3 independent demonstrations of 1.80 s recording,
                      0.50 s waiting and 5.70 s simulated playback.
A synthetic calibrated field keeps north at world +Y. The voice fixture enables
the optional speaker and voice flags; it does not imply that stock images do so.
Music uses the existing mixed soundtrack as an ideal microphone input. No
speaker, microphone, wireless or acoustic performance is inferred.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "enclosure/product/v0.6.6/optics/data"
CORE = ROOT / "firmware/components/core"
SOURCE = HERE / "soundtrack.m4a"
SCENE_SHA = "52adcb11c37c3ad043cc148e206de341195b5ce807c821e2037b4034c915bd4b"
FPS = 50
EXPOSURE = 235.0
# Same order as stimulus.c. Time is local to each shot, not to the full film.
_DYNAMIC = {
    "rainbow": 12,
    "spin": 4,
    "level_outer": 4,
    "level_middle": 4,
    "level_inner": 4,
    "ambient": 4,
    "music": 8,
    "level": 4,
    "flick": 4,
    "compass": 4,
    "voice": 28,
}
DURATIONS = _DYNAMIC | {"off": 1, "white_outer": 4, "middle": 1, "spot": 1, "bands": 1}
_RECORD = np.dtype([("rgb", "u1", (76, 3)), ("pose", "<f4", (3,))])


def _sha(path):
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audio_cut(start):
    """Preserve the old movie's AAC preroll for these four cuts.

    FFmpeg sought to the preceding video keyframe. Starting the decoder at
    the corresponding first 48 kHz audio PTS preserves the overlap state,
    including before the short edition's fade. Trim before resampling.
    """
    pts = {6: 284672, 22: 1052672, 25: 1158144, 32: 1531904}[start]
    skip = round(start * 48000) - pts
    return ["-ss", f"{pts / 48000:.6f}", "-i", SOURCE], f"atrim=start_sample={skip},asetpts=PTS-STARTPTS"


def audio_pcm(start, duration, rate=32000, fmt="s32le"):
    source, trim = audio_cut(start)
    return subprocess.check_output(
        [
            "ffmpeg", "-nostdin", "-xerror", "-v", "error", *source,
            "-map", "0:a:0", "-af", trim, "-t", str(duration),
            "-ar", str(rate), "-ac", "1", "-f", fmt, "pipe:1",
        ]
    )


def _sequence():
    """Decode the existing eight-second mix strictly as the mic stimulus."""
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work) / "stimulus"
        subprocess.run(
            [
                os.getenv("CC", "cc"),
                "-std=c11",
                "-O2",
                "-I",
                CORE / "include",
                HERE / "stimulus.c",
                *sorted((CORE / "src").glob("*.c")),
                "-lm",
                "-o",
                binary,
            ],
            check=True,
        )
        audio = audio_pcm(32, 8)
        if len(audio) != 8 * 32000 * 4:
            raise ValueError("Expected 8 s of 32 kHz mono PCM from the local soundtrack")
        raw = subprocess.check_output([binary], input=audio)
    seq = np.frombuffer(raw, dtype=_RECORD)
    if len(seq) != FPS * sum(_DYNAMIC.values()):
        raise ValueError("Unexpected stimulus length")
    result = {}
    at = 0
    for mode, duration in _DYNAMIC.items():
        end = at + FPS * duration
        result[mode] = seq[at:end]
        at = end
    return result


def _inputs():
    """Check the flat-film scene, then use only the current per-LED kernels."""
    from scipy.ndimage import gaussian_filter

    manifest = json.loads((DATA / "new.json").read_text())
    geo = manifest["geometry"]
    if (
        manifest["scene"] != SCENE_SHA
        or geo["mechanical_version"] != "0.6.6"
        or geo["pcb_version"] != "0.6.2"
        or geo["variant"] != "vent"
        or geo["lock"]["film_face_z_mm"] != -12
        or geo["front_h"] != 7.34
    ):
        raise ValueError("Expected the final v0.6.6 flat-film vent assembly")
    for name in ("new.npz", "new.csv", "frames.csv"):
        if _sha(DATA / name) != manifest["results"][name]:
            raise ValueError(f"Optical data digest mismatch: {name}")
    with np.load(DATA / "new.npz", allow_pickle=False) as z:
        xy, n, counts = z["xy_mm"], z["emitted"], z["cone"]
    with (DATA / "new.csv").open() as fp:
        rays = [row for row in csv.DictReader(fp) if row["case"] == "main"]
    if (
        len(rays) != 76
        or counts.shape != (76, 320, 320)
        or n.sum() != 12528000
        or not np.array_equal(counts.sum((1, 2)), [int(x["cone"]) for x in rays])
        or not np.array_equal(n, [int(x["emitted"]) for x in rays])
        or [x["reference"] for x in rays] != [f"D{i}" for i in range(101, 177)]
        or not np.allclose(xy, [(float(x["x_mm"]), float(x["y_mm"])) for x in rays])
    ):
        raise ValueError("Inconsistent v0.6.6 per-LED counts")
    # Normalise independently, especially D127/D128 (2x) and D137 (10x).
    kernels = counts.astype(np.float32)
    kernels /= n[:, None, None]
    gaussian_filter(kernels, sigma=(0, 2.4, 2.4), output=kernels)
    seq = _sequence()
    with (DATA / "frames.csv").open() as fp:
        rows = list(csv.DictReader(fp))
    for mode in ("off", "white_outer", "middle", "spot", "bands", "rainbow"):
        single = np.zeros(1, dtype=_RECORD)
        single["pose"][0, 2] = 90
        if mode == "white_outer":
            single["rgb"][0, :36] = 29
        elif mode != "off":
            px = [r for r in rows if r["frame"] == mode]
            if [r["reference"] for r in px] != [f"D{i}" for i in range(101, 177)]:
                raise ValueError(f"Invalid frame order: {mode}")
            single["rgb"][0] = [[int(r[k]) for k in "rgb"] for r in px]
        if mode != "rainbow":
            seq[mode] = single
        elif not np.array_equal(single["rgb"][0], seq[mode]["rgb"][FPS - 1]):
            raise ValueError("Firmware rainbow no longer matches the v0.6.6 test at 1 s")
    return dict(kernels=kernels, xy_mm=xy, scene=np.array(SCENE_SHA), **seq)


class Fields:
    """The cache stores 76 linear transport maps and 50 Hz limited RGB codes.

    level tilts about local +Y and compass/flick/spin rotate about +Z.
    level_outer/middle/inner are fixed-strength optical reference sweeps,
    not camera poses. Voice simulates alternate firmware build states only.
    """

    def __init__(self, cache=None):
        if cache is None:
            arrays = _inputs()
        else:
            with np.load(cache, allow_pickle=False) as z:
                arrays = {k: z[k] for k in z.files}
        if str(arrays.pop("scene")) != SCENE_SHA:
            raise ValueError("Obsolete optical cache")
        self.xy_mm = arrays.pop("xy_mm")
        kernels = arrays.pop("kernels")
        if kernels.shape != (76, 320, 320) or kernels.dtype != np.float32:
            raise ValueError("Invalid optical kernels")
        self.kernels = kernels
        self._matrix = kernels.reshape(76, -1)
        self._seq = arrays
        for name, duration in DURATIONS.items():
            rec = self._seq[name]
            n = duration * FPS if name in _DYNAMIC else 1
            if (
                rec.dtype != _RECORD
                or rec.shape != (n,)
                or np.max(rec["rgb"].sum((1, 2))) * 12 > 250 * 255
            ):
                raise ValueError(f"Invalid or over-budget stimulus: {name}")
            rec.setflags(write=False)

    def bake(self, path):
        """Save a local working cache. Regenerate after firmware or source audio changes."""
        with Path(path).open("wb") as f:
            np.savez(f, scene=SCENE_SHA, xy_mm=self.xy_mm, kernels=self.kernels, **self._seq)

    def _record(self, mode, seconds):
        seq = self._seq[mode]
        k = math.floor(float(seconds) * FPS + 1e-8)
        return seq[min(max(k, 0), len(seq) - 1)]

    def rgb(self, mode, seconds):
        """D101..D176 RGB bytes. t=0 is the first complete 20 ms sample, held to t=0.02."""
        return self._record(mode, seconds)["rgb"]

    def pose(self, mode, seconds):
        """(tilt about Y, yaw about Z, on-board magnetic north from +X), degrees."""
        return tuple(map(float, self._record(mode, seconds)["pose"]))

    def linear(self, mode, seconds, gain=1.0):
        """Return a row-major HWC RGB float32 texture with fixed linear exposure."""
        if not math.isfinite(gain) or gain < 0:
            raise ValueError("Use finite non-negative exposure gain")
        return self.project(self.rgb(mode, seconds), gain)

    def project(self, rgb, gain=1.0):
        """Apply exactly the same optical transport to a 76-by-3 cue frame."""
        if rgb.shape != (76, 3) or rgb.dtype != np.uint8:
            raise ValueError("Expected uint8 RGB triplets in PCB order")
        enabled = np.flatnonzero(rgb.any(axis=1))
        if not len(enabled) or gain == 0:
            return np.zeros((320, 320, 3), dtype=np.float32)
        weights = rgb.T.astype(np.float32)
        if len(enabled) <= 8:
            light = np.dot(weights[:, enabled], self._matrix[enabled])
        else:
            light = np.dot(weights, self._matrix)
        light *= np.float32(gain * EXPOSURE)
        return np.ascontiguousarray(light.T.reshape(320, 320, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bake", type=Path, help="Output NPZ for a NumPy-only renderer")
    args = parser.parse_args()
    fields = Fields()
    if args.bake:
        fields.bake(args.bake)
    for key, duration in DURATIONS.items():
        codes = fields._seq[key]["rgb"]
        ma = codes.sum((1, 2)) * 12 / 255
        print(f"{key:13s} {duration:2d} s  RGB {ma.min():6.2f} .. {ma.max():6.2f} mA")
