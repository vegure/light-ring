"""Render the auditable tables from verify.py output, using the standard library."""

import argparse
import csv
from collections import defaultdict
import json
from pathlib import Path

from catalogue import CASES, DETAIL, REGRESSION

BASE = Path(__file__).resolve().parent
REF = BASE / "reference"
OUT = BASE / "results.md"


def read(name):
    with (REF / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def val(r, col, digits=2, sign=""):
    return f"{float(r[col]):{sign}.{digits}f}" if r[col] else "—"


def build():
    data = read("summary.csv")
    alt = read("resolution.csv")
    meta = json.loads((REF / "audit.json").read_text())
    assert [r["case"] for r in data] == list(CASES)
    assert [r["case"] for r in alt] == list(REGRESSION)
    assert meta["scenarios"] == len(data) == 60
    assert meta["checks"] == len(alt) == 30
    assert meta["fields"] == len(DETAIL) == 16
    assert all(r["title"] == CASES[r["case"]]["title"] for r in data)
    assert all(
        not (float(r["duration_s"]) < float(r["lit_s"]) or float(r["lit_s"]) < 0)
        for r in data
    )
    notes = [
        "# Light Ring v0.6.10 · 60 个工况与 30 个离散参数对照",
        "",
        "[交互曲线](index.html) · [试验条件](method.md) · [退档和恢复](control_notes.md) · [返回摘要](README.md)",
        "",
        "每个标题可进入对应场景。带 ◆ 的条目附电芯峰值时刻的 8 层截面。温度单位为 °C。"
        "电芯、四层板与外壳分别取空间和时间最大值。峰值秒数为电芯到峰值的时刻。"
        "热退档取较热的板温读数首次达到 40°C 的时间，低档启动也可触发。"
        "未出现的事件用 —。有光时间包含高、中、低、热限流及可能的恢复。",
        "",
        "净放电为正值表示电池供能，负值表示净充入。USB 组亮灯很短也会继续计算余热或硬件充电。"
        "室温、桌面、不利装配和传感器低读均指指定数值假设，未作概率抽样。"
        "环境越热可能关得越早，因此电芯峰值未必按环境温度递增。",
    ]
    groups = defaultdict(list)
    for i, r in enumerate(data, 1):
        spec = CASES[r["case"]]
        usb = any(s["usb"] != "battery" for s in spec["stages"])
        group = "USB 及插拔" if usb else f"{spec['ambient']}°C 电池供电"
        groups[group].append((i, r))
    for name in sorted(
        groups, key=lambda k: 100 if k.startswith("USB") else int(k.split("°")[0])
    ):
        entries = groups[name]
        peak = max((r for i, r in entries), key=lambda v: float(v["cell_C"]))
        notes += [
            "",
            "## " + name,
            "",
            f"本组 {len(entries)} 项。最高电芯温度出现在「{peak['title']}」，为 **{val(peak, 'cell_C')}°C**。",
            "",
            "| 场景 | 环境 | 电芯 | 到峰 s | PCB | 外壳 | 热退档 s | 有光 / 总分 | 平均热 W | 净放电 mAh |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for i, r in entries:
            k = r["case"]
            title = f"[{i:02d} · {r['title']}](index.html#{k})" + (
                " ◆" if k in DETAIL else ""
            )
            frame = f"{float(r['lit_s']) / 60:.2f} / {float(r['duration_s']) / 60:g}"
            fields = [
                title,
                r["ambient_C"],
                val(r, "cell_C"),
                r["peak_s"],
                val(r, "pcb_C"),
                val(r, "surface_C"),
                val(r, "hot_s", 2),
                frame,
                val(r, "heat_W", 3),
                val(r, "discharge_mAh", 2, "+"),
            ]
            notes.append("| " + " | ".join(fields) + " |")
    notes += [
        "",
        "## 网格和时间步的影响",
        "",
        "下表是对照组减去同工况主结果，温差为 °C，时间差为秒。格数表示每边的横向划分数。主模型 84 格、热步长 1 秒。"
        "若任一组未触发动作则不计算该动作的时间差。所有工况的控制节拍仍为 10 ms。",
        "",
        "| 主工况 | 格数 | 步长 s | 电芯峰值差 | 外壳峰值差 | 板峰值差 | 热退档时间差 | 累计有光差 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in alt:
        base, n, dt = REGRESSION[r["case"]]
        assert n == int(r["grid"]) and dt == float(r["dt_s"])
        cols = [
            "delta_cell_C",
            "delta_surface_C",
            "delta_pcb_C",
            "delta_hot_s",
            "delta_lit_s",
        ]
        diff = [val(r, k, 3 if k.endswith("_C") else 2, "+") for k in cols]
        fields = [f"[{base}](index.html#{base})", str(n), str(dt), *diff]
        notes.append("| " + " | ".join(fields) + " |")

    def largest(k):
        return max((r for r in alt if r[k]), key=lambda r: abs(float(r[k])))

    worst = largest("delta_cell_C")
    light = largest("delta_lit_s")
    board = largest("delta_pcb_C")
    hot = largest("delta_hot_s")
    assert abs(abs(float(worst["delta_cell_C"])) - meta["max_cell_delta_C"]) < 1e-8
    assert abs(abs(float(light["delta_lit_s"])) - meta["max_light_delta_s"]) < 1e-8
    notes += [
        "",
        f"电芯峰值最大绝对差 {meta['max_cell_delta_C']:.3f}°C（{worst['case']}），"
        f"板峰值最大绝对差 {abs(float(board['delta_pcb_C'])):.3f}°C（{board['case']}）。"
        f"可比较的首次热退档时间最大绝对差 {abs(float(hot['delta_hot_s'])):.2f} 秒（{hot['case']}），"
        f"累计有光时间最大绝对差 {meta['max_light_delta_s']:.2f} 秒（{light['case']}）。"
        "门限附近的动作会随取样步长跳变。这些结果无法估计未建模的真实测温偏差。",
        "",
        "## 数值检查",
        "",
        f"共 {meta['steps']:,} 个时间步。每步检查电功率和整机、设备、桌面及电芯能量收支，"
        "核对响应事件、板温偏差、积分电流、温度峰值和切片。最大累计能量残差绝对值如下。",
        "",
        "| 边界 | 最大绝对残差 J |",
        "|---|---:|",
    ]
    for k, label in (
        ("all", "机身与桌面合计"),
        ("device", "机身"),
        ("desk", "桌面"),
        ("cell", "电芯"),
    ):
        notes.append(f"| {label} | {meta['errors'][k + '_J']:.3g} |")
    notes += [
        "",
        "[审计 JSON](reference/audit.json) · [主结果 CSV](reference/summary.csv) · [网格 CSV](reference/resolution.csv) · [时程 ZIP](reference/histories.zip)",
        "",
        f"模型输入 SHA-256　`{meta['signature']}`",
    ]
    return "\n".join(notes) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    result = build()
    if args.check:
        assert OUT.read_text(encoding="utf-8") == result
    else:
        OUT.write_text(result, encoding="utf-8")
    print("Matched 60 cases and 30 comparisons")
