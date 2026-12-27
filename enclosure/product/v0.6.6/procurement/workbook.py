"""Build the editable five-unit mechanical purchase list. Recalculate with an office engine before release."""

from pathlib import Path
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.comments import Comment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.page import PageMargins
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.workbook.properties import CalcProperties

HERE = Path(__file__).resolve().parent
data = json.loads((HERE / "catalog.json").read_text())
byid = {r["id"]: r for r in data["sources"]}
links = {k: v["link"] for k, v in byid.items()}
wb = Workbook()
wb.remove(wb.active)
wb.properties.creator = "Light Ring"
wb.properties.title = "Light Ring v0.6.6 | 5 套机械采购与试装"
wb.properties.description = "2026-12-27 公开商品核查。空白为待询，非零报价。"
wb.calculation = CalcProperties(calcMode="auto", fullCalcOnLoad=True)
ink = "173649"
strong = "123343"
teal = "076A63"
sea = "E0F2EA"
slate = "4E6677"
blue = "1357B3"
sky = "E8F2FF"
gold = "8B5118"
cream = "FFF3D9"
line = "D3E4E7"
textblack = "152635"
white = "FFFFFF"
pale = "F1F6F8"
coral = "973B2C"
peach = "FCE9E4"
money = '"¥"#,##0.00;[Red]("¥"#,##0.00);"¥"0.00'
penny = '"¥"0.00##'
dec = "0.00"
pc = "0%"
pc1 = "0.0%"
num = "#,##0"
SOURCE = "结构 v0.6.6。见 README.md、fit.md 及四孔选配 measure.html。"
AS = "本表所用备料假设，可按试装损耗调整。"


def fill(c):
    return PatternFill("solid", fgColor=c)


def sh(name, widths, rows, freeze="A7", color=teal, orientation="landscape", size="A4"):
    w = wb.create_sheet(name)
    w.sheet_view.showGridLines = False
    w.sheet_view.zoomScale = 87
    w.freeze_panes = freeze
    w.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    w.sheet_properties.tabColor = color
    w.page_setup.orientation = orientation
    w.page_setup.paperSize = w.PAPERSIZE_A4 if size == "A4" else w.PAPERSIZE_A3
    w.page_setup.fitToWidth = 1
    w.page_setup.fitToHeight = 1
    w.page_margins = PageMargins(left=0.25, right=0.25, top=0.3, bottom=0.42, header=0.15, footer=0.2)
    w.print_options.horizontalCentered = True
    w.oddFooter.left.text = "Light Ring   /   ME v0.6.6      •      2026-12-27"
    w.oddFooter.right.text = "&P / &N"
    for letter, width in enumerate(widths, 1):
        w.column_dimensions[col(letter)].width = width
    w.print_area = "A1:" + col(len(widths)) + str(rows)
    for i in range(1, rows + 1):
        w.row_dimensions[i].height = 18
    return w


def put(
    w, row, c, x=None, bg=white, fg=ink, bold=False, size=10, al="left", fmt=None, comment=None, href=None
):
    ce = w.cell(row, c)
    ce.value = x
    if href:
        ce.hyperlink = href
    ce.fill = fill(bg)
    ce.font = Font(name="Arial", size=size, color=fg, bold=bold, u="single" if href else None)
    ce.alignment = Alignment(
        horizontal=al, vertical="center", wrap_text=True, indent=(1 if al == "left" else 0)
    )
    ce.border = Border(bottom=Side(style="hair", color=line)) if bg != ink and bg != teal else Border()
    if fmt:
        ce.number_format = fmt
    if comment or href:
        ce.comment = Comment((comment + "\n" if comment else "") + (href or ""), "Light Ring")
        ce.comment.width = 350
        ce.comment.height = 95
    return ce


def span(w, r, c, e, x, bg=pale, fg=ink, b=False, sz=10, al="left", fmt=None, comment=None, href=None):
    if e > c:
        w.merge_cells(start_row=r, start_column=c, end_row=r, end_column=e)
    return put(w, r, c, x, bg, fg, b, sz, al, fmt, comment, href)


def stripe(w, r, n, x, h=26, bg=ink, fg=white, b=True, s=11):
    w.row_dimensions[r].height = h
    return span(w, r, 1, n, x, bg, fg, b, s)


