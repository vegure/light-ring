#!/usr/bin/env python3
"""用仓库内的 hardware/lceda 复现 v0.6.10 主板装配 D 的物料表。只用标准库。"""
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

BASE = "../../../hardware/lceda/"
# Pin the actual production inputs, independent of changes to explanatory notes.
RELEASE_INPUTS = {
    "LightRing-v0.6.10/pcb/light-ring.epcb2": "230203f6ca36705b4dbce3e68bf64fc52d0228398c0307a8bf753cfd9d35a80e",
    "release/LightRing-v0.6.10-Gerber.zip": "37122906233a874b5591eb072dd4eff2d49d4fad18ce4c4244d4e08afc412b13",
    "release/LightRing-v0.6.10-Stencil.zip": "57082bc9396070c0ea12c143e1eafc538e2622d72946087cf21306731dedc736",
    "release/LightRing-v0.6.10-BOM.xlsx": "cbfe25cb98553f36882ee464a7962803824bb92fa69cfe672f17374721fa4483",
    "release/LightRing-v0.6.10-CPL.xlsx": "795347f9f8afd462f8069516a0525cdbf26fcd8e13eb1c9caaff87f641973f83",
    "release/LightRing-v0.6.10-Manual_NTC.csv": "6366d18f8ec9c3a4a178759f2b6087ce9d1f53b8623685b59ba83fe49782490d",
    "verification/placements.csv": "b98cf56e65bdee15753403714c112cfbb0ba65b0180a8ded4847c18af467941e",
    "verification/sourcing.csv": "ed80cfe7899e31ee4e9f15ec4d12cd0fa03ec1da21f9a1d2c0697e804fbc0bc1",
}
DNP = "C5 C25 C30 C31 D2 Q4 R5 U10 U11".split()
# Pin the affected groups separately. In particular, R24 and R25 must change together.
ASSEMBLY_D = {
    "C7468291": ("FRP0402F1003TS", "100k", "R6 R7 R8 R9 R12 R14 R19 R25 R26 R29 R30 R38 R39 R40 R41 R47 R51"),
    "C7468283": ("FRP0402F1000TS", "100", "R10 R20 R31 R32 R33 R34 R35"),
    "C7468310": ("FRP0402F1001TS", "1k", "R11"),
    "C7468294": ("FRP0402F1002TS", "10k", "R13 R21 R28 R44 R53"),
    "C56267418": ("FRP0402F1503TS", "150k", "R42"),
    "C2076822": ("ERJ2RKF2493X", "249k", "R24 R27"),
}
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
    "R3": "输入限流，客供松下原型号连续剪带", "R4": "充电电流设定", "R15": "灯环直供，必须装",
    "R6": "含 R25 电池分压下臂、CC 采样与充电使能", "R10": "含保护电源滤波与 LED 数据串阻",
    "R11": "U3 保护检测", "R13": "含 RT2 采样与电芯温窗",
    "R24": "R24 电池分压上臂，R27 板温上拉", "R42": "与 RT1 并联",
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
    sums = {path: digest for digest, path in (row.split(None, 1) for row in manifest.splitlines())}
    require(len(sums) == len(manifest.splitlines()), "发布清单路径重复")

    def read(name):
        data = (base / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(digest == RELEASE_INPUTS[name], "装配 D 生产输入有变动 " + name)
        require(digest == sums["hardware/lceda/" + name], "发布清单与生产文件不符 " + name)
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
    with ZipFile(io.BytesIO(read("release/LightRing-v0.6.10-Gerber.zip"))) as g, \
         ZipFile(io.BytesIO(read("release/LightRing-v0.6.10-Stencil.zip"))) as s:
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
    fitted = pcb(read("LightRing-v0.6.10/pcb/light-ring.epcb2"))
    bom = sheet(read("release/LightRing-v0.6.10-BOM.xlsx"), ["Comment", "Designator", "Footprint", "编号"])
    cpl = sheet(read("release/LightRing-v0.6.10-CPL.xlsx"), ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    source = table(read("verification/sourcing.csv"))
    positions = table(read("verification/placements.csv"))
    mpns = {r["LCSC"]: r for r in source}
    sites = {r["Reference"]: r for r in positions}
    require(len(bom) == len(source) == len(mpns) == len(set(r[0] for r in bom)) == 46, "物料归并异常")
    require({r[3] for r in bom} == set(mpns), "工程与供料表的立创编号不符")
    for code, (model, value, refs) in ASSEMBLY_D.items():
        m = mpns[code]
        require(m["MPN"] == model and m["Package"] == "0402" and
                set(m["Designator"].split(",")) == set(refs.split()), "装配 D 料组不符 " + code)
        for ref in refs.split():
            a = fitted[ref][0]
            require(a["Value"] in (value, value + " 1%") and a["LCSC"] == code, "装配 D 标值不符 " + ref)
    require(mpns["C543790"]["MPN"] == "ERJU2RD1201X" and
            mpns["C543790"]["Designator"] == "R3", "R3 必须是指定的输入限流电阻")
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
        if code in ASSEMBLY_D:
            # Expanded tolerance for procurement only. placements.csv keeps the literal EDA label.
            value = ASSEMBLY_D[code][1] + " ±1%"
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

    extra("裸板", "PCB", "", "Light Ring v0.6.10 · 装配 D", 1, "片", "Ø74 mm 四层 1.6 mm，3313 叠层、沉金 1 µin，阻抗管控选「无要求」",
          BASE+"release/LightRing-v0.6.10-Gerber.zip")
    manual = table(read("release/LightRing-v0.6.10-Manual_NTC.csv"))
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
        "# Light Ring v0.6.10 · 主板物料总表", "",
        "[返回电路与制造](README.md) · [总表 CSV](bom.csv) · [逐位号 CSV](placements.csv) · "
        "[生产 BOM]("+BASE+"release/LightRing-v0.6.10-BOM.xlsx) · [贴片坐标]("+BASE+"release/LightRing-v0.6.10-CPL.xlsx)", "",
        "每套用 **1 块裸板、250 件贴片和 3 只后焊探头**。五套净用 5 块板、1,250 件贴片和 15 只探头。"
        "另备线束、绝缘材料等。数量未加损耗、料带和起订量。见[五套用量与价格](pricing/README.md)。", "",
        "**按 v0.6.10 同版清单配料。** 核对背面版本丝印。R24 用 249 kΩ（C2076822），R25 用 100 kΩ（C7468291），"
        "两颗一起核对。R3 仍为松下原型号，五套按 [50 颗连续剪带客供](pricing/evidence/R3-CT.png)估价，入库后再上机。", "",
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
        "按制造商、完整型号和立创编号合并，合计 **46 种，正面 153 位，背面 97 位**。正 / 背为每板件数。"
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
              "- [复算脚本](build_bom.py)只读 v0.6.10 主板工程和发布文件。"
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
    parser.add_argument("source", type=Path, help="本仓库的 hardware/lceda 路径")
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
    print("装配 D 核对完成。46 种贴片共 250 位，正 153 背 97，独立后焊探头 3 只。")


if __name__ == "__main__":
    main()
