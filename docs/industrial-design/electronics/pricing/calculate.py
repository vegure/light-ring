"""Rebuild five-board budgets using the GitHub snapshot. No account or network."""
import argparse
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
import csv
import io
import json
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

DIR = Path(__file__).resolve().parent


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def amount(x):
    return str(x.quantize(D(".01"), rounding=ROUND_HALF_UP))


def count_pads(cpl):
    """Count numbered copper pads in native EDA footprints, excluding plated slots."""
    eda = DIR.parents[3] / "hardware/lceda"
    spec = spec_from_file_location("check_v062", eda / "check_v062.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    docs = reader.load(eda / "LightRing-v0.6.2/pcb/light-ring.epcb2")
    board, = docs["PCB"].values()
    placed = {x["位号"]: x for x in cpl}
    copper, excess, slots, found = Counter(), {}, [], set()
    for cid, part in board["COMPONENT"].items():
        attrs = board["attrs"][cid]
        ref = attrs["Designator"]
        if ref not in placed:
            continue
        assert ref not in found
        found.add(ref)
        pads = docs["FOOTPRINT"][attrs["Footprint"]]["PAD"].values()
        numbered = [p for p in pads if p["num"]]
        slots.extend((ref,p["num"]) for p in numbered if p["layerId"] == 12)
        n = sum(p["layerId"] in (1,2) for p in numbered)
        side = {1: "Top", 2: "Bottom"}[part["layerId"]]
        assert side == placed[ref]["面别"]
        copper[side] += n
        split = int(placed[ref]["锡膏开口"]) - n
        if split:
            excess[ref] = split
    assert found == set(placed) and slots == [("J1", "SH")] * 4
    assert copper == {"Top": 460, "Bottom": 353}
    assert excess == {"U2": 3, "U7": 3, "U15": 3}
    return sum(copper.values())


def build():
    prices = json.loads((DIR / "smt-prices.json").read_text(encoding="utf-8"))
    bill = [p for p in read(DIR.parent / "bom.csv") if p["类别"] == "SMT"]
    cpl = read(DIR.parent / "placements.csv")
    plans = read(DIR.parents[3] / "hardware/lceda/verification/sourcing.csv")
    assert len(prices) == len(bill) == len(plans) == 48 and len(cpl) == 250
    assert sum(int(p["锡膏开口"]) for p in cpl) == 822
    assert {p["LCSC"]: int(p["Planning_qty_5"]) for p in plans} == {
        k: p["planned_5"] for k, p in prices.items()
    }
    assert sum(p["net_5"] for p in prices.values()) == 1250
    assert sum(p["planned_5"] for p in prices.values()) == 1960
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["立创编号", "型号", "品牌", "位号", "工程封装", "料库", "五套净量", "五套计划",
                "库存快照", "计划缺口", "净量档单价", "计划量档单价", "净用金额", "计划金额",
                "按净量档备料金额", "计价状态", "核对时间", "来源"])
    ledger, missing, placed = [], [], {}
    for part in bill:
        k = part["立创编号"]
        t = prices[k]
        assert t["code"] == k and t["mpn"] == part["型号或物料"]
        assert set(t["designators"].split(",")) == set(part["位号或部位"].split(","))
        for ref in t["designators"].split(","):
            assert ref not in placed
            placed[ref] = k
        net, plan, stock = t["net_5"], t["planned_5"], t["inventory"]
        assert int(part["五套净量"]) == net == 5 * len(t["designators"].split(","))
        assert plan >= net > 0 and stock >= 0
        tiers = {int(n): D(v) for n, v in t["tiers_CNY"].items()}
        if not tiers or stock < plan:
            missing.append(k)
        if tiers:
            assert min(tiers) == 1 and min(tiers.values()) > 0
            pn = tiers[max(q for q in tiers if q <= net)]
            pp = tiers[max(q for q in tiers if q <= plan)]
            remark = "公开阶梯价" if stock >= plan else "库存不足"
        else:
            assert t["reference_CNY"] is not None
            pn = pp = D(t["reference_CNY"])
            remark = "缺货，仅参考价占位"
        sums = [net * pn, plan * pp, plan * pn]
        ledger.append([k, *sums])
        w.writerow([k, t["mpn"], t["vendor"], t["designators"], part["封装"], t["library"],
                    net, plan, stock, max(0, plan-stock), pn, pp, *sums, remark,
                    t["checked_at"], t["url"]])
    assert placed == {p["位号"]: p["立创编号"] for p in cpl}
    assert missing == ["C543790"]
    assert prices[missing[0]]["designators"] == "R3"
    def subtotal(i, priced_only):
        return sum(v[i] for v in ledger if not priced_only or v[0] not in missing)

    # The rate estimates do not count split paste windows as individual solder joints.
    # A CAM review is required for actual billing, tool changes and hidden pins.
    pcb = {"lot": D("50"), "ENIG": D("103.83"), "impedance": D("200")}
    assembly = {"engineering_and_standard_stencil": D(2)*(150+50),
                "reels": D(len(bill))*8, "placement": count_pads(cpl)*5*D("0.01"),
                "J1_solder_allowance": 20+4*5*D("0.10"),
                "X_ray_allowance": D(6)*5*5, "pack": 3+D("7.4")**2*5*D("0.0002")}
    result = {"date_CN": "2026-12-29", "currency": "CNY", "boards": 5,
              "pcb_items": pcb, "pcb": amount(sum(pcb.values())),
              "smt_items": assembly, "smt": amount(sum(assembly.values())),
              "missing": missing}
    for i, name in enumerate(("net", "plan", "plan_at_net_tiers"), 1):
        exact = subtotal(i, False)
        result[name] = {"with_placeholder": exact, "stocked": subtotal(i, True),
                        "parts_CNY": amount(exact),
                        "PCBA_CNY": amount(exact + sum(pcb.values()) + sum(assembly.values()))}
    return {"five.csv": ("\ufeff" + out.getvalue()).encode("utf-8"),
            "budget.json": (json.dumps(result, default=str, indent=2) + "\n").encode("utf-8")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    for filename, content in build().items():
        if opts.check:
            if (DIR / filename).read_bytes() != content:
                raise SystemExit(f"Rebuild {filename}")
        else:
            (DIR / filename).write_bytes(content)
    print((DIR / "budget.json").read_text())
