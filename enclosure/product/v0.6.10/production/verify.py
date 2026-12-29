"""Offline verification for the v0.6.10 SLA estimates. No browser or network."""
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import csv
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = {  # production sets, shared tooling, basic coupons, selected hours
    "one": (1, False, False, 120),
    "five": (5, False, False, 120),
    "fast": (5, False, False, 72),
    "rush": (5, False, False, 48),
    "tools": (5, True, False, 120),
    "trial": (1, True, True, 120),
    "three": (5, True, True, 120),
}
SHEETS = {"five.csv": "five", "trial.csv": "trial", "quote.csv": "three"}
COLORS = {"8001": "半透明", "JLC Black": "黑色", "9600": "哑光白", "9000HE": "白色"}
COUPONS = {"test-nut-fit": "JLC Black", "test-latch-front": "8001", "test-latch-rear": "JLC Black"}


def require(valid, msg):
    if not valid:
        raise ValueError(msg)


def checksum(file):
    return sha256(file.read_bytes()).hexdigest()


def sheet(data, case):
    quote = data["cases"][case]
    yield ["版本", "分组", "文件名", "名称", "材料", "颜色", "可选后处理", "件数", "120小时单价 元", "小计 元", "STL SHA256"]
    for name, row in quote["rows"].items():
        part = data["stls"][name]
        yield ["v0.6.10", part["group"], name + ".stl", part["label"], row["mat"], row["color"],
               "无附加处理", str(row["qty"]), *row["prices"], part["sha256"]]
    yield ["", "合计", "", "未税且不含运费", "", "", "", str(quote["count"]), "", quote["amount"], ""]


def verify():
    data = json.loads((HERE / "quotes.json").read_text(encoding="utf-8"))
    cad = json.loads((ROOT / "output/checks.json").read_text(encoding="utf-8"))
    require(data["version"] == cad["mechanical_version"] == "0.6.10", "version")
    require(data["reference"] == {
        "quoted_version": "0.6.9", "source_commit": "95dd321e9ebe09c1aea18859100b8ad3ade1e78a",
        "match": "identical_stl_sha256", "new_quote": False}, "quotation provenance")
    require(data["currency"] == "CNY" and data["url"] == "https://www.jlc-3dp.cn/placeOrder", "source")
    require(data["date_CST"] == "2026-12-29" and data["cases"].keys() == CASES.keys(), "cases")
    with (ROOT / "BOM.csv").open(encoding="utf-8-sig", newline="") as f:
        bom = {r["规格或文件"].split(".stl")[0]: r for r in csv.DictReader(f) if ".stl" in r["规格或文件"]}
    require(len(bom) == 8 and data["stls"].keys() == bom.keys() | COUPONS.keys(), "BOM coverage")
    for name, item in data["stls"].items():
        folder = "coupons" if name in COUPONS else "stl" if name in cad["printed"] else "tools"
        rel = f"{folder}/{name}.stl"
        require(item["path"] == "output/" + rel, name)
        require(item["sha256"] == cad["files_sha256"][rel] == checksum(ROOT / "output" / rel), name)
    for case, (sets, tools, coupons, hours) in CASES.items():
        q = data["cases"][case]
        png = f"evidence/{case}.png"
        require(q["screenshot"] == png and q["screenshot_sha256"] == checksum(HERE / png), png)
        required = {n: int(r["五套净用" if sets == 5 else "单套净用"]) for n, r in bom.items()
                    if tools or r["类别"] == "SLA 正式件"}
        if coupons:
            required.update(dict.fromkeys(COUPONS, 1))
        require({n: r["qty"] for n, r in q["rows"].items()} == required, case + " quantities")
        total = Decimal(0)
        for name, row in q["rows"].items():
            mat = COUPONS[name] if name in COUPONS else bom[name]["规格或文件"].split(" · ")[1]
            require(mat == row["mat"] or mat.startswith(row["mat"] + " "), name + " material")
            require(COLORS[row["mat"]] == row["color"], name + " color")
            require(row["finish"] and all(t.endswith(("：不需要", "：不支持")) for t in row["finish"]), name + " finish")
            unit, subtotal = map(Decimal, row["prices"])
            require(unit > 0 and unit * row["qty"] == subtotal, name + " amount")
            total += subtotal
        require(q["count"] == sum(required.values()) and q["hours"] == hours, case)
        require(total == Decimal(q["amount"]) == Decimal(q["prices"][str(hours)]), case + " amount")
        if case in ("fast", "rush"):
            require(q["prices"] == data["cases"]["five"]["prices"], case + " tiers")
        print(f"{case}  {q['count']} 件  {hours} h  ¥{total:.2f}")
    for file, case in SHEETS.items():
        with (HERE / file).open(encoding="utf-8-sig", newline="") as f:
            require(list(csv.reader(f)) == list(sheet(data, case)), file)


if __name__ == "__main__":
    verify()