def top(w, n, x, y):
    stripe(w, 1, n, "LIGHT RING    /    ME v0.6.6       " + x, 36, ink, white, True, 16)
    stripe(w, 2, n, y, 28, pale, slate, False, 10)


def table(w, r, names, h=27):
    for i, t in enumerate(names, 1):
        put(w, r, i, t, teal, white, True, 10, "center")
    w.row_dimensions[r].height = h


def val(w, cells, kind="decimal", minv=0, maxv=9999999, nullable=True):
    dv = DataValidation(
        type=kind, operator="between", formula1=str(minv), formula2=str(maxv), allow_blank=nullable
    )
    dv.showErrorMessage = True
    dv.errorTitle = "请检查输入"
    dv.error = "请填写允许范围内的数值。"
    w.add_data_validation(dv)
    for a in cells.split():
        dv.add(a)


def link(w, r, c, code, label=None):
    return put(w, r, c, label or code, sky, blue, True, 10, "center", href=links[code])


def inputc(w, r, c, x, fmt, source):
    return put(w, r, c, x, sky, blue, True, 11, "center", fmt, source)


def group(w, r, start, end, caption, c, x, fmt, cm):
    span(w, r, start, end, caption, pale, ink, True, 10, "center")
    inputc(w, r, c, x, fmt, cm)


def real(w, r, c, formula, fmt, bg=pale):
    return put(w, r, c, formula, bg, textblack, True, 11, "center", fmt)


w = sh("打样预算", [9, 16, 36, 8, 8, 8, 9, 11, 10, 9, 11, 12, 13], 25, "C7")
top(
    w,
    13,
    "01   五套打样  /  结构件采购",
    "人民币，尺寸单位 mm。蓝色数字可改，带下划线的编号打开商品。含余量、按起订及包装取整，不含 PCBA、电池、打印、工具和运费。",
)
stripe(
    w,
    3,
    13,
    "默认通风版  ·  一套四个紧固点、四片软垫、一根导音管、四张封贴和四只脚。已核对商品规格的部分仍须收货抽验。",
    23,
    sea,
    teal,
    True,
    10,
)
put(w, 4, 1, "套数", ink, white, True, 10, "center")
inputc(w, 4, 2, data["units"], num, "本次打样数量")
span(w, 4, 3, 4, "七项试购参考（元）", teal, white, True, 11)
span(w, 4, 5, 6, '=IF(COUNT(L7:L13)=7,SUM(L7:L13),"待补价")', sea, teal, True, 13, "center", money)
span(w, 4, 7, 9, "按套分摊（含余料）", teal, white, True, 11)
span(w, 4, 10, 11, '=IF(AND(ISNUMBER(E4),B4>0),E4/B4,"待核")', sea, teal, True, 13, "center", money)
span(w, 4, 12, 13, "仅作备料预算", cream, gold, True, 10, "center")
w.row_dimensions[4].height = 35
stripe(
    w,
    5,
    13,
    "“出件”是每个购买单位折合的可用数量。张、卷、包按下方裁切假设换算。软垫、封贴、脚垫暂按试料金额预留。",
    23,
    pale,
    slate,
    False,
    10,
)
table(
    w,
    6,
    [
        "来源",
        "零件",
        "型号与规格",
        "每套",
        "净需",
        "另备",
        "出件",
        "起订",
        "采购量",
        "单位",
        "单价",
        "小计",
        "核对状态",
    ],
)
for r, (code, item, spec, unit, qty, spare, yield_, minimum, price, status, note) in enumerate(
    data["items"], 7
):
    src = byid[code]
    w.row_dimensions[r].height = 39
    link(w, r, 1, code)
    put(w, r, 2, item, white, ink, True)
    put(w, r, 3, spec, pale, ink, False, 10, comment=note)
    put(w, r, 4, qty, white, ink, True, 10, "center", num, SOURCE)
    real(w, r, 5, f"=$B$4*D{r}", num)
    inputc(w, r, 6, spare, num, AS)
    inputc(w, r, 7, yield_, num, note if code in ("P1", "T1", "A1") else "按商品规格行。" + src["link"])
    inputc(w, r, 8, minimum, num, src["lot"] + "  " + src["link"])
    real(
        w,
        r,
        9,
        f'=IF(AND(G{r}>0,H{r}>0,$B$4>=1,ISNUMBER(F{r})),MAX(H{r},ROUNDUP((E{r}+F{r})/G{r},0)),"待核")',
        num,
        sea,
    )
    put(w, r, 10, unit, white, ink, True, 10, "center")
    inputc(w, r, 11, price, money, src["price"] + "。" + note + " " + src["link"])
    real(w, r, 12, f'=IF(AND(ISNUMBER(K{r}),ISNUMBER(I{r})),ROUND(I{r}*K{r},2),"待补")', money)
    put(
        w,
        r,
        13,
        status,
        sea if code in ("S3", "N1", "W5", "T1") else cream,
        teal if code in ("S3", "N1", "W5", "T1") else gold,
        True,
        10,
        "center",
    )
