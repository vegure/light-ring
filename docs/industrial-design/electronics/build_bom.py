#!/usr/bin/env python3
"""从 v0.6.6 标签内的 hardware/lceda 复现 v0.6.2 主板物料表。仅使用 Python 3 标准库。"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

BASE = "https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/"
MANIFEST = "2d24d9855560fa116918c1a4367a19014de3e7b0612e467f4b3872162ccdc053"
DNP = "C5 C25 C30 C31 D2 Q4 R5 U10 U11".split()
ESP = "https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf"
ADI = "https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf#page=33"
SPEAKER = "https://www.sameskydevices.com/product/resource/cms-160903-18sp-x8.pdf#page=2"
NTC = {
    "104NT-4-R025H42G": "https://www.semitec-global.com/uploads/2022/01/P18-NT-Thermistor.pdf",
    "103AT-2": "https://www.semitec-global.com/uploads/2022/01/P12-13-AT-Thermistor.pdf",
}
NOTES = {
    "C6": "25 V X5R", "C18": "35 V X5R", "C26": "50 V X7R 软端头，逐批核卷标和目录号，缺证暂停",
    "D1": "VBUS 瞬态抑制", "D3": "CC 防静电", "D101": "RGB 灯珠，V 标记指一脚",
    "J1": "USB-C，按 Ref 复核，四个壳脚另查补焊",
    "Q1": "电池低端保护双管", "Q2": "灯环高边开关", "Q3": "开关和充电许可",
    "R3": "输入限流设定", "R4": "充电电流设定", "R15": "灯环直供，必须装",
    "R36": "USB 数据串阻", "RT1": "板温 NTC，100 kΩ", "SW1": "中心按键",
    "U1": "USB 数据保护", "U2": "线性充电与电源路径，顶部贴 RT2",
    "U3": "单节锂电保护", "U4": "3.3 V 稳压", "U5": "灯带数据电平转换",
    "U6": "主控模组，外接天线座", "U7": "底部进音，保护声孔",
    "U8": "六轴惯性传感器", "U9": "三轴磁力计，确认阶梯钢网",
    "U13": "电芯温度窗口", "U14": "监控 3.3 V，确认尾码和脚序",
    "U15": "板载功放，默认装配，扬声器另选",
}


def require(test, note):
    if not test:
        raise ValueError(note)


def files(base):
    """锁定发布输入，不读取查价工作簿或原始 EDA 全量 BOM。"""
    manifest = (base / "verification/SHA256SUMS").read_text(encoding="utf-8")
    require(hashlib.sha256(manifest.encode()).hexdigest() == MANIFEST, "请使用 v0.6.6 标签的发布清单")
    sums = {path: digest for digest, path in (row.split(None, 1) for row in manifest.splitlines())}

    def read(name):
        data = (base / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == sums["hardware/lceda/" + name], "发布文件有变动 " + name)
        return data

    return read


def table(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def sheet(data, fields):
    # 此版发布文件使用单表、内联文字和数字，无公式。
    with ZipFile(io.BytesIO(data)) as z:
        tree = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = [["".join(c.itertext()) for c in row] for row in tree.find("{*}sheetData")]
    require(rows[0] == fields and all(len(r) == len(fields) for r in rows), "表头或列数错误")
    return rows[1:]


def pcb(data):
    attrs, comps = defaultdict(dict), {}
    active = False
    for chunk in data.decode("utf-8-sig").split("|\n"):
        if not chunk:
            continue
        head, raw = chunk.split("||", 1)
        if not raw:
            continue
        h = json.loads(head)
        if h["type"] == "DOCHEAD":
            active = json.loads(raw)["docType"] == "PCB"
        elif active and h["type"] == "COMPONENT":
            comps[h["id"]] = json.loads(raw)
        elif active and h["type"] == "ATTR":
            a = json.loads(raw)
            attrs[a["parentId"]][a["key"]] = a["value"]
    board = {attrs[k]["Designator"]: (attrs[k], comp) for k, comp in comps.items()}
    require(len(board) == len(comps) == 290, "PCB 位号数量不符")
    require({r for r, (a, _) in board.items() if a.get("DNP") == "yes"} == set(DNP), "空贴位变动")
    return {r: item for r, item in board.items() if item[0]["Add into BOM"] == "yes"}


def verify_gerber(read, paste):
    with ZipFile(io.BytesIO(read("release/LightRing-v0.6.2-Gerber.zip"))) as g, \
         ZipFile(io.BytesIO(read("release/LightRing-v0.6.2-Stencil.zip"))) as s:
        require((len(g.namelist()), len(s.namelist())) == (13, 3), "文件集合异常")
        for f in s.namelist():
            require(g.read(f) == s.read(f), f)
        for side, suffix in (("Top", "GTP"), ("Bottom", "GBP")):
            layer = g.read(f"Gerber_{side}PasteMaskLayer.{suffix}")
            require(layer.count(b"D03*") + layer.count(b"G36*") == paste[side], side + " 膏窗数量")
        pth, npth = [g.read(f"Drill_{kind}_Through.DRL") for kind in ("PTH", "NPTH")]
        require((pth.count(b"\nX"), pth.count(b"G85"), npth.count(b"\nX")) == (647, 4, 7), "钻孔变动")


def short(refs):
    """仅在相邻编号逐个存在时压缩位号。"""
    runs = []
    for ref in refs:
        prefix, n = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
        if runs and runs[-1][0] == prefix and runs[-1][2] + 1 == int(n):
            runs[-1][2] += 1
        else:
            runs.append([prefix, int(n), int(n)])
    return "、".join(p + str(i) + ("–" + p + str(j) if i != j else "") for p, i, j in runs)


def build(base):
    read = files(base)
    fitted = pcb(read("LightRing-v0.6.2/pcb/light-ring.epcb2"))
    bom = sheet(read("release/Main_BOM.xlsx"), ["Comment", "Designator", "Footprint", "编号"])
    cpl = sheet(read("release/Main_CPL.xlsx"), ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    source = table(read("verification/sourcing.csv"))
    positions = table(read("verification/placements.csv"))
    mpns = {r["LCSC"]: r for r in source}
    sites = {r["Reference"]: r for r in positions}
    require(len(bom) == len(source) == len(mpns) == len(set(r[0] for r in bom)) == 48, "物料归并异常")
    require(len(cpl) == len(positions) == len(sites) == len(fitted) == 250, "实装数量不符")
    require(set(fitted) == set(sites) == {r[0] for r in cpl}, "实装位号不符")
    parts, details = [], []
    sides, paste = Counter(), Counter()
    seen = set()
    coords = {ref: (x, y, face, rot) for ref, x, y, face, rot in cpl}
    for mpn, text, package, code in bom:
        m, refs = mpns[code], text.split(",")
        n = len(refs)
        require(m["MPN"] == mpn and m["Package"] == package and m["Designator"].split(",") == refs, code)
        require((int(m["Qty_per_board"]), int(m["Net_5"])) == (n, 5*n), code)
        supplier = m["Source"]
        require(supplier == "https://www.jlc-smt.com/lcsc/search?q=" + code, code)
        link = f"https://www.lcsc.com/product-detail/{code}.html"
        top = 0
        values = set()
        for ref in refs:
            require(ref not in seen and ref not in DNP, ref)
            seen.add(ref)
            a, comp = fitted[ref]
            r = sites[ref]
            x, y, side, rotation = coords[ref]
            require(a["Manufacturer Part"] == r["MPN"] == mpn and a["LCSC"] == r["LCSC"] == code, ref)
            require(a["Manufacturer"] == m["Manufacturer"] and r["Package"] == package, ref)
            require(a.get("TDK Catalog", "") == m["TDK_Catalog"], ref)
            require(r["Side"] == side == {1: "Top", 2: "Bottom"}[comp["layerId"]], ref)
            require(all(abs(float(left) - float(right)) < 1e-7 for left, right in [
                (x, r["X_mm"]), (y, r["Y_mm"]), (rotation, r["Rotation_deg"]),
                (x, comp["x"]*.0254), (y, comp["y"]*.0254)]), ref + " 坐标")
            require(abs((comp["angle"] - float(rotation) + 180) % 360 - 180) < 1e-7, ref + " 转角")
            top += side == "Top"
            values.add(a["Value"])
            sides[side] += 1
            paste[side] += int(r["Paste_windows"])
            details.append([ref, a["Value"], m["Manufacturer"], mpn, code, link, supplier, package,
                            side, x, y, rotation, r["Paste_windows"], 1, 5, m["TDK_Catalog"]])
        # The same order code can have a short and an expanded schematic label.
        value = max(values, key=len) if refs[0][0] in "RC" and refs[0] != "RT1" else ""
        if value:
            require(all(value.startswith(x) for x in values), "同料出现不同标值 " + code)
        note = NOTES.get(refs[0], "")
        if value:
            value = value.replace("uF", " µF").replace("nF", " nF").replace("/25V", " · 25 V")
            if refs[0][0] == "R":
                value = re.sub(r"(\d)([kMR]?)(?= |$|/)", lambda x: x[1]+" "+x[2].replace("R","")+"Ω", value)
        note = " · ".join(x for x in [value, note] if x)
        parts.append(["SMT", text, m["Manufacturer"], mpn, code, link, supplier, package, n, 5*n,
                      "件", top, n-top, m["TDK_Catalog"], note])
    require(seen == set(fitted) and sides == {"Top": 153, "Bottom": 97}, "贴片表不匹配")
    require(paste == {"Top": 460, "Bottom": 362}, "锡膏汇总异常")
    verify_gerber(read, paste)

    def extra(category, ref, brand, item, n, unit, desc, link):
        parts.append([category, ref, brand, item, "", "", link, "", n, n*5, unit, "", "", "", desc])

    extra("裸板", "PCB", "", "Light Ring v0.6.2", 1, "片", "Ø74 mm 四层 1.6 mm，另传工艺确认单",
          BASE+"release/LightRing-v0.6.2-Gerber.zip")
    manual = table(read("release/Manual_NTC.csv"))
    for r in manual:
        require(int(r["每套数量"]) == 1 and int(r["5套净数量"]) == 5, r["型号"])
        extra("手装", r["安装位置"].replace("U2顶面", "U2 顶面").replace("芯 窗口", "芯窗口")+" · "+r["接线端"], r["厂家"], r["型号"], 1, "只",
              r["25°C阻值"]+" · B25/85 "+r["B25/85"], NTC[r["型号"]])
    require(Counter(r["型号"] for r in manual) == {"104NT-4-R025H42G": 2, "103AT-2": 1}, "探头清单变动")
    extra("自备", "RT2", "", "绝缘套管", 2, "段", "两线分套，成形后单线外径 ≤0.35 mm", BASE+"assembly/rt2.md")
    extra("自备", "RT2", "", "柔性绝缘支点", 4, "个", "另备电子级绝缘导热胶和绝缘固定胶，按工艺用量", BASE+"assembly/rt2.md")
    extra("自备", "J2/J3 · J4/J5 · J13/J14", "", "电池侧线束", 1, "组", "电源两线加两对独立探头线，计入随件引线", BASE+"assembly/charge.md")
    extra("待定", "J2/J3", "", "单节带保护板电池", 1, "只", "603450 仅为参考。先用模拟器，电气配合未放行", BASE+"assembly/charge.md")
    extra("无线功能", "U6 天线座", "", "外接天线及馈线", 1, "套", "启用射频时需要，核对接口和净空", ESP)
    extra("扬声器选配", "J15/J16", "Same Sky", "CMS-160903-18SP-X8", 1, "只", "外形参考，未确认电感，普通版不装", SPEAKER)
    extra("扬声器选配", "J15/J16", "", "双线与绝缘固定材料", 1, "组", "另验密封与声路，两输出均不得接地", ADI)
    return parts, details


def markdown(parts):
    smt = [r for r in parts if r[0] == "SMT"]
    lines = [
        "# 主板物料总表 · v0.6.2", "",
        "[返回电路与制造](README.md) · [总表 CSV](bom.csv) · [逐位号 CSV](placements.csv) · "
        "[生产 BOM]("+BASE+"release/Main_BOM.xlsx) · [贴片坐标]("+BASE+"release/Main_CPL.xlsx)", "",
        "每套用 **1 块裸板、250 件贴片和 3 只后焊探头**。五套净用 5 块板、1,250 件贴片和 15 只探头。"
        "另备线束、绝缘材料等。数量未加损耗、料带和起订量，价格及可用库存需重新确认。", "",
        "**工厂贴片请使用原始两张 XLSX。** 本页和两个 CSV 供核料。C 号链接到 LCSC，旁边的「贴片」进入嘉立创 SMT 查料。"
        "后焊探头按原厂完整型号采购，发布表未指定立创编号。", "",
        "## 裸板、手装与另备", "",
        "| 类别 | 部位 | 物料与资料 | 一套 | 五套 | 说明 |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    for row in parts:
        group, ref, brand, model, _, _, url, _, n, total, unit, _, _, _, note = row
        if group != "SMT":
            lines.append(f"| {group} | {ref} | [{(brand+' '+model).strip()}]({url}) | {n} {unit} | {total} {unit} | {note} |")
    lines += [
        "", "两只 104NT 用在不同位置，电芯温度窗口和 RT2 各一只。另有一只 103AT 给 U2 的 TS。"
        "三只探头各用两根独立绝缘线。RT1 已贴在板上。电池、天线、扬声器的数字按配置需要列出，不能作为具体电芯或负载已获批准的依据。", "",
        "## 双面贴片", "",
        "按制造商、完整型号和立创编号合并，合计 **48 种，正面 153 位，背面 97 位**。正 / 背为每板件数。"
        "位号的连续段包含两端，逐位号 CSV 保留各自的数值、板面、坐标、角度和膏窗数。", "",
        "**C26、C27 先核批次。** [TDK 验料说明]("+BASE+"verification/tdk.md)列出的商城附件是普通系列。"
        "须同时核对软端头目录号和实际卷标，缺一暂停贴装。", "",
        "| 立创编号 | 制造商与订货型号 | 封装 | 位号 | 正 / 背 | 一套 | 五套 | 规格或用途 |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | --- |"
    ]
    for _, refs, brand, model, code, link, supplier, fp, n, total, _, top, bot, catalog, note in smt:
        extra = "<br>目录号 "+catalog if catalog else ""
        lines.append(f"| [{code}]({link})<br>[贴片]({supplier}) | {brand}<br>{model}{extra} | {fp} | "
                     f"{short(refs.split(','))} | {top} / {bot} | {n} | {total} | {note} |")
    lines += ["", "## 不上机的位置", "",
              "- 空贴 9 位为 "+"、".join(DNP)+"。保留 R15 直供，R5 不装。",
              "- 31 处焊盘和孔位为 J2–J16、TP1–TP12 和 H1–H4。J6、J7 已分配给 RT2。"
              "J12 第 5–8 脚与板载功放共用，不接旧功放板。",
              "- [复算脚本](build_bom.py)只读 v0.6.6 标签下的主板工程和发布文件。"
              "[复核方法](README.md#复核物料表)列出了输入与适用范围。", ""]
    return "\n".join(lines).encode()


def as_csv(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header.split())
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="v0.6.6 标签的 hardware/lceda 路径")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--check", action="store_true", help="只核对已生成的三个表，不写文件")
    args = parser.parse_args()
    parts, sites = build(args.source)
    files_out = {
        "bom.md": markdown(parts),
        "bom.csv": as_csv("类别 位号或部位 制造商 型号或物料 立创编号 LCSC链接 嘉立创SMT或资料链接 封装 一套净量 五套净量 单位 正面位数 背面位数 TDK目录号 说明", parts),
        "placements.csv": as_csv("位号 EDA标值 制造商 完整型号 立创编号 LCSC链接 嘉立创SMT链接 封装 面别 X_mm Y_mm 转角_deg 锡膏开口 一套净量 五套净量 TDK目录号", sites),
    }
    for name, data in files_out.items():
        path = args.out / name
        if args.check:
            require(path.read_bytes() == data, "生成结果不一致 " + name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print("核对完成。48 种贴片共 250 位，正 153 背 97，独立后焊探头 3 只。")


if __name__ == "__main__":
    main()
