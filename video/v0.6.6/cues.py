# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25"]
# ///
"""Replay three independent interaction cuts against the current firmware.

python cues.py --bake /path/to/cues.npz
rgb, key_down, play = Cues(cache="/path/to/cues.npz").sample(8.5)

All times are global seconds. Commands are resolved on 10 ms firmware ticks.
The existing film already contains the audio. This fixture uses it as the
microphone input only. Sound mode uses a 1 s pre-roll for the 26 s cut.
Speaker DMA latency and drainage are idealised.
"""

import argparse
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from fields import CORE, HERE, audio_pcm

WINDOWS = ((6.0, 9.60), (26.0, 28.0), (51.60, 56.0))
PRESSES = ((8.45, 8.54), (26.00, 26.08), (27.02, 27.10), (27.23, 27.31), (51.80, 51.90), (51.99, 55.07))
_PLAYS = ("ambient", "sound", "level", "spin", "compass")
_ACTIONS = ("none", "mode", "level", "record", "send", "cancel")
_RECORD = np.dtype(
    [
        ("rgb", "u1", (76, 3)),
        ("key", "u1"),
        ("play", "u1"),
        ("level", "u1"),
        ("action", "u1"),
        ("audio", "u1"),
        ("mic", "u1"),
    ]
)


def _render():
    durations = []
    for name in ("mode", "level"):
        size = (CORE.parents[1] / "main/sounds" / (name + ".pcm")).stat().st_size
        durations.append(str(size // 48))  # mono, 24 kHz, signed 16 bit
    audio = b"".join(
        audio_pcm(begin, end - begin)
        for begin, end in (WINDOWS[0], (25.0, 28.0))
    )
    if len(audio) != 6600 * 32 * 4:
        raise ValueError("Incomplete microphone stimulus")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder) / "cues"
        subprocess.run(
            [
                os.getenv("CC", "cc"),
                "-std=c11",
                "-O2",
                "-I",
                CORE / "include",
                HERE / "cues.c",
                *sorted((CORE / "src").glob("*.c")),
                "-lm",
                "-o",
                exe,
            ],
            check=True,
        )
        raw = subprocess.check_output([exe, *durations], input=audio)
    return np.frombuffer(raw, dtype=_RECORD)


class Cues:
    """10 ms samples, held between ticks. Each range is [begin, end)."""

    def __init__(self, cache=None):
        if cache is None:
            rows = _render()
        else:
            with np.load(cache, allow_pickle=False) as src:
                rows = src["samples"]
        self.ticks = np.concatenate([np.arange(round(a * 100), round(b * 100)) for a, b in WINDOWS])
        if rows.shape != self.ticks.shape or rows.dtype != _RECORD:
            raise ValueError("Invalid cue cache")
        self.rows = rows
        self.rows.setflags(write=False)
        key = np.zeros(len(rows), dtype=bool)
        for a, b in PRESSES:
            key |= (self.ticks >= round(100 * a)) & (self.ticks < round(100 * b))
        if not np.array_equal(key, rows["key"]):
            raise ValueError("Button timing mismatch")
        if self.events() != [
            (8.86, "mode"),
            (26.40, "mode"),
            (27.33, "level"),
            (52.50, "record"),
            (55.09, "send"),
        ]:
            raise ValueError("Unexpected firmware actions")
        if rows["level"].max() > 1 or np.max(rows["rgb"].sum((1, 2))) * 12 > 250 * 255:
            raise ValueError("Over-budget frame in gesture sequence")

    def sample(self, t):
        """Return 76 RGB triplets in PCB order, physical down flag, firmware play name."""
        tick = math.floor(t * 100 + 1e-8)
        pos = np.searchsorted(self.ticks, tick)
        if pos == len(self.rows) or self.ticks[pos] != tick:
            raise ValueError(f"Time {t!r} outside the three cue windows {WINDOWS}")
        r = self.rows[pos]
        return r["rgb"], bool(r["key"]), _PLAYS[r["play"]]

    def events(self):
        return [(int(t) / 100, _ACTIONS[a]) for t, a in zip(self.ticks, self.rows["action"]) if a]

    def bake(self, path):
        with Path(path).open("wb") as f:
            np.savez(f, samples=self.rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bake", type=Path)
    args = parser.parse_args()
    cues = Cues()
    if args.bake:
        cues.bake(args.bake)
    print("Mechanical key intervals", PRESSES)
    for t, action in cues.events():
        audio = f", estimated PCM {t + 0.040:.3f} s" if action in ("mode", "level") else ""
        print(f"{t:.2f} s {action}{audio}")
