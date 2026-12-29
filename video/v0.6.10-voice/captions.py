"""Preserve original caption timings on both sides of the inserted conversation."""

from pathlib import Path
import argparse
import re

HERE = Path(__file__).resolve().parent
BASE = "Light-Ring-v0.6.10"
INTRO = "Light Ring\nThree rings. Five ways to play."
LEVEL = "Spirit level\nThe dot moves downhill. Green means level."
SPIN = "Who goes first?\nGive it a spin. Follow the light."
NORTH = "Compass · For fun only\nHold it still after calibration.\nRed points to magnetic north."
END = "Light Ring · Pick it up and play.\nv0.6.10 · Simulated lighting and 3D render"
EN = [
    "[Electronic music fades in. The camera pulls back.]",
    INTRO,
    "USB-C and the center button\nTap to change modes. Double-tap for brightness.",
    "Inside v0.6.10\n84 mm wide, 20.84 mm tall with feet and button.",
    "Snap-on lid, two light baffles and a four-layer PCB\n603450 reference cell, closed base and low feet.",
    "76 RGB LEDs\n36 outside, 24 in the middle, 16 inside.",
    "Four insulated thermal links connect\nthe board to the sidewall.",
    "Four low feet lift the closed base\n0.5 mm off the desk.",
    "Ambient light\nShake to switch from rainbow to warm white.",
    "Music mode\nThe microphone picks up the sound around you.",
    "[Beat builds. The rings light up from the inside out.]\nLouder sounds light up more rings.",
    LEVEL,
    SPIN,
    NORTH,
    END,
]
SHORT = [
    INTRO,
    "Inside the closed base\nLid, baffles, board, reference cell, base and feet.",
    "Four layers, 76 RGB LEDs\nFour insulated thermal links at the edge.",
    "Ambient light\nShake to change the effect.",
    "Music mode\nLouder sounds light up more rings.",
    LEVEL,
    SPIN,
    NORTH,
    END,
]
DIALOGUE = [
    (40, 1210, "[选配演示] 轻点后按住", "[Demo] Tap, then hold."),
    (
        1210,
        3760,
        "[青色录音] 彩虹会是一个完整的圆吗？",
        "[Cyan · Recording]\nCan a rainbow be a full circle?",
    ),
    (3800, 5170, "[松开发送，等待已压缩]", "[Amber · Waiting, sped up]"),
    (
        5180,
        8670,
        "[蓝色播放] 会！有时你能看到一整圈彩虹。",
        "[Blue · Playback] Yes!\nYou can sometimes see the whole ring.",
    ),
    (8690, 9960, "[合成语音，需另配外设和网关]", "[Simulated voice demo]"),
]


def stamp(ms):
    return f"00:00:{ms // 1000:02d},{ms % 1000:03d}"


def generate(tall, english):
    stem = BASE + ("-short" if tall else "")
    intro = 25400 if tall else 44000
    src = HERE.parent / "v0.6.10" / (stem + ".zh-CN.srt")
    parts = src.read_text().strip().split("\n\n")
    texts = SHORT if tall else EN
    output = []
    for i, (block, en) in enumerate(zip(parts, texts, strict=True)):
        _, tm, zh = block.split("\n", 2)
        a, b = [1000 * int(s) + int(ms) for s, ms in re.findall(r"00:00:(\d\d),(\d{3})", tm)]
        if i == len(texts) - 1:
            assert a >= intro
            output.extend((intro + x, intro + y, t if english else z) for x, y, z, t in DIALOGUE)
            a, b = a + 10000, b + 10000
        output.append((a, b, en if english else zh))
    assert all(a < b <= c for (a, b, _), (c, _, _) in zip(output, output[1:]))
    return "\n\n".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{t}" for i, (a, b, t) in enumerate(output, 1)) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write to a new folder. Omit to verify.")
    target = parser.parse_args().out
    if target:
        target.mkdir(exist_ok=False)
    for tail in ("", "-short"):
        for lang in ("zh-CN", "en"):
            name = f"{BASE}-voice{tail}.{lang}.srt"
            body = generate(bool(tail), lang == "en")
            if target:
                (target / name).write_text(body)
            else:
                assert body == (HERE / name).read_text(), name
    print("4 subtitle tracks OK")
