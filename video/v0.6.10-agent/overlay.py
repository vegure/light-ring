"""Titles, button tracking, test progress and captions for the concept reel."""

import math
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from render import (
    EVENTS,
    FPS,
    HERE,
    PEAK,
    VOICE,
    camera,
    ease,
    progress,
    remaining,
    state,
    stroke,
)

sys.path.append(str(HERE.parent / "v0.6.10"))
from typography import font  # noqa: E402

WHITE = "#F3FAFF"
SOFT = "#BCD0DF"
GRAY = "#99B2C5"
MINT = "#60F0D6"
BLUE = "#72C9FF"
GOLD = "#FFC26C"
VIOLET = "#E5A6FF"
GREEN = "#63E9A2"
DIM = "#274151"
X = 112

# State words are legible without audio and without distinguishing hues.
TITLES = {
    "sync": (MINT, "AGENT SYNC", "Agent 状态同步", "把电脑上的任务进度同步到灯环"),
    "speak": (MINT, "VOICE INPUT", "语音输入", "轻点一次，再按住中心键"),
    "run": (BLUE, "RUNNING", "Agent 执行中", "蓝光旋转，外圈显示进度"),
    "ask": (GOLD, "YOUR TURN", "等待你回复", "琥珀色脉冲，等你确认重试"),
    "confirm": (MINT, "VOICE REPLY", "语音确认", "轻点一次，再按住中心键"),
    "retry": (BLUE, "RETRYING", "重新执行", "只重试失败的第 12 项"),
    "done": (GREEN, "PASSED", "任务完成", "三圈亮绿灯，可以继续工作"),
    "query": (MINT, "VOICE INPUT", "语音查额度", "轻点一次，再按住中心键"),
    "fetch": (VIOLET, "AWAITING DATA", "等待响应", "紫光旋转，正在查询会员额度"),
    "limits": (MINT, "PLAN USAGE", "会员剩余额度", "示例数据"),
    "end": (MINT, "AGENT SYNC", "Light Ring", "让灯光跟上你的工作节奏"),
}


def spoken():
    for n, turn in enumerate(EVENTS["turns"]):
        start, end, who, en, zh = (turn[k] for k in ("at", "until", "role", "en", "zh"))
        if n == 1:
            yield start, 13.34, who, en.split(". ")[0] + ".", zh.split("。")[0] + "。"
            yield 13.34, end, who, en.split(". ")[1], zh.split("。")[1]
        elif n == 5:
            yield start, 34.34, who, en.split(", ")[0] + ",", zh.split("，")[0] + "，"
            yield 34.34, end, who, en.split(", ")[1], zh.split("，")[1]
        else:
            yield start, end, who, en, zh


SPEECH = list(spoken())


@lru_cache(maxsize=350)
def lettering(value, face, px, color):
    f = font(face, px)
    left, top, right, bottom = f.getbbox(value, anchor="ls")
    text = Image.new("RGBA", (right - left + 4, bottom - top + 4), (0, 0, 0, 0))
    ImageDraw.Draw(text).text((2 - left, 2 - top), value, color, font=f, anchor="ls")
    return text, left - 2, top - 2, right


def label(layer, xy, value, face, size, color=WHITE, width=736):
    glyph, left, top, right = lettering(value, face, size, color)
    while right > width and size > 20:
        size -= 1
        glyph, left, top, right = lettering(value, face, size, color)
    x, y = xy
    if x + right > layer.width:
        raise ValueError(f"Title outside canvas {value}")
    layer.alpha_composite(glyph, (round(x + left), round(y + top)))
    return right


def ring(d, x, y, r, color, width=4, start=0, end=360):
    d.arc((x - r, y - r, x + r, y + r), start, end, fill=color, width=width)


def dot(d, x, y, r, color):
    d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def tint(layer, f):
    if f < 1:
        layer.putalpha(layer.getchannel("A").point(lambda n: round(n * f)))


def brand(image):
    layer = Image.new("RGBA", (820, 100))
    d = ImageDraw.Draw(layer)
    for j, c in enumerate((MINT, BLUE, VIOLET)):
        ring(d, X + 29, 51, 29 - j * 9, c, 5, -90 + 53 * j, 206 + 53 * j)
    label(layer, (X + 81, 67), "Light Ring", "logo", 46)
    d.line((449, 34, 449, 67), fill="#6E8797", width=2)
    label(layer, (478, 63), "概念演示", "medium", 30, SOFT)
    image.alpha_composite(layer, (0, 63))


