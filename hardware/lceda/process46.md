# 从嘉立创 EDA 专业版导出 Light Ring v0.6.10 生产表

适用于 v0.6.10 四层板的方案 D，同一位置、网络、叠层与钢网几何。保留 250 个机贴位置，合并为 46 种。脚本只在本地工作，不启动编辑器，不访问网络或下单。输出到新文件夹，完成后仍须独立检查并配套发送工艺确认单。

## 重建步骤

在已保存的同一份工程中重新导出四个原生文件。保留默认负 Y、mm 和原点，底面不镜像。两张 BOM 选择按 Designator 分组，每个位号一行。列出 Quantity、Designator、Name、Value、Footprint、Manufacturer、Manufacturer Part、实例自定义 LCSC、Add into BOM 与 Convert to PCB，保留专业版英文列名。默认的合并 BOM 不能替代逐件表。

| 原生导出 | 检查内容 |
|---|---|
| PCB BOM | 250 个实装位置，每行数量为 1。 |
| 原理图 BOM | 251 件，保留另装 RT2。不得把 RT2 增加到 PCB。 |
| 全量贴片坐标 | 290 行，保留 Designator、Footprint、Layer、Rotation、Ref X/Y、Mid X/Y、Pins、SMD、Comment、Value 和非 SMD 行。 |
| 全量 Gerber ZIP | 顶底锡膏包含尚未剔除的不装器件，共 855 个开口。保留双面阻焊、丝印、四层铜、板框和两份有效钻孔。 |

在仓库根目录使用 Python 3.10 或以上与 openpyxl 3.1。把示例中的文件名换成本次导出的实际文件名。原生表支持 XLSX 和 CSV。

```sh
python3 hardware/lceda/process46.py \
  --pcb-bom export/pcb-bom.xlsx \
  --sch-bom export/sch-bom.xlsx \
  --cpl export/all-cpl.xlsx \
  --raw-gerber export/all-gerber.zip \
  --out export/checked-D
```

默认从脚本旁的 `LightRing-v0.6.10`、`check_v0610.py`、`baseline`、`verification` 和 `release` 核对。可用 `--project` 指向新保存的独立工程目录，用 `--baseline` 指向已复核的同版 `hardware/lceda` 目录。请保留已批准的发布包作为几何参考，避免检查时以待审文件覆盖参考。目标目录必须尚未创建。

- 输出 `release/LightRing-v0.6.10-BOM.xlsx` 和 `release/LightRing-v0.6.10-CPL.xlsx`。厂家型号和立创编号来自本次原生工程的实例属性，同一器件模板可对应多个采购型号。按厂家、型号、编号、规范封装及 TDK 卷标归组。预期按 Manufacturer Part 与 LCSC 对照分组时，PCB 为 46 组，原理图含 RT2 共 47 组。旧版 BOM 和坐标仅用于交叉核对、读取封装规范名和表格样式。
- 输出 `release/LightRing-v0.6.10-Gerber.zip` 与 `release/LightRing-v0.6.10-Stencil.zip`，后者仅含两面实装锡膏和相同的板框。另保留工程现有的 `release/LightRing-v0.6.10-Manual_NTC.csv` 及工艺确认单，脚本不改写它们。
- 输出 `verification/placements.csv`、`verification/sourcing.csv` 和 `audit46.json`。核查摘要包含原生输入与输出摘要值、逐面开口数量、库存缺口及坐标特例。若输入参数或制造几何有变化，先排查差异，禁止跳过检查强制发布。
- `--self-test` 只做内存映射和基线校验，不生成生产文件。它不能代替核对新导出的全量数据。

## 工程检查口径

- 原理图 872 个编号脚，PCB 870 个编号脚、883 个编号焊盘。核对图板实例、贴装面、封装、焊盘、角度及 76 个 LED 的位号。R24 与 R27 合并为松下 C2076822。R25 并入 R6 组富捷 C7468291。其余富捷组共四种，五种富捷共装 31 颗。
- 不上机的 31 项是 H1–4、J2–16、TP1–12。另排除 C5、C25、C30、C31、D2、Q4、R5、U10、U11。保留 J1、U7，不能按 SMD 标志整批删除。使用 PCB 未舍入的封装参考点生成坐标，并与原生 Ref、Mid 及发布坐标交叉检查。J1、U7 的 Mid 沿 Y 相对封装原点分别约 +1.513 和 −0.3268 mm，按二维坐标核对方向，仍需工厂确认吸嘴和转角。
- 由每个封装的焊盘、独立锡膏图形和变换矩阵计算预期开口。按中心一对一归属原生 Gerber 的闪光与多边形，剔除顶面 8 个、底面 25 个，保留顶面 460 个、底面 362 个。U11 的 12 个开口含四个分割多边形。对比参考钢网实际光圈定义、位置、多边形指令及其他制造层。编辑器会生成未选用的光圈并改变编号。比较时以实际使用的光圈几何代替编号，不改变原始工艺图形。核实 Via 钻带的 643 孔等同于 PTH 的第一把钻刀后，排除重复 Via 钻带及装配图、辅助图层、钻孔示意、飞针数据和下单说明。PTH 的四个 J1 镀槽、NPTH 的声孔与定位孔仍保留。局部薄钢网和实际可焊性仍须工厂评审。
- 对于其他尺寸、线网、板层、位置、封装或新版本的不同绘图格式，脚本会拒绝不符合这些约束的输入。不要把该脚本当作通用 DFM 或 EDA 的 ERC、DRC。

## 物料与询价

默认沿用本次已批准的 46 料核对表中的原库存时间，不会将旧记录改成今日询价。五套净装 1,250 件，备料 1,895 件，含 R3 的 50 颗客供剪带。R3 贴片公库库存与外购数量分开列，不能用单颗占位价计入成本。确认同厂同号连续料带、预入库条件、到货和仓储后再交付 SMT。

如已有当次公开询价的文本记录，可加 `--market export/market --retail export/R3b.txt` 完成逐种核价。前者每种料一个按立创编号命名的文本，如 `C7468291.txt`，前两行分别是 ISO 时间和嘉立创 SMT 该编号的公开查询地址，其后为该页面的商品、价格档及库存原文。后者为同结构的 R3 原型号 DigiKey 剪带在立创商城的公开页记录。保留阶梯行和库存行，勿传入含账号、凭据或订单信息的内容。由历史 48 料切换到 46 料时应提供新料库记录。两份可选输入同时提供才会生成 `quote46.csv`，其中不含 PCB、加工、运费、后装探头或其他整机费用。未锁定库存或价格。
