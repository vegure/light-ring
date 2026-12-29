# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "scipy>=1.10"]
# ///
"""Nominal 0.6.10 light transport at 0.25 mm/px. PCB front = +Z, USB-C = -Y.

Each row starts at x = -42 mm, the upper edge is y = +42 mm. Combine the
76 independent cone maps with current-limited LED codes at a fixed exposure.
The 24–32 s passage of the project's local instrumental mix is treated as
ideal microphone input. Compass uses a stationary calibrated test field.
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
DATA = ROOT / "enclosure/product/v0.6.10/optics/data"
CORE = ROOT / "firmware/components/core"
SOURCE = HERE / "soundtrack.m4a"
SCENE_SHA = "4463c32f5e426d57a792063035cf3c446a57da9fb6109347e9d9f8eba1cc39e3"
FPS = 50
EXPOSURE = 235.0
# Same order as stimulus.c. Time is local to each shot, not to the full film.
_DYNAMIC = {"rainbow": 12, "ambient": 4, "music": 8, "level": 4, "flick": 4, "compass": 4}
DURATIONS = _DYNAMIC
_RECORD = np.dtype([("rgb", "u1", (76, 3)), ("pose", "<f4", (3,))])


def _sha(path):
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audio_cut(start):
    return ["-i", SOURCE], f"atrim=start_sample={round(start * 48000)},asetpts=PTS-STARTPTS"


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
        audio = audio_pcm(24, 8)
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
    from scipy.ndimage import gaussian_filter

    scene = json.loads((DATA.parents[1] / "output/checks.json").read_text())["scene_sha256"]
    if scene["scene.json"] != SCENE_SHA:
        raise ValueError("Scene changed, regenerate all fields")
    if _sha(DATA / "nominal.npz") != "d98df9646de01cd4e766554fbabf1397c2f85d02458a63ef5fb840006d7c3eef":
        raise ValueError("Review the per-LED optics before baking")
    with np.load(DATA / "nominal.npz", allow_pickle=False) as z:
        xy, n, counts = z["xy_mm"], z["emitted"], z["cone"]
        assert counts.shape == (76, 336, 336) and np.all(n == 192000)
        assert np.all(counts <= z["face"]) and np.all(counts.sum((1, 2)) > 0)
    kernels = counts.astype(np.float32)
    kernels /= n[:, None, None]
    gaussian_filter(kernels, sigma=(0, 2.4, 2.4), output=kernels)
    seq = _sequence()
    with (DATA / "frames.csv").open() as fp:
        px = [r for r in csv.DictReader(fp) if r["frame"] == "rainbow"]
    assert [r["reference"] for r in px] == [f"D{i}" for i in range(101, 177)]
    assert np.array_equal([[int(r[k]) for k in "rgb"] for r in px], seq["rainbow"]["rgb"][FPS - 1])
    return dict(kernels=kernels, xy_mm=xy, scene=np.array(SCENE_SHA), **seq)


class Fields:
    """76 linear transport maps and 50 Hz limited RGB codes."""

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
        if kernels.shape != (76, 336, 336) or kernels.dtype != np.float32:
            raise ValueError("Invalid optical kernels")
        self.kernels = kernels
        self._matrix = kernels.reshape(76, -1)
        self._seq = arrays
        for name, duration in DURATIONS.items():
            rec = self._seq[name]
            n = duration * FPS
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
            return np.zeros((336, 336, 3), dtype=np.float32)
        weights = rgb.T.astype(np.float32)
        if len(enabled) <= 8:
            light = np.dot(weights[:, enabled], self._matrix[enabled])
        else:
            light = np.dot(weights, self._matrix)
        light *= np.float32(gain * EXPOSURE)
        return np.ascontiguousarray(light.T.reshape(336, 336, 3))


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
