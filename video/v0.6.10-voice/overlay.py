"""Motion graphics for the optional voice scene. Every coordinate is in output pixels."""

from functools import lru_cache
from math import exp, pi, sin
import sys
from pathlib import Path
import wave

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v0.6.10"))
from typography import font  # noqa: E402

WHITE = (247, 251, 255)
MIST = (207, 222, 235)
MINT = (110, 245, 222)
GOLD = (255, 201, 125)
ICE = (127, 202, 255)
FPS = 50


def ramp(v):
    u = min(1, max(0, v))
    return u * u * (3 - 2 * u)


def show(t, start, end, fade=0.18):
    return min(ramp((t - start) / fade), ramp((end - t) / fade))


def col(rgb, opacity):
    return (*rgb, round(255 * min(1, max(opacity, 0))))


@lru_cache(maxsize=128)
def glyphs(text, face, px):
    f = font(face, px)
    x, y, r, b = f.getbbox(text, anchor="ls")
    z = Image.new("L", (r - x + 8, b - y + 8))
    ImageDraw.Draw(z).text((4 - x, 4 - y), text, font=f, anchor="ls", fill=255)
    return z, y - 4


def levels(wav):
    with wave.open(str(wav), "rb") as handle:
        assert handle.getnchannels() == 1 and handle.getframerate() == 48000
        pcm = np.frombuffer(handle.readframes(480000), dtype="<i2").astype(float) / 32768
    return np.mean(pcm.reshape(500, -1) ** 2, axis=1) ** 0.5


class Titles:
    def __init__(self, tall=False):
        self.v = tall
        self.w, self.h = (1080, 1920) if tall else (1920, 1080)
        self.x = 540 if tall else 135
        self.pcm = levels(HERE / "dialogue.wav")

    def word(self, text, y, px, face="normal", ink=WHITE, a=1, x=None, center=None):
        if a <= 0:
            return
        x = self.x if x is None else x
        mask, y0 = glyphs(text, face, px)
        if self.v if center is None else center:
            x -= mask.width / 2
        assert x >= 0 and x + mask.width < self.w and 0 <= y + y0 < self.h - mask.height, text
        self.dr.bitmap((round(x), round(y + y0)), mask, fill=col(ink, a))

    def gesture(self, t, row):
        x, y = (float(row[k]) for k in ("button_x_px", "button_y_px"))
        # Two expanding ellipses track the actual button on the model.
        for start, end, ink in ((0.08, 0.52, WHITE), (0.43, 1.15, MINT), (3.72, 4.18, GOLD)):
            p = (t - start) / (end - start)
            if not 0 < p < 1:
                continue
            r = (55 + 78 * (1 - (1 - p) ** 2)) * (0.91 if self.v else 1)
            self.dr.ellipse(
                (x - r, y - 0.735 * r, x + r, y + 0.735 * r),
                outline=col(ink, 0.96 * sin(pi * p) ** 0.8),
                width=4,
            )
        if int(row["switch_raw"]):
            p = ramp((t - 0.08) / 0.05)
            self.dr.ellipse((x - 12, y - 10, x + 12, y + 10), fill=col(WHITE, 0.85 * p))
            if t >= 0.49:
                r = 72 if self.v else 80
                self.dr.arc(
                    (x - r, y - 0.74 * r, x + r, y + 0.74 * r),
                    -90,
                    -90 + 360 * min(1, (t - 0.49) / 3.28),
                    fill=col(MINT, 0.95),
                    width=5,
                )

    def signal(self, t, i, state, tint, a):
        # Short trailing RMS history of the final spoken track. Idle dots show only status.
        x0, y = (184, 1362) if self.v else (136, 460)
        n, step = (60, 12) if self.v else (54, 11)
        current = i
        for j in range(n):
            k = current - (n - 1 - j)
            height = 0
            if state in ("record", "play") and k >= 0:
                height = min(1.0, 3.18 * self.pcm[k]) ** 0.7
            dot = 0.65
            if state == "wait":
                z = (j / n - (t - 3.8) / 1.2 * 1.35 + 0.15) / 0.055
                dot = 0.27 + 0.73 * exp(-z * z)
            x = x0 + j * step
            h = 3 + height * (35 if self.v else 44)
            self.dr.rounded_rectangle(
                (x - 3, y - h, x + 3, y + h), radius=3, fill=col(tint, min(1, dot + height) * a)
            )

    def frame(self, row):
        i = int(row["frame"])
        t, state, v = i / FPS, row["state"], self.v
        tint = {"wait": GOLD, "record": MINT, "play": ICE}.get(state, WHITE)
        self.layer = Image.new("RGBA", (self.w, self.h))
        self.dr = ImageDraw.Draw(self.layer)
        a = show(t, -0.02, 9.74, 0.28)
        yy = 18 * (1 - ramp(t / 0.25))
        if not v:
            self.dr.line((136, 173 + yy, 181, 173 + yy), fill=col(MINT, a), width=3)
        self.word(
            "VOICE    /    可选扩展",
            (184 if v else 184) + yy,
            35 if v else 30,
            "medium",
            MINT,
            a,
            None if v else 198,
        )
        self.word("语音问答", (312 if v else 305) + yy, 98 if v else 86, "bold", WHITE, a)
        self.gesture(t, row)

        def next_line(msg, start, end, ink):
            alpha = show(t, start, end, 0.12)
            self.word(msg, (412 if v else 380) + 10 * (1 - alpha), 42 if v else 37, "medium", ink, alpha)

        next_line("轻点一下，再按住说话", -0.05, 1.78, MINT)
        next_line("正在录音，松开发送", 1.78, 3.8, MINT)
        next_line("已发送，等待回复", 3.8, 5.0, GOLD)
        next_line("播放回答", 5.0, 9.4, ICE)
        self.signal(t, i, state, tint, show(t, 0.06, 9.4))
        for start, end, who, en1, en2, zh, color in (
            (1.07, 3.80, "YOU", "Can a rainbow", "be a full circle?", "彩虹会是一个完整的圆吗？", MINT),
            (
                5.10,
                9.40,
                "LIGHT RING",
                "Yes! You can sometimes",
                "see the whole ring.",
                "会！有时你能看到一整圈彩虹。",
                ICE,
            ),
        ):
            alpha = show(t, start, end, 0.17)
            if alpha <= 0:
                continue
            y = (1433 if v else 556) + 18 * (1 - alpha)
            self.word(who, y, 28 if v else 25, "latin", color, alpha)
            self.word(en1, y + 84, 66 if v else 55, "latin", WHITE, alpha)
            self.word(en2, y + (158 if v else 150), 66 if v else 55, "latin", WHITE, alpha)
            self.word(zh, y + (234 if v else 218), 42 if v else 35, "medium", MIST, alpha)
        wait = show(t, 3.8, 5, 0.16)
        if wait:
            for k in range(3):
                x, y = (488 + k * 52, 1530) if v else (157 + k * 45, 622)
                p = 0.5 + 0.5 * sin(2 * pi * ((t - 3.8) * 1.45 - 0.21 * k))
                self.dr.ellipse(
                    (x - 11, y - 11 - 12 * p, x + 11, y + 11 - 12 * p), fill=col(GOLD, (0.3 + 0.7 * p) * wait)
                )
        foot = show(t, 0.1, 9.79, 0.32)
        self.word("需另配天线、扬声器和语音网关", 1767 if v else 916, 32 if v else 29, "medium", MIST, foot)
        self.word(
            "合成语音演示  ·  等待时间已压缩",
            1818 if v else 964,
            30 if v else 27,
            "normal",
            (164, 189, 209),
            foot,
        )
        return self.layer
