"""Import approved JLC SLA estimates, or recheck the preserved evidence offline.

No browser, upload or purchase actions.  Monetary arithmetic is in fen.
"""

from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import io
import json

ROOT = Path(__file__).resolve().parent
P = ROOT / "production"
E = P / "evidence"
URL = "https://www.jlc-3dp.cn/placeOrder"
VERSION = "0.6.7"
DATE = "2026-12-28"
SPECS = {
    "front": ("三扣上盖", "8001"),
    "button": ("标准键帽", "8001"),
    "baffle": ("四耳下隔光架", "9600"),
    "upper": ("连续上隔光环", "9600"),
    "rear-vent": ("双槽通风底座", "JLC Black"),
    "cradle": ("四孔托具", "9000HE"),
    "lift": ("拆盖楔", "9000HE"),
    "test-nut-fit": ("三档螺母窝", "JLC Black"),
    "test-latch-front": ("单扣上件", "8001"),
    "test-latch-rear": ("单扣下件", "JLC Black"),
    "test-four-holes": ("孔距环", "9600"),
    "test-stack-witness": ("等厚见证片", "9600"),
    "test-stack-front": ("合盖试片", "8001"),
    "test-stack-baffle": ("单耳试片", "9600"),
    "test-stack-upper": ("上环试片", "9600"),
    "test-stack-rear": ("合缝试片", "JLC Black"),
}
COLORS = {"8001": "半透明", "9600": "哑光白", "JLC Black": "黑色", "9000HE": "白色"}
# Number of file types, number of units per production type, selected service hours.
SCENARIOS = {
    "one": (5, 1, 120),
    "five": (5, 5, 120),
    "fast": (5, 5, 72),
    "tools": (7, 5, 120),
    "three": (10, 5, 120),
    "trial": (10, 1, 120),
    "pilot": (16, 1, 120),
    "all": (16, 5, 120),
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "duplicate key")
    return d


def read(file):
    return json.loads(file.read_text(encoding="utf8"), object_pairs_hook=unique)


def fen(v):
    n = Decimal(str(v)) * 100
    require(n == int(n) and n > 0, v)
    return int(n)


def rmb(n):
    return f"{n // 100}.{n % 100:02d}"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stls():
    items = read(ROOT / "output/dfm.json")["files"]
    out = {}
    for name in SPECS:
        part = items[name]
        file = ROOT / "output" / part["path"]
        require(
            file.stem == name
            and file.suffix == ".stl"
            and digest(file) == part["sha256"]
            and part["single_closed_shell"],
            name,
        )
        out[name] = dict(path="output/" + part["path"], sha256=part["sha256"])
    return out


def check(data, shots=E, prefix=""):
    require(
        data["url"] == URL
        and data["date_CST"] == DATE
        and data["version"] == VERSION
        and data["currency"] == "CNY"
        and data["stls"] == stls()
        and set(data["cases"]) == SCENARIOS.keys(),
        "evidence metadata",
    )
    for case, (types, per, hours) in SCENARIOS.items():
        c = data["cases"][case]
        shot = shots / (prefix + case + ".png")
        require(
            c["screenshot"] == f"evidence/{case}.png"
            and c["screenshot_sha256"] == digest(shot)
            and shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n",
            case,
        )
        require(
            c["hours"] == hours
            and set(c["prices"]) == {"48", "72", "120"}
            and fen(c["amount"]) == fen(c["prices"][str(hours)]),
            case,
        )
        prices = [fen(c["prices"][str(t)]) for t in (120, 72, 48)]
        require(prices == sorted(prices), case)
        rows = c["rows"]
        require(set(rows) == set(list(SPECS)[:types]), (case, rows.keys()))
        count = total = 0
        for name, r in rows.items():
            mat = SPECS[name][1]
            qty = per if name in list(SPECS)[:5] else 3 if name == "lift" else 1
            require(
                r["mat"] == mat
                and r["color"] == COLORS[mat]
                and r["qty"] == qty
                and r["finish"]
                and all(s.endswith(("：不需要", "：不支持")) for s in r["finish"]),
                (case, name, r),
            )
            unit, sub = map(fen, r["prices"])
            require(unit * qty == sub, (case, name, unit, qty, sub))
            count += qty
            total += sub
        require(total == fen(c["amount"]) and count == c["count"], case)
    cases = data["cases"]
    require(cases["fast"]["prices"] == cases["five"]["prices"], "service hours")
    for case, c in cases.items():
        if c["hours"] == 120:
            for name, r in c["rows"].items():
                require(
                    r["prices"][0] == cases["all"]["rows"][name]["prices"][0],
                    (case, name, "unit changed, review CSV"),
                )
    return cases


