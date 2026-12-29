"""Build real control-loop replays with deterministic, offline device inputs."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from probes import CORE, FW, HERE, CATEGORIES, copy_core

MAIN = FW / "main"
FIELDS = ("ms", "state", "adc", "cal", "cc", "settle", "led", "imu", "trigger",
          "mag", "rx", "tx", "rms", "action", "recorded", "checksum")
MODES = ("ambient", "sound", "level", "spin", "compass", "record", "wait", "play")
START_MS = (1010, 1010, 1010, 1010, 1010, 1210, 4510, 7510)


def src(name):
    return (MAIN / name).read_text("utf-8")


def number(text, key):
    return int(re.search(r"(?m)^#define\s+" + key + r"\s+(\d+)", text)[1])


def fragment(text, first, stop=None):
    text = text[text.index(first):]
    return text if not stop else text[:text.index(stop)]


def harness():
    speaker = src("speaker.c")
    template = (HERE / "replay.c.in").read_text("utf-8")
    blocks = {
        "SAMPLES": number(src("adc.c"), "SAMPLES"),
        "POWER_MS": number(src("leds.c"), "POWER_ON_MS"),
        "WARMUP": number(src("mic.c"), "WARMUP_BLOCKS"),
        "CATEGORIES": len(CATEGORIES),
        "ADC": fragment(src("adc.c"), "int adc_read_mv("),
        "LEDS": fragment(src("leds.c"), "void leds_cut("),
        "CAPTURE": fragment(speaker, "lr_audio_state speaker_state(", "static bool write_frames("),
        "SPEAKER": fragment(speaker, "bool speaker_stream(", "static void task("),
        "COMMAND": fragment(speaker, "void speaker_command(", "void speaker_sleep("),
        "MAIN": re.sub(r"(?m)^#include .*$", "", src("main.c")),
    }
    for key, value in blocks.items():
        if template.count("@" + key + "@") != 1:
            raise ValueError(key)
        template = template.replace("@" + key + "@", str(value))
    return template


def parse(line):
    tokens = line.split()
    plain = dict(zip(FIELDS, map(int, tokens[:len(FIELDS)]), strict=True))
    plain["pixels"] = tokens[len(FIELDS)]
    if len(plain["pixels"]) != 456:
        raise ValueError("RGB frame is not 76 pixels")
    values = list(map(int, tokens[len(FIELDS)+1:]))
    n = len(CATEGORIES)
    if len(values) != 2*n:
        raise ValueError("Bad replay counters")
    return plain, values[:n], values[n:]


def run_compiler(tmp, instrumented, voice):
    root = tmp / "counted" if instrumented else CORE
    binary = tmp / ("probe" if instrumented else "clean")
    args = [os.environ.get("CC", "cc"), "-std=c11", "-O1", "-ffp-contract=off",
            "-fno-fast-math", "-I", str(root / "include"), "-Wall", "-Wno-unused-variable"]
    if voice:
        args += ["-DCONFIG_LR_VOICE=1", "-DCONFIG_LR_SPEAKER=1"]
    args += [str(tmp / "harness.c"), *map(str, sorted((root / "src").glob("*.c"))),
             "-lm", "-o", str(binary)]
    subprocess.run(args, check=True, cwd=tmp, env=dict(os.environ, TMPDIR=str(tmp)))
    for i in ([5] if voice else range(5)):
        log = subprocess.check_output([str(binary), str(i)], cwd=tmp, text=True, timeout=20)
        yield i, [parse(line) for line in log.splitlines()]


def replay():
    result = {}
    with tempfile.TemporaryDirectory(prefix="lr-model-") as tmp:
        tmp = Path(tmp)
        copy_core(tmp / "counted")
        (tmp / "harness.c").write_text(harness(), "utf-8")
        for voice in (False, True):
            clean = dict(run_compiler(tmp, False, voice))
            for i, trace in run_compiler(tmp, True, voice):
                if len(trace) != (1000 if voice else 320):
                    raise ValueError("Unexpected frame count")
                for unmodified, measured in zip(clean[i], trace, strict=True):
                    if unmodified[0] != measured[0]:
                        raise ValueError(f"C instrumentation changed output at {i}/{measured[0]['ms']}")
                result[i] = [dict(plain, main=m, worker=w) for plain, m, w in trace]
    return result


def windows(log):
    for idx, (mode, start) in enumerate(zip(MODES, START_MS, strict=True)):
        items = log[min(idx, 5)]
        rows = [r for r in items if start <= r["ms"] < start + 2000]
        if len(rows) != 200 or any(r["state"] != (0 if idx < 5 else idx - 3) for r in rows):
            raise ValueError(f"Unexpected state in {mode}")
        yield mode, rows, items