val(w, "B4 G7:H13", "whole", 1, 999999, False)
val(w, "F7:F13", "whole", 0, 999999, False)
val(w, "K7:K13", "decimal", 0, 999999, True)


def subtotal(r, label, formula, explain):
    span(w, r, 1, 4, label, ink, white, True, 10)
    span(w, r, 5, 6, formula, sea, teal, True, 12, "center", money)
    span(w, r, 7, 13, explain, pale, slate, False, 10)
    w.row_dimensions[r].height = 29


subtotal(
    14,
    "螺钉、螺母和绝缘硬垫",
    '=IF(COUNT(L7:L9)=3,SUM(L7:L9),"待补")',
    "25 颗螺钉与 25 只螺母含备用，垫圈按 100 个起售。",
)
subtotal(
    15,
    "紧固件、硬垫、软垫和导音管",
    '=IF(COUNT(L7:L11)=5,SUM(L7:L11),"待补")',
    "含 5 张 PU 试料。软垫仍需实测，不能按材料名称判定达标。",
)
subtotal(
    16,
    "封贴与脚垫增量",
    '=IF(COUNT(L12:L13)=2,SUM(L12:L13),"待补")',
    "脚垫暂用淘宝展示包价。1688 的整批备选另列，二者不重复计。",
)
stripe(
    w,
    17,
    13,
    "裁切与单价假设    /    点击来源编号看原商品，商品规格、实付和起订量以采购时实际选择为准。",
    25,
)
for i, note in enumerate(
    [
        "P1  每片直径 3，单面背胶，含胶厚 1.00。每张暂按可用区域至少 25 × 25、5 mm 节距出 25 粒估。首批先验反力与回弹，避免依赖未知材质。",
        "T1  10 m 每包。按 10 mm 长一段备料，试切后按合盖净高配到约 5.84。名义 5 根成品合计 29.20 mm。柔度、遮光、压缩反力和声道另验。",
        "A1  取 18 mm × 20 m 卷，按单列节距 10 mm 冲圆。A2  100 粒包为展示价情景，需核标签中的平底、直径 8 和含胶总厚 3。",
        "S4  可换用朗思明 100 颗螺钉，约 ¥9.60/包。与绝缘垫同店，需确认全牙、内六角尺寸及合并运费。不要与主选重复购买。",
        "装配采用正常长度 M2×12 螺钉。先用托具支起四颗六角螺母，锁紧后移开托具，实测穿出与膜距，最后贴膜和脚垫。",
        "本表未计五金以外的产品成本。价格为网页标注和试料预算。未确认库存、运费、税费或优惠，未联系商家、未下单。",
    ],
    18,
):
    stripe(w, i, 13, note, 25, white if i % 2 else pale, ink, False, 10)
stripe(
    w,
    24,
    13,
    "蓝色输入按本次样机预填。清空一项价格会提示待补价，调整套数后另备量保持固定，请按需调整。",
    24,
    sea,
    teal,
    True,
    10,
)
stripe(
    w,
    25,
    13,
    "来源  /  2026-12-27 公开商品与索引。后续页列出验收条件、打印数量、备选与原始链接。",
    22,
    pale,
    slate,
    False,
    9,
)

