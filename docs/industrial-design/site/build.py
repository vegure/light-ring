"""Build the v0.6.9 Pages entry from repository data. Keep earlier deployments intact."""
from pathlib import Path
from hashlib import sha256
from decimal import Decimal as D
import argparse
import csv
import io
import json
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
E = HERE.parent / "electronics"
P = E / "pricing"
M = ROOT / "enclosure/product/v0.6.9"
O = M / "optics"
T = ROOT / "docs/thermal-assembly-v0.6.9"
V = ROOT / "video/v0.6.9"
GH = "https://github.com/vegure/light-ring/blob/main/"
film = "Light-Ring-v0.6.9"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_data():
    parts = rows(P / "five.csv")
    bom = {p["立创编号"]: p for p in rows(E / "bom.csv") if p["类别"] == "SMT"}
    pins = {p["位号"]: p for p in rows(E / "placements.csv")}
    items = []
    for p in parts:
        key = p["立创编号"]
        b = bom[key]
        loc = {}
        for ref in p["位号"].split(","):
            x = pins[ref]
            assert x["立创编号"] == key
            loc[ref] = [x["面别"], x["X_mm"], x["Y_mm"], x["转角_deg"], x["锡膏开口"]]
        items.append(dict(code=key, name=p["型号"], brand=p["品牌"], package=b["封装"],
                          note=b["说明"], catalog=b["TDK目录号"], lib=p["料库"], loc=loc,
                          stock=int(p["库存快照"]), missing=int(p["计划缺口"]),
                          qty=int(p["五套净量"]), plan=int(p["五套计划"]), price=p["计划量档单价"],
                          cost=p["计划金额"], source=p["来源"], shop=b["LCSC链接"],
                          smt=p["SMT来源"], supply=p["供料方式"], pricingStock=int(p["计价库存"])))
    assert len(items) == 46 and sum(len(p["loc"]) for p in items) == len(pins) == 250
    assert sum(p["plan"] for p in items) == 1895
    budget = load(P / "budget.json")
    assert sum(D(p["cost"]) for p in items) == D(budget["plan"]["total_CNY"])
    assert [p["code"] for p in items if p["missing"]] == budget["customer_supplied_codes"] == ["C543790"]
    assert budget["assembly"] == "D" and sum(p["qty"] for p in items) == 1250
    assert all(p["plan"] <= p["pricingStock"] for p in items)
    assert D(budget["pcb_items"]["impedance"]) == 0
    html = (HERE / "index.html").read_text()
    for cost in (budget["pcb"], budget["smt"], budget["plan"]["parts_CNY"], budget["plan"]["PCBA_CNY"]):
        assert f"¥{D(cost):,.2f}" in html
    cases = load(M / "production/quotes.json")["cases"]
    prints = {k: cases[k]["prices"] for k in ("five", "tools", "three", "trial")}
    assert prints["five"]["120"] == "188.90"
    per_part = {cases[k]["hours"]: {f:p["prices"][1] for f,p in cases[k]["rows"].items()}
                for k in ("five","fast","rush")}
    return dict(parts=items, prints=prints, budget=budget, subtotal=per_part)


def read_thermal():
    cases = ["desk", "under", "occluded", "t30", "t35", "t40", "usb"]
    data = {}
    table = {row["case"]: row for row in rows(T / "reference/summary.csv")}
    with zipfile.ZipFile(T / "reference/histories.zip") as arc:
        for k in cases:
            info = table[k]
            lines = list(csv.DictReader(io.TextIOWrapper(arc.open(k + ".csv"), encoding="utf-8-sig")))
            assert len(lines) in (3600, 3601) and int(float(lines[-1]["t_s"])) == 3600
            arr = []
            for i, p in enumerate(lines):
                assert float(p["t_s"]) == i + 3601 - len(lines)
                arr.append([round(float(p[c])*100) for c in ("cell_C","pcb_C","surface_C")])
            if len(arr) == 3600:
                arr.insert(0, [round(float(info["ambient_C"]) * 100)]*3)
            assert max(a[0] for a in arr) == round(float(info["cell_C"])*100)
            data[k] = dict(title=info["title"], peak=int(float(info["peak_s"])),
                           ambient=info["ambient_C"], samples=arr)
    return data