def link_diagram(layer, y, t, wait=False):
    # A workstation, a moving packet and a three-ring device.
    d = ImageDraw.Draw(layer)
    g = VIOLET if wait else MINT
    x = X + 7
    d.rounded_rectangle((x, y - 48, x + 137, y + 32), 12, outline=SOFT, width=4)
    d.line((x + 69, y + 32, x + 69, y + 50), SOFT, 4)
    d.line((x + 38, y + 51, x + 99, y + 51), SOFT, 4)
    d.line(
        (x + 40, y - 23, x + 56, y - 8, x + 40, y + 6), fill=g, width=5, joint="curve"
    )
    d.line((x + 67, y + 6, x + 94, y + 6), fill=g, width=5)
    x1, x2 = x + 199, x + 468
    d.line((x1, y, x2, y), fill=DIM, width=3)
    for k in range(3):
        f = (t * 0.84 + 0.3333 * k) % 1
        if wait:
            f = 1 - f
        dot(d, round(x1 + f * (x2 - x1)), y, round(3 + 5 * math.sin(math.pi * f)), g)
    for j, c in enumerate((g, BLUE, VIOLET)):
        ring(d, x + 591, y, 56 - 15 * j, c, 6)
    label(layer, (x + 17, y + 107), "Agent", "latin", 35)
    label(layer, (x + 503, y + 107), "Light Ring", "latin", 35)
    label(layer, (x + 259, y + 105), "查询中" if wait else "已同步", "medium", 32, g)


def test_monitor(layer, y, t, k, color):
    d = ImageDraw.Draw(layer)
    completed = progress(t) if k == "run" else (12 if k == "done" else 11)
    caption = {
        "run": "测试进度",
        "done": "测试结果",
        "ask": "第 12 项失败",
        "retry": "正在重试",
    }[k]
    label(layer, (X, y), caption, "medium", 39, SOFT)
    left = 531
    count = str(completed)
    label(
        layer, (left + (36 if completed < 10 else 0), y + 2), count, "number", 66, color
    )
    label(layer, (left + 90, y), " / 12", "small", 43, SOFT)
    label(layer, (left + 194, y - 1), "通过", "medium", 32, SOFT)
    for j in range(12):
        x = X + 56 * j
        active = j == completed
        fill = (
            color
            if active
            else (GREEN if k == "done" else (BLUE if j < completed else DIM))
        )
        if active and k in ("run", "retry"):
            d.rounded_rectangle((x, y + 39, x + 44, y + 63), 11, outline=WHITE, width=5)
            dot(d, x + 22, y + 88, round(7 + 2 * math.sin(t * 9)), WHITE)
        else:
            d.rounded_rectangle((x, y + 43, x + 44, y + 60), 8, fill=fill)
        if active and k == "ask":
            d.line((x + 13, y + 82, x + 31, y + 100), fill=GOLD, width=4)
            d.line((x + 13, y + 100, x + 31, y + 82), fill=GOLD, width=4)


def wave(layer, y, i, elapsed):
    d = ImageDraw.Draw(layer)
    # Sample a time window of the original dry speech. Do not meter music.
    live = elapsed >= 1
    label(
        layer, (X + 85, y + 14), "正在收音" if live else "按住说话", "medium", 36, MINT
    )
    d.rounded_rectangle((X + 17, y - 30, X + 36, y + 6), 10, outline=MINT, width=4)
    ring(d, X + 27, y - 3, 21, MINT, 4, 0, 180)
    d.line((X + 27, y + 18, X + 27, y + 26), fill=MINT, width=4)
    d.line((X + 15, y + 27, X + 39, y + 27), fill=MINT, width=4)
    for j in range(34):
        x = X + 278 + j * 12
        z = i - 33 + j
        f = math.sin(math.pi * j / 33) ** 0.72
        a = PEAK[z] if live and z >= i - round((elapsed - 1) * FPS) else 0
        r = round(4 + f * (4 + 47 * a) * (0.80 + 0.20 * math.sin(1.54 * j + i * 0.12)))
        d.rounded_rectangle(
            (x, y - r, x + 6, y + r), 3, fill=MINT if a > 0.04 else "#487A83"
        )


def quota(layer, y):
    d = ImageDraw.Draw(layer)
    for j, (color, desc) in enumerate(
        ((MINT, "本时段 · 外圈"), (VIOLET, "本周 · 中圈"))
    ):
        x = X + j * 362
        label(layer, (x, y), desc, "medium", 35, SOFT)
        value = remaining(j)
        w = label(layer, (x - 3, y + 119), str(value), "latin", 109, color)
        label(layer, (x + w + 6, y + 117), "%", "latin", 60, color)
    d.line((435, y - 29, 435, y + 118), fill=DIM, width=2)
    label(layer, (X, y + 199), "示例数据", "normal", 31, GRAY)


