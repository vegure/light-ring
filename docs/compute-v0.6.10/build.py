"""Compile a standalone, offline compute lab, and a static overview for the repository."""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path
from math import isclose

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / "tools/repro/compute/results"
LOADS = ("gentle", "loaded", "stress")
IDS = ("ambient", "sound", "level", "spin", "compass", "record", "wait", "play")
LABELS = ("氛围灯", "音乐律动", "水平仪", "转盘", "指南针", "语音录音", "等待回复", "语音播放")
FIELDS = ("adc", "led", "mag", "rx", "tx", "rms")


def read(stem):
    return json.loads((RAW / stem).read_text())


def test(series, state):
    def close(a, b):
        return isclose(a, b, abs_tol=0.0001)

    assert len(series) == state["ticks"] == 200
    assert close(sum(series) / len(series), state["mean_us"])
    assert close(max(series), state["peak_us"])
    assert close(state["slack_us"], 10000 - max(series))
    assert close(series[state["peak_tick"] - 1], max(series))
    assert sum(t > 10000 for t in series) == state["misses"]
    assert close(sum(state[f + "_us"] for f in ("floor", "algorithm", "worker", "other")), max(series))
    late, backlog, worst = 0, 0, 0
    for t in series:
        backlog = max(0, backlog + t - 10000)
        late += backlog > 0
        worst = max(worst, backlog)
    assert late == state["queue_misses"] and close(worst, state["max_lag_us"])


def payload():
    m = read("model.json")
    rgb = read("leds.json")
    assert m["version"] == "v0.6.10" and m["schema"] == 1
    assert (m["period_us"], m["cpu_mhz"], m["cores"]) == (10000, 160, 2)
    assert tuple(p["id"] for p in m["scenarios"]) == LOADS
    assert tuple(p["id"] for p in m["modes"]) == IDS
    assert set(rgb["frames"]) == set(IDS) and rgb["interval_ms"] == 100
    assert sum(r["count"] for r in rgb["rings"]) == 76
    with (RAW / "ticks.csv").open() as f:
        all_rows = list(csv.DictReader(f))
    assert len(all_rows) == 1600
    for v, label in zip(m["modes"], LABELS, strict=True):
        key = v["id"]
        v["name"] = label
        rows = [r for r in all_rows if r["mode"] == key]
        assert len(rows) == 200
        assert all(
            int(r["tick"]) == n + 1 and int(r["ms"]) == v["start_ms"] + 10 * n for n, r in enumerate(rows)
        )
        v["io"] = [{s: int(r[s]) for s in FIELDS} for r in rows]
        v["timeline"] = {key: [float(r[key + "_us"]) for r in rows] for key in LOADS}
        v["events"] = [
            [sum(int(r[k]) for k in r if k.startswith(group + "_")) for group in ("main", "worker")]
            for r in rows
        ]
        assert isclose(sum(sum(pair) for pair in v["events"]) / 200, v["algorithm"]["total_ops"])
        for profile in v["scenarios"]:
            test(v["timeline"][profile["id"]], profile)
        assert len(rgb["frames"][key]) == 20
        for frame in rgb["frames"][key]:
            assert len(frame) == 76 and all(len(c) == 3 and all(0 <= x <= 255 for x in c) for c in frame)
    for alt, base in zip(m["offset"]["scenarios"], m["modes"][-1]["scenarios"], strict=True):
        assert alt["id"] == base["id"] and alt["mean_us"] == base["mean_us"]
        test(m["offset"]["ticks_us"][alt["id"]], alt)
    m["rgb"] = rgb
    return m


def overview(m):
    # Keep comparisons to scale, including peaks over the ten millisecond boundary.
    st = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 720" width="1200" height="720" role="img" aria-labelledby="a b">',
        '<title id="a">Light Ring 算力仿真</title><desc id="b">每拍十毫秒。五种本地模式在中、高两档均有余量。高开销假设下三个语音阶段存在越限风险。</desc>',
        '<rect width="1200" height="720" rx="22" fill="#071821"/>',
        '<g font-family="-apple-system,Segoe UI,PingFang SC,Microsoft YaHei,sans-serif">',
    ]

    def text(x, y, s, size=21, c="#f5fbff", wt=500, align="start"):
        st.append(
            f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" font-weight="{wt}" text-anchor="{align}">{html.escape(s)}</text>'
        )

    def rect(x, y, w, h, c):
        st.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{min(4, h / 2)}" fill="{c}"/>')

    text(50, 67, "一拍 10 毫秒，够用吗？", 37, wt=650)
    text(50, 106, "ESP32-S3   /   双核 160 MHz    ·    每个场景取 200 拍稳态窗口", 20, "#b5d1dd")
    for x, name, color in ((802, "中等开销", "#7af1cd"), (978, "高开销", "#9fd7ff")):
        rect(x, 60, 23, 11, color)
        text(x + 35, 74, name, 21)
    x0 = 226
    unit = 51
    for j in range(0, 14, 2):
        x = x0 + unit * j
        text(
            x, 163, f"{j} ms" if j == 10 else str(j), 18, "#ffbd9c" if j == 10 else "#b6cddd", align="middle"
        )
        st.append(f'<path d="M{x} 180V622" stroke="#26414e" fill="none"/>')
    text(50, 163, "峰值时间", 18, "#b6cddd")
    text(1004, 163, "中等", 18, "#7af1cd", align="end")
    text(1135, 163, "高  /  ms", 18, "#9fd7ff", align="end")
    for i, v in enumerate(m["modes"]):
        y = 206 + i * 53 + (18 if i >= 5 else 0)
        text(50, y + 7, v["name"], 22)
        for n, color in enumerate(("#7af1cd", "#9fd7ff")):
            peak = v["scenarios"][1 + n]["peak_us"] / 1000
            ry = y - 12 + n * 16
            rect(x0, ry, min(peak, 10) * unit, 10, color)
            if peak > 10:
                rect(x0 + 10 * unit, ry, (peak - 10) * unit, 10, "#ffaf85")
            text(1004 + 131 * n, y + 7, f"{peak:.3f}", 22, color if peak <= 10 else "#ffaf85", 570, "end")
    st += [
        '<path d="M50 453H1150" stroke="#284854"/>',
        f'<path d="M{x0 + 10 * unit} 176V625" stroke="#ffc4a2" stroke-width="2" stroke-dasharray="6 4"/>',
    ]
    text(
        50,
        675,
        "每拍峰值包含外设等待和假设的任务开销。橙色标出越限时间。语音为选配，数据待上板校准。",
        20,
        "#c1d5df",
    )
    return "\n".join(st + ["</g></svg>\n"])


def compile_lab():
    raw = (HERE / "lab.html.in").read_text()
    m = payload()
    modes = "".join(
        f'<button type="button" data-mode="{k}">{label}</button>'
        for k, label in zip(IDS, LABELS, strict=True)
    )
    data = json.dumps(m, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    for token, value in (
        ("<!--MODES-->", modes),
        ("/*STYLES*/", (HERE / "lab.css").read_text()),
        ("/*DATA*/", data),
        ("/*BEHAVIOUR*/", (HERE / "lab.js").read_text()),
    ):
        assert raw.count(token) == 1
        raw = raw.replace(token, value)
    return {"index.html": raw, "budget.svg": overview(m)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true", help="update the two tracked outputs in place")
    write = p.parse_args().write
    for filename, source in compile_lab().items():
        output = HERE / filename
        if write:
            output.write_text(source)
        assert output.read_bytes() == source.encode(), f"stale file {filename}"
    print("PASS · 8 scenarios, 3 loads, 2 playback phases, 160 LED frames, 5,400 time samples")