def render_pages(out, kits):
    files = []
    def put(name, raw):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
        files.append(path)
    def copy(src, name):
        put(name, src.read_bytes())
    def js(name, data):
        put(f"{name}.js", "window." + name + "=" + json.dumps(data, ensure_ascii=False,
                                                               separators=(",", ":")) + ";\n")
    data = read_data()
    heat = read_thermal()
    for name in ["index.html", "ring69.css", "ring69.js", "mark69.svg"]:
        copy(HERE / name, name)
    js("ringData69", data)
    js("temperatures69", heat)
    for suffix, key in [("", "promo"), ("-short", "short")]:
        copy(V / (film+suffix+".mp4"), f"media/{key}-v0.6.9.mp4")
        subtitles = (V / (film+suffix+".zh-CN.srt")).read_text(encoding="utf-8-sig")
        put(f"media/{key}-v0.6.9.zh-CN.vtt", "WEBVTT\n\n" + re.sub(
            r"(?<=\d\d:\d\d:\d\d),(?=\d\d\d)", ".", subtitles))
    for key in ("cover", "exploded", "short"):
        copy(HERE / f"{key}-v0.6.9.jpg", f"media/{key}-v0.6.9.jpg")
    for key in ("thermal-v0.6.9.svg", "pcb.png"):
        copy(HERE.parent / "images" / key, "media/" + key)
    for src in sorted((ROOT / "hardware/lceda/release").glob("*")):
        if src.is_file() and not src.name.startswith("."):
            copy(src, "electronics/release/" + src.name)
    for name in ("LightRing-v0.6.2-D-Schematic.pdf", "changes-D.csv"):
        copy(ROOT/"hardware/lceda/verification"/name, "electronics/" + name)
    for f in ("bom.csv", "placements.csv"):
        copy(E/f, "electronics/" + f)
    for f in ("budget.json", "smt-prices.json", "five.csv", "evidence/pcb.png", "evidence/R3.png",
              "evidence/setup.png", "evidence/R3-CT.png", "terms.json",
              "LightRing-v0.6.2-D-cost-5.xlsx", "LightRing-v0.6.2-D-cost-5.pdf"):
        copy(P/f, "electronics/pricing/" + f)
    copy(M / "preview/assembly.html", "v0.6.9/index.html")
    gauge = (M/"gauges.html").read_text(encoding="utf-8")
    gauge = gauge.replace('href="index.html">本版首页', 'href="../#structure">本版首页')
    gauge = gauge.replace('href="mechanical.md"', 'href="'+GH+M.relative_to(ROOT).as_posix()+'/mechanical.md"')
    put("v0.6.9/gauges.html", gauge)
    for f in [M/"output/stl/baffle.stl", *sorted((M/"output/adjust").glob("*.stl"))]:
        copy(f, "v0.6.9/"+f.relative_to(M).as_posix())
    for f in ("print.txt", "output/fit.json", "BOM.csv", "acceptance.csv", "inspection.pdf",
              "production/five.csv", "production/quote.csv", "production/trial.csv", "production/quotes.json",
              "output/edge-layout.svg", "output/edge-measure.csv", "output/edge-dose.csv", "output/walls.csv"):
        copy(M / f, "v0.6.9/" + f)
    for f in sorted((M / "production/evidence").glob("*.png")):
        copy(f, "v0.6.9/production/evidence/" + f.name)
    for f in (O / "bench.html", *sorted((O / "data").glob("*.csv")), *sorted((O / "images").glob("*.png"))):
        copy(f, "v0.6.9/optics/" + f.relative_to(O).as_posix())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for f in sorted(O.rglob("*")):
            if f.is_file() and not any(p.startswith((".", "__")) for p in f.relative_to(O).parts):
                entry = zipfile.ZipInfo("optics/"+f.relative_to(O).as_posix(), (2026,12,29,0,0,0))
                z.writestr(entry, f.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        for relative in ("print.txt", "output/walls.csv", "output/checks.json", "assembly-D.json"):
            entry = zipfile.ZipInfo(relative,(2026,12,29,0,0,0))
            z.writestr(entry,(M/relative).read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    put("files/LightRing-v0.6.9-Optics.zip",buf.getvalue())
    chosen = {"LightRing-v0.6.9-" + postfix for postfix in (
        "STEP.zip", "SLA.zip", "Fitting.zip", "inspection.pdf")}
    seen = set()
    for row in (kits / "SHA256SUMS").read_text().splitlines():
        checksum, name = row.split(maxsplit=1)
        if name not in chosen:
            continue
        if name in seen or checksum != sha256((kits / name).read_bytes()).hexdigest():
            raise ValueError("Duplicate or incorrect delivery " + name)
        seen.add(name)
        if name.endswith(".pdf"):
            assert (kits/name).read_bytes() == (M/"inspection.pdf").read_bytes()
        else:
            copy(kits / name, "files/" + name)
    if seen != chosen:
        raise ValueError(f"Missing delivery {chosen-seen}")
    web = (T / "index.html").read_text(encoding="utf-8")
    web = web.replace("../../enclosure/product/v0.6.9/preview/assembly.html", "../../v0.6.9/")
    for item in ("README.md", "results.md"):
        web = web.replace('href="'+item+'"', 'href="'+GH+T.relative_to(ROOT).as_posix()+'/'+item+'"')
    assert "S.prior" not in web and "旧策略" not in web
    put("thermal/v0.6.9/index.html", web)
    for f in ("summary.csv", "resolution.csv", "histories.zip", "audit.json"):
        copy(T / "reference" / f, "thermal/v0.6.9/reference/" + f)
    put("checksums-v0.6.9.txt", "".join(
        f"{sha256(f.read_bytes()).hexdigest()}  {f.relative_to(out).as_posix()}\n" for f in sorted(files)))
    print(len(files), "files, max", max(f.stat().st_size for f in files), "bytes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out",type=Path)
    ap.add_argument("kits",type=Path,help="Directory containing release.py's three ZIPs and inspection PDF with SHA256SUMS")
    a = ap.parse_args()
    if not __debug__:
        raise SystemExit('Run without -O for input checks.')
    if ROOT.resolve() in (a.out.resolve(), *a.out.resolve().parents):
        raise SystemExit("The Pages directory must be outside the source tree.")
    render_pages(a.out,a.kits)