def motion(layer, scene, i):
    t = i / FPS
    k = scene["id"]
    elapsed = t - scene["at"]
    color, english, title, desc = TITLES[k]
    d = ImageDraw.Draw(layer)
    dot(d, X + 9, 57, 8, color)
    label(layer, (X + 37, 69), english, "latin", 34, color)
    label(
        layer,
        (X - 3, 189),
        title,
        "logo" if k == "end" else "bold",
        103 if k == "end" else 87,
    )
    if k == "limits":
        quota(layer, 287)
        return
    if k in VOICE and elapsed >= 1:
        desc = "松开中心键，发送给 Agent"
    label(layer, (X, 272), desc, "normal", 43, SOFT)
    if k in VOICE:
        wave(layer, 402, i, elapsed)
    elif k in ("sync", "end", "fetch"):
        link_diagram(layer, 414, t, wait=k == "fetch")
    elif k in ("run", "ask", "retry", "done"):
        test_monitor(layer, 393, t, k, color)


def gesture(image, xy, t, u):
    if u > 1.7:
        return
    # Project the cue onto the travelling cap. The camera aims at the
    # resting top, hence only relative height is needed.
    from studio import Camera

    view = Camera(1920, 1080, 1, t)
    camera(view, t, 0)
    center = view.project((0, 0, -stroke(t)))
    if np.linalg.norm(center - xy) > 0.01:
        raise ValueError("Switch motion and gesture plate disagree")
    scale = 3
    layer = Image.new("RGBA", (400 * scale, 400 * scale))
    d = ImageDraw.Draw(layer)
    r, up, eye = view.axes()

    def trace(radius, fraction, alpha):
        if fraction <= 0 or alpha <= 0:
            return
        angle = np.linspace(0, 2 * np.pi * fraction, 181)
        points = np.column_stack(
            (radius * np.sin(angle), radius * np.cos(angle), np.full(181, -stroke(t)))
        )
        factor = view.width / view.span / (1 - (points @ eye) / view.distance)
        projected = np.column_stack((points @ r, -(points @ up))) * factor[:, None]
        loc = (
            projected + np.multiply(view.center, (view.width, view.height)) - xy + 200
        ) * scale
        d.line(
            [tuple(p) for p in loc],
            fill=(136, 254, 239, alpha),
            width=4 * scale,
            joint="curve",
        )

    for start in (0.12, 0.49):
        phase = (u - start) / 0.65
        if 0 <= phase < 1:
            trace(9.04 + 7.0 * phase, 1, round(230 * (1 - phase) ** 1.7))
    trace(9.12, ease(u, 0.48, 1), round(228 * stroke(t) / 0.35))
    if 0.1 < u < 1.25:
        dot(
            d,
            200 * scale,
            200 * scale,
            10 * scale,
            (230, 255, 250, round(220 * stroke(t) / 0.35)),
        )
    layer = layer.resize((400, 400), Image.Resampling.LANCZOS)
    tint(layer, 1 - ease(u, 1.12, 1.67))
    image.alpha_composite(layer, (round(xy[0]) - 200, round(xy[1]) - 200))


def speech(image, t):
    for start, end, who, en, zh in SPEECH:
        if not start <= t < end:
            continue
        layer = Image.new("RGBA", (930, 213))
        color = MINT if who == "user" else BLUE
        label(layer, (X, 48), "YOU" if who == "user" else "AGENT", "latin", 29, color)
        label(layer, (X, 119), en, "latin", 47, WHITE, 795)
        label(layer, (X, 183), zh, "medium", 38, SOFT)
        tint(layer, ease(t, start, start + 0.07) * (1 - ease(t, end - 0.09, end)))
        image.alpha_composite(layer, (0, 754))
        break


def composite(image, i, xy):
    t = i / FPS
    scene = state(t)
    u = t - scene["at"]
    brand(image)
    layer = Image.new("RGBA", (890, 575))
    motion(layer, scene, i)
    f = 1 if t < 2.5 else 0.52 + 0.48 * ease(u, 0, 0.13)
    g = 1 - 0.63 * ease(t, scene["until"] - 0.10, scene["until"])
    tint(layer, f * g)
    image.alpha_composite(layer, (0, round(191 + 18 * (1 - f))))
    if scene["id"] in VOICE:
        gesture(image, xy, t, u)
    speech(image, t)
    if t >= 39.58:
        image.paste(
            (3, 8, 15, 255),
            (0, 0, *image.size),
            Image.new("L", image.size, round(255 * ease(t, 39.58, 39.98))),
        )
    return image


def poster(image):
    brand(image)
    layer = Image.new("RGBA", (900, 700))
    label(layer, (X, 70), "AGENT SYNC", "latin", 41, MINT)
    label(layer, (X - 3, 218), "Agent 状态同步", "bold", 88)
    label(layer, (X, 325), "语音发起测试，灯光提示进度", "medium", 44, WHITE)
    label(layer, (X, 397), "确认重试，再问问剩余额度", "normal", 42, SOFT)
    label(layer, (X, 549), "40 秒   /   英文对白 · 中英字幕", "medium", 33, GRAY)
    image.alpha_composite(layer, (0, 225))
    return image
