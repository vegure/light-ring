"""Rebuild or verify the five-board assembly D estimate from local snapshots."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent
EDA = DIR.parents[3] / "hardware/lceda"
R3 = "C543790"


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def amount(x):
    return str(x.quantize(D(".01"), rounding=ROUND_HALF_UP))


def tier(prices, qty):
    tiers = {int(n): D(v) for n, v in prices.items()}
    assert min(tiers) == 1 and min(tiers.values()) > 0
    return tiers[max(q for q in tiers if q <= qty)]


def count_pads(cpl):
    """Separate numbered copper records, unique lands and J1 shell slots."""
    spec = spec_from_file_location("check_v0610", EDA / "check_v0610.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    docs = reader.load(EDA / "LightRing-v0.6.10/pcb/light-ring.epcb2")
    board, = docs["PCB"].values()
    placed = {x["位号"]: x for x in cpl}
    copper, lands, excess, slots, found = Counter(), Counter(), {}, [], set()
    duplicate, frp_sites = set(), set()
    for cid, part in board["COMPONENT"].items():
        attrs = board["attrs"][cid]
        ref = attrs["Designator"]
        if ref not in placed:
            continue
        assert ref not in found and attrs["LCSC"] == placed[ref]["立创编号"], ref
        found.add(ref)
        pads = docs["FOOTPRINT"][attrs["Footprint"]]["PAD"].values()
        if attrs["Manufacturer Part"].startswith("FRP0402"):
            frp_sites.add(ref)
            left, right = sorted(pads, key=lambda p: p["centerX"])
            assert left["defaultPad"] == right["defaultPad"] and left["centerY"] == right["centerY"]
            pitch = (right["centerX"] - left["centerX"]) * 0.0254
            width = left["defaultPad"]["width"] * 0.0254
            height = left["defaultPad"]["height"] * 0.0254
            assert tuple(round(d, 3) for d in (pitch-width, pitch+width, height)) == (0.48, 1.56, 0.64), ref
        counts = defaultdict(list)
        side = {1: "Top", 2: "Bottom"}[part["layerId"]]
        assert side == placed[ref]["面别"]
        for p in pads:
            if not p["num"]:
                continue
            if p["layerId"] == 12:
                slots.append((ref, p["num"]))
                continue
            assert p["layerId"] in (1, 2)
            geometry = {k: p[k] for k in ("centerX", "centerY", "layerId", "padAngle",
                        "relativeAngle", "defaultPad", "specialPad", "padOffsetX", "padOffsetY")}
            counts[json.dumps(geometry, sort_keys=True)].append(p["num"])
        n = sum(len(v) for v in counts.values())
        duplicate.update((ref, *sorted(v)) for v in counts.values() if len(v) > 1)
        lands[side] += len(counts)
        copper[side] += n
        split = int(placed[ref]["锡膏开口"]) - n
        if split:
            excess[ref] = split
    assert found == set(placed) and slots == [("J1", "SH")] * 4
    assert copper == {"Top": 460, "Bottom": 353}
    assert lands == {"Top": 460, "Bottom": 349}
    assert duplicate == {("J1", "A1", "B12"), ("J1", "A12", "B1"),
                         ("J1", "A4", "B9"), ("J1", "A9", "B4")}
    assert excess == {"U2": 3, "U7": 3, "U15": 3}
    assert len(frp_sites) == 31
    return dict(copper_records=sum(copper.values()), unique_lands=sum(lands.values()),
                shell_slots=len(slots), paste_records=sum(copper.values()) + sum(excess.values()))


def board_and_smt(terms, cpl):
    board, rates = terms["pcb"], terms["smt"]
    boards = board["quantity"]
    assert boards == 5 and board["layers"] == 4 and board["thickness_mm"] == "1.6"
    assert board["stack"] == "JLC04161H-3313（免费）" and board["impedance_control"] == "无要求"
    assert board["finish"] == "ENIG 1 µin" and board["copper_oz"] == ["1", "0.5"]
    pcb = {k: D(board[k + "_CNY"]) for k in ("lot", "ENIG", "impedance")}
    assert sum(pcb.values()) == D(board["total_CNY"]) and pcb["impedance"] == 0
    pads = count_pads(cpl)
    # J1's four pairs overlap. Keep all 813 numbered records for a conservative comparison.
    codes = {face: {p["立创编号"] for p in cpl if p["面别"] == face} for face in ("Top", "Bottom")}
    assert codes["Top"] & codes["Bottom"] == {"C1525"}
    reels = len(codes["Top"] | codes["Bottom"])
    assert reels == 46 and rates["sides"] == 2
    inspections = set(rates["xray_designators"])
    assert inspections == {"U2", "U6", "U7", "U8", "U9", "U15"}
    assert inspections <= {p["位号"] for p in cpl}
    assert 11 <= len(inspections) * boards <= 50
    width, height = map(D, board["size_cm"])
    assert width == height == D("7.4")

    def cost(key):
        return D(rates[key + "_CNY"])

    assembly = {
        "engineering_and_standard_stencil": rates["sides"] * (cost("engineering_per_side") + cost("stencil_per_side")),
        "reels": reels * cost("reel_per_part"),
        "placement": pads["copper_records"] * boards * cost("placement_per_point"),
        "J1_solder_allowance": cost("through_hole_setup") + pads["shell_slots"] * boards * cost("through_hole_per_point"),
        "X_ray_allowance": len(inspections) * boards * cost("xray_per_chip"),
        "pack": cost("pack_fixed") + width * height * boards * cost("pack_per_cm2"),
    }
    return pcb, assembly, pads


def probe_cost(terms):
    installed = Counter()
    for r in read(EDA / "release/LightRing-v0.6.10-Manual_NTC.csv"):
        installed[r["型号"]] += int(r["5套净数量"])
    probes = terms["manual_probes"]
    assert len(probes) == len(installed) == 2 and {v["mpn"]: v["quantity"] for v in probes} == installed
    return {v["mpn"]: amount(v["quantity"] * D(v["unit_CNY"])) for v in probes}


def build():
    if not __debug__:
        raise RuntimeError("Run without -O to enable the production checks.")
    prices = json.loads((DIR / "smt-prices.json").read_text(encoding="utf-8"))
    terms = json.loads((DIR / "terms.json").read_text(encoding="utf-8"))
    bill = [p for p in read(DIR.parent / "bom.csv") if p["类别"] == "SMT"]
    cpl = read(DIR.parent / "placements.csv")
    sourcing = read(EDA / "verification/sourcing.csv")
    plans = {r["LCSC"]: r for r in sourcing}
    assert len(prices) == len(bill) == len(sourcing) == len(plans) == 46 and len(cpl) == 250
    assert set(prices) == set(plans) == {r["立创编号"] for r in bill}
    assert sum(int(p["锡膏开口"]) for p in cpl) == 822
    assert sum(p["net_5"] for p in prices.values()) == 1250
    assert sum(p["planned_5"] for p in prices.values()) == 1895
    assert Counter(p["library"] for p in prices.values()) == {"基础库": 7, "扩展库": 39}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["立创编号", "型号", "品牌", "位号", "工程封装", "料库", "五套净量", "五套计划",
                "库存快照", "计划缺口", "净量档单价", "计划量档单价", "净用金额", "计划金额",
                "按净量档备料金额", "计价状态", "核对时间", "来源",
                "供料方式", "计价库存", "计价核对时间", "SMT来源"])
    ledger, missing, placed = {}, [], {}
    for part in bill:
        k = part["立创编号"]
        t, plan_row = prices[k], plans[k]
        assert t["code"] == k and t["mpn"] == part["型号或物料"] == plan_row["MPN"], k
        refs = t["designators"].split(",")
        assert set(refs) == set(part["位号或部位"].split(",")) == set(plan_row["Designator"].split(",")), k
        for ref in refs:
            assert ref not in placed, ref
            placed[ref] = k
        net, plan, stock = t["net_5"], t["planned_5"], t["inventory"]
        assert int(part["五套净量"]) == int(plan_row["Net_5"]) == net == 5 * len(refs)
        assert plan == int(plan_row["Planning_qty_5"]) and plan >= net > 0
        assert stock == int(plan_row["SMT_stock_pcs"]) and stock >= 0
        assert t["library"] == plan_row["Library"] and t["url"] == plan_row["Source"]
        assert plan_row["Standard_SMT_only"] == ("yes" if t["standard_only"] else "")
        assert datetime.fromisoformat(t["checked_at"]).replace(microsecond=0) == datetime.fromisoformat(plan_row["Checked_at"])
        if stock < plan:
            missing.append(k)
        if k == R3:
            alt = t["customer_supply"]
            assert refs == ["R3"] and plan == 50 and stock == 1 and not t["tiers_CNY"]
            assert alt["mpn"].replace("-", "") == t["mpn"] == "ERJU2RD1201X"
            assert alt["pack"] == "Cut Tape (CT)" and alt["order_code"] == "10-ERJ-U2RD1201XCT-ND"
            supplier, remark = "客供剪带", "立创商城 DigiKey，连续 50 颗，待确认入库"
        else:
            assert "customer_supply" not in t
            alt, supplier, remark = t, "厂供", "SMT 库公开阶梯价"
        assert alt["inventory"] >= plan, k
        pn, pp = (tier(alt["tiers_CNY"], n) for n in (net, plan))
        ledger[k] = (net * pn, plan * pp, plan * pn)
        w.writerow([k, t["mpn"], t["vendor"], part["位号或部位"], part["封装"], t["library"],
                    net, plan, stock, max(0, plan-stock), pn, pp, *ledger[k], remark,
                    t["checked_at"], alt["url"], supplier, alt["inventory"], alt["checked_at"], t["url"]])
    assert placed == {p["位号"]: p["立创编号"] for p in cpl}
    assert missing == [R3]
    pcb, assembly, counts = board_and_smt(terms, cpl)
    board_cost, smt_cost = sum(pcb.values()), sum(assembly.values())
    probes = probe_cost(terms)
    result = {"date_CN": "2026-12-29", "currency": "CNY", "boards": 5,
              "version": "v0.6.10", "assembly": "D", "materials": len(bill), "planned_qty": 1895,
              "pcb_items": pcb, "pcb": amount(board_cost),
              "smt_items": assembly, "smt": amount(smt_cost), "smt_exact": smt_cost,
              "pad_counts_per_board": counts, "missing": missing,
              "customer_supplied_codes": [R3], "probe_items_separate": probes,
              "probes_separate_CNY": amount(sum(D(v) for v in probes.values()))}
    for i, name in enumerate(("net", "plan", "plan_at_net_tiers")):
        stocked = sum(row[i] for k, row in ledger.items() if k != R3)
        supplied = ledger[R3][i]
        exact = stocked + supplied
        total = exact + board_cost + smt_cost
        # with_placeholder is the legacy Pages key. It now includes the priced R3 cut tape.
        result[name] = {"with_placeholder": exact, "stocked": stocked, "customer_supplied": supplied,
                        "total_CNY": exact, "parts_CNY": amount(exact), "PCBA_exact_CNY": total,
                        "PCBA_CNY": amount(total), "per_board_CNY": amount(total / 5)}
    return {"five.csv": ("\ufeff" + out.getvalue()).encode("utf-8"),
            "budget.json": (json.dumps(result, default=str, ensure_ascii=False, indent=2) + "\n").encode("utf-8")}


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
    print((DIR / "budget.json").read_text(encoding="utf-8"))