def table(data):
    cases = data["cases"]
    buf = io.StringIO(newline="")
    c = csv.writer(buf)
    c.writerow(
        (
            "分组",
            "零件",
            "STL 文件",
            "材料",
            "颜色",
            "可选后处理",
            "120h 单价 元",
            "首件含工装和九试片 数量",
            "首件全组 元",
            "五套含工装和九试片 数量",
            "五套全组 元",
            "仅五套正式件 数量",
            "仅正式件120h 元",
            "仅正式件72h 单价 元",
            "仅正式件72h 小计 元",
            "SHA256",
        )
    )
    for i, (name, (label, mat)) in enumerate(SPECS.items()):
        r = cases["all"]["rows"][name]
        u = cases["pilot"]["rows"][name]
        fast = cases["fast"]["rows"].get(name)
        group = (
            "正式件"
            if i < 5
            else "共用工装"
            if i < 7
            else "基础试片"
            if i < 10
            else "扩展试片"
        )
        c.writerow(
            (
                group,
                label,
                name + ".stl",
                mat,
                r["color"],
                "无",
                rmb(fen(r["prices"][0])),
                u["qty"],
                rmb(fen(u["prices"][1])),
                r["qty"],
                rmb(fen(r["prices"][1])),
                5 if fast else 0,
                rmb(fen(r["prices"][1])) if fast else "",
                rmb(fen(fast["prices"][0])) if fast else "",
                rmb(fen(fast["prices"][1])) if fast else "",
                data["stls"][name]["sha256"],
            )
        )
    return buf.getvalue().encode("utf-8-sig")


def selected(data, case):
    """Single-configuration list. One selected STL per row, quantities from the calculator."""
    c = data["cases"][case]
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(
        (
            "版本",
            "文件名",
            "零件",
            "材料",
            "颜色",
            "后处理",
            "件数",
            "120小时单价 元",
            "行价 元",
            "STL SHA256",
        )
    )
    for name in SPECS:
        if name not in c["rows"]:
            continue
        r = c["rows"][name]
        writer.writerow(
            (
                "v" + VERSION,
                name + ".stl",
                SPECS[name][0],
                r["mat"],
                r["color"],
                "无附加处理",
                r["qty"],
                rmb(fen(r["prices"][0])),
                rmb(fen(r["prices"][1])),
                data["stls"][name]["sha256"],
            )
        )
    writer.writerow(
        (
            "",
            "合计",
            "不含税及运费",
            "",
            "",
            "",
            c["count"],
            "",
            rmb(fen(c["amount"])),
            "",
        )
    )
    return buf.getvalue().encode("utf-8-sig")


def import_offline(source, shots):
    cases = {}
    for case, (_, _, hours) in SCENARIOS.items():
        name = "r2-" + case
        raw = read(source / (name + ".json"))[name]
        require(raw["source"] == URL, case)
        c = {k: raw[k] for k in ("amount", "count", "prices", "eta")}
        c["hours"] = hours
        c["rows"] = {
            k: {p: r[p] for p in ("mat", "color", "finish", "qty", "prices")}
            for k, r in raw["rows"].items()
        }
        c["screenshot"] = f"evidence/{case}.png"
        c["screenshot_sha256"] = digest(shots / ("lr67q-" + name + ".png"))
        cases[case] = c
    data = dict(
        url=URL,
        version=VERSION,
        date_CST=DATE,
        currency="CNY",
        scope="unsent estimate, tax and transport excluded",
        stls=stls(),
        cases=cases,
    )
    check(data, shots, "lr67q-r2-")
    E.mkdir(parents=True, exist_ok=True)
    for key in SCENARIOS:
        (E / (key + ".png")).write_bytes(
            (shots / ("lr67q-r2-" + key + ".png")).read_bytes()
        )
    (P / "quotes.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    (P / "quote.csv").write_bytes(table(data))
    for k in ("five", "trial"):
        (P / (k + ".csv")).write_bytes(selected(data, k))


def verify():
    data = read(P / "quotes.json")
    cases = check(data)
    require((P / "quote.csv").read_bytes() == table(data), "quote.csv")
    for k in ("five", "trial"):
        require((P / (k + ".csv")).read_bytes() == selected(data, k), k + ".csv")
    return {name: (c["count"], rmb(fen(c["amount"]))) for name, c in cases.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import-offline", nargs=2, type=Path, metavar=("JSON", "SCREENSHOTS")
    )
    args = parser.parse_args()
    if args.import_offline:
        import_offline(*args.import_offline)
    print(verify())
