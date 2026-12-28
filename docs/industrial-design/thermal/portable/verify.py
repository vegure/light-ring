"""核对原始 1 s 基准算例的温度、保护事件和热量。只读已有输出。"""

import argparse
import csv
import json
from math import isclose
from pathlib import Path

from prepare import HERE, check_inputs


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def equal(label, new, old, tolerance=0.0):
    if (old is None and new is None) or (
        old is not None
        and new is not None
        and isclose(float(new), float(old), rel_tol=0, abs_tol=tolerance)
    ):
        return
    raise ValueError(f"{label} 实算 {new}，原记录 {old}")


def compare(case, output, ref):
    path = output / case
    result = read(path / "run.json")
    if result["id"] != case:
        raise ValueError("工况编号不符")
    for key in (
        "duration_s",
        "dt_s",
        "first_hot_s",
        "first_standby_s",
        "first_off_s",
        "first_ce_cut_s",
        "input_derates",
    ):
        equal(key, result[key], ref[key])
    if result["first_40C"] != ref["first_40C"]:
        raise ValueError(f"{case} 首次到达 40 °C 的事件不一致")
    for k, v in ref["structure"].items():
        equal(k, result["mesh"][k], v, 1e-8)
    q = result["integrals"]
    for k, v in ref["integrals"].items():
        equal(k, q[k], v, 0.01)
    equal("整机储热", result["final_stored_J"], ref["final_stored_J"], 0.01)
    out = q["loss_front_J"] + q["loss_rear_J"] + q["loss_rim_J"]
    equal("整机收支", q["heat_J"] - out, result["final_stored_J"], 1e-5)
    with (path / "history.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    equal("热步总数", len(rows), ref["duration_s"])
    for i, row in enumerate(rows, start=1):
        equal("逐秒时间", row["t_s"], i)
    equal("累计热源", sum(float(row["heat_W"]) for row in rows), q["heat_J"], 1e-5)
    cell = (
        q["cell_from_pcb_J"]
        + q["cell_from_pcm_J"]
        + q["cell_from_probes_J"]
        + q["cell_J"]
        - q["cell_to_rear_J"]
    )
    equal("电芯收支", rows[-1]["cell_stored_J"], cell, 1e-5)
    for name, tag in ref["peaks"].items():
        metrics = result["peaks"][name]
        peak = max(float(row[name + "_C"]) for row in rows)
        equal(name, peak, metrics["C"], 1e-5)
        equal(name, metrics["C"], tag["C"], 0.01)
        equal(name + " 峰值时间", metrics["t_s"], tag["t_s"], 1)
    first = result["first_hot_s"]
    event = "无" if first is None else f"{first} s"
    print(
        f"{case:<10} 主板 {result['peaks']['pcb']['C']:.4f} °C，"
        f"电芯 {result['peaks']['cell']['C']:.4f} °C，"
        f"可触面 {result['peaks']['surface']['C']:.4f} °C，"
        f"发热 {q['heat_J']:.4f} J，首次热降额 {event}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results")
    parser.add_argument("--case", nargs="+", default=["medium"])
    args = parser.parse_args()
    check_inputs()
    refs = read(HERE / "inputs/reference.json")
    selected = list(refs) if args.case == ["all"] else args.case
    for k in selected:
        compare(k, args.output, refs[k])
    print(f"{len(selected)} 个工况已通过温度、事件和收支校验。")


if __name__ == "__main__":
    main()