w = sh("收货与试装", [10, 18, 37, 62, 48], 16, "B5")
top(
    w,
    5,
    "02   收货与首装",
    "现场记录写在右侧。蓝色编号跳转商品。先用无电样件和同尺寸惰性电池块，装配合格后再做通电检查。",
)
stripe(w, 3, 5, "五金按白色绝缘平垫定位。软垫贴上环，支承在下架平座上，与螺钉周向错开。", 26, sea, teal)
table(w, 4, ["来源", "零件", "应选规格", "验收与试装要点", "批号、实测和结论"])
for row, (code, item, spec, unit, qty, spare, yield_, minimum, price, status, note) in enumerate(
    data["items"], 5
):
    if code == "S3":
        note = "头下 12，来料筛选 11.65–12.35。头径 3.50–3.80，高 1.50–1.80，内六角对边 1.25–1.37，确认头底平面和非磁性。"
    link(w, row, 1, code)
    for c, v in enumerate([item, spec, note], 2):
        put(w, row, c, v, white if row % 2 else pale, ink, c == 2, 10)
    put(w, row, 5, None, sky, blue, False, 10)
    w.row_dimensions[row].height = 61
stripe(w, 12, 5, "装好后复测   /   截短或打磨螺钉均不在本方案内。若实测不符，应换合格件。", 25)
for r, msg in enumerate(
    [
        "黄铜小头承力面较小，交叉拧紧到贴合。实测螺尾穿出宜 ≥0.40，判退线 0.20，扣除膜挠曲后净距 ≥0.25。检查螺纹起止倒角和 PCB 弯曲。",
        "平头直杆逐颗试配，伸入段外径 ≤4，粗套筒留在环壁之外。转不动就退出检查。四孔托具及三片塑料起盖片均为共用工装。",
        "先检查四点合盖垫隙，目标压缩 10–25%。按实际压缩量测每片反力，导音管不应顶盖。检查开关常开、暗扣和 USB 插拔。",
        "标记螺钉位置，记录初装、拆装 10 次和 30 次、静置 24 h 与温热和冷却后的变化。观察印痕、松动、翘起、串光和声孔遮挡。",
    ],
    13,
):
    stripe(w, r, 5, msg, 39, pale if r % 2 else white, ink, False, 10)

w = sh("打印与工具", [17, 24, 15, 13, 13, 16, 63], 20, "C5")
top(
    w,
    7,
    "03   打印与共用工具",
    "按五套通风版列数量。“单重”是 CAD 实体体积按密度折算的上限参考，未包含支撑、裙边和废品。实际耗材以切片结果为准。",
)
put(w, 3, 1, "密度 g/cm³", teal, white, True, 10, "center")
inputc(w, 3, 2, 1.27, "0.00", "与受力筛查一致的假设。按实际耗材修改。")
span(
    w,
    3,
    3,
    7,
    "同一笔采购只印一套工具。若沿用旧上盖或按键，请把复用数填入对应蓝格，最多不超过净需。",
    pale,
    slate,
)
w.row_dimensions[3].height = 29
table(w, 4, ["类别", "文件名", "每套 / 批", "复用数", "需打印", "单重 g", "实物和方向"])
checks = json.loads((HERE.parent / "output/checks.json").read_text())
tools = json.loads((HERE.parent / "output/aids.json").read_text())
for r, (kind, name, qty, note) in enumerate(data["printed"], 5):
    doc = checks["printed"][name] if kind == "必选" else tools["pieces"][name]
    vol = doc["stl"]["volume_mm3"]
    put(w, r, 1, kind, sea if kind == "必选" else pale, teal, True, 10, "center")
    put(w, r, 2, name, white, ink, True, 10)
    put(w, r, 3, qty, pale, ink, True, 10, "center", num, SOURCE)
    inputc(w, r, 4, 0, num, "按手中可复用件填写。")
    real(
        w,
        r,
        5,
        (f"=MAX(0,'打样预算'!$B$4*C{r}-D{r})" if kind == "必选" else f"=MAX(0,C{r}-D{r})"),
        num,
        sea,
    )
    put(w, r, 6, f"=ROUND($B$3*H{r}/1000,2)", white, textblack, False, 10, "center", "0.00")
    put(w, r, 7, note, pale, ink)
    put(
        w,
        r,
        8,
        vol,
        pale,
        ink,
        False,
        10,
        "center",
        "0.000",
        "output/checks.json 或 output/aids.json 中的 STL 体积，单位 mm³。",
    )
    w.row_dimensions[r].height = 43
w.column_dimensions["H"].hidden = True
put(w, 4, 8, "STL mm³")
val(w, "B3", "decimal", 0.1, 10, False)
val(w, "D5:D11", "whole", 0, 999999, False)
span(w, 12, 1, 4, "通风版正式件总数 / 折算合计 g", teal, white, True, 10)
real(w, 12, 5, "=SUM(E5:E9)", num, sea)
real(w, 12, 6, "=SUMPRODUCT(E5:E9,F5:F9)", "0.00", sea)
put(w, 12, 7, "不含试片和工装。不同材质密度与填充率另计。", pale)
w.row_dimensions[12].height = 34
for i, note in enumerate(
    [
        "每批先印 9 个试件，试螺母窝、两件卡扣、四孔通止样框和 5 件叠层截段。先试合再成批印。spacer.stl 只作尺寸样片，装机使用 PA66 平垫。",
        "标准下架 baffle 首印 1 件，测实物后选。四个替代件只调平座高度，down10 / down20 降低 0.10 / 0.20，up10 / up20 升高 0.10 / 0.20。",
        "选择其他底座或键帽时替换原件。rear-closed 无侧槽，rear-speaker 需另配扬声器和线束，均不进入本清单预算。",
        "工具另备直头内六角、卡尺、深度尺、低量程测力工具、直径 3 与 8 的圆冲或相应模切件、平切软管用刀具。无需螺钉切短工具。",
        "导音管按需配长。先用同材料余料测胶粘、遮光、回弹和反力。直径 3 的软垫名义压至 0.84，切片估算可能到 0.80。",
        "四颗螺钉全部起牙后再对角收紧，撤托具。实测通过后再贴封贴和脚垫。上环和上盖均应可拆。",
        "散热条件和原热模型存在差异，底板外增厚 1.40 mm，应复测温升。电池保护配合及焊后包络仍须逐项验收。",
    ],
    13,
):
    stripe(w, i, 7, note, 32, pale if i % 2 else white, ink, False, 10)
stripe(
    w,
    20,
    7,
    "打印工艺起点    /    喷嘴 0.40 mm，底座及对应试片首层 0.24，其余首层 0.20，后续 0.10。检查搭桥、扣臂与薄壁。",
    24,
    sea,
    teal,
)
w = sh("货源与备选", [10, 12, 29, 34, 28, 57, 10], 20, "C5")
top(
    w,
    7,
    "04    商品与尺寸图",
    "点击蓝字打开公开商品或原图。库存为页面快照，规格行和展示价分别记录。未登录确认订单，不保证可售数量、时效和报价。",
)
stripe(
    w, 3, 7, "主选 S3 / N1 / W5 / P1 / T1 / A1 / A2。其余均为备选或工具，不并入七项试购数。", 24, sea, teal
)
table(w, 4, ["链接", "平台", "商家或商品", "选项关键词", "价格与起售", "核查说明", "图纸"])
for r, src in enumerate(data["sources"], 5):
    bg = pale if r % 2 else white
    link(w, r, 1, src["id"])
    for c, x in enumerate(
        (src["platform"], src["shop"], src["sku"], src["price"] + " · " + src["lot"], src["note"]), 2
    ):
        put(w, r, c, x, bg, ink, False, 10)
    if src["drawing"]:
        put(w, r, 7, "尺寸图", sky, blue, True, 10, "center", href=src["drawing"])
    else:
        put(w, r, 7, "—", bg, slate, False, 10, "center")
    w.row_dimensions[r].height = 46
stripe(
    w,
    19,
    7,
    "资料日期 2026-12-27。W5 按公开分销档 100 个起，原表标称内径 2.5。P1 的厚度、面积和实压载荷为来料待核。",
    24,
    cream,
    gold,
)
stripe(w, 20, 7, "备选 A4 按 500 个起售。若替换 A2，按整批核价，无须同时买两家。", 24, pale, slate)
for page in wb:
    for row in page:
        for cell in row:
            if cell.data_type == "f":
                assert not any(err in cell.value for err in ("#REF!", "#VALUE!", "#N/A"))
wb.save(HERE / "LightRing-v0.6.6-purchase.xlsx")
