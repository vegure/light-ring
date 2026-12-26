# Light Ring v0.6 · 嘉立创 EDA 专业版

[打开工程](LightRing-v0.6/LightRing-v0.6.eprj3) · [主板](LightRing-v0.6/pcb/light-ring.epcb2) · [系统总览](LightRing-v0.6/sch/light-ring/light-ring.esch2) · [正面丝印](verification/top.png) · [背面丝印](verification/bottom.png)

**本地设计检查通过，可送板厂做工艺评审。** 这是直径 74 mm 的四层单板。双面 SMT 放行前须确认 U9 的 WLP 工艺、USB 实际叠层和 C26、C27 的软端头卷标。尚未经过工厂 DFM 或实物验证。

## 本版制造文件

| 文件 | 用途与复核 |
| --- | --- |
| [Gerber](release/LightRing-v0.6-Gerber.zip) | 四层铜、双面阻焊、双面丝印、外形、两份钻孔和双面实装锡膏，共 13 个文件。PTH 已包含全部过孔和四个镀槽 |
| [实装 BOM](release/Main_BOM.xlsx) | 48 种物料全部有立创编号，覆盖 250 个实装位置。见[型号和库存核对表](verification/sourcing.csv)及[三种 TDK 电容的验料要求](verification/tdk.md) |
| [贴片坐标](release/Main_CPL.xlsx) | [逐位号复核](verification/placements.csv)与 BOM 一一对应，正面 153、背面 97。原点与本版 Gerber 一致，单位 mm，Y 为负，底面无需自行镜像 |
| [独立钢网](release/LightRing-v0.6-Stencil.zip) | 与 Gerber 中的实装锡膏和外形相同，仅供单独制网。顶面 460、底面 362 个开口 |

使用同一提交内的配套文件。工厂加边、拼板后需同步调整钢网、坐标、Mark 点和工装孔。旧版带框文件、KiCad 坐标及专业版默认全量导出不能与本版混用。

- 专业版原始坐标含 290 个位置。排除 31 个裸焊盘或孔位，以及 C5、C25、C30、C31、D2、Q4、R5、U10、U11。J6、J7 已包括在前 31 项中。R15 直通，R5 不装。原始锡膏含 855 个开口，本版按位号去掉 33 个不贴装开口。后续重新导出时须重做筛选。
- J1、U7 在默认坐标里被标为非 SMD。本版用封装参考点校对，J1 为 (100, −134.65) 底面 180°，U7 为 (90.2524, −127.4912) 底面 0°。贴装前在工厂预览中复核机器吸取中心、零度定义、USB 壳脚补焊和麦克风声孔。U6 按 ESP32-S3-MINI-1U-N8 匹配，历史封装名含 S2。
- 正面 V 形标记指向 LED 一脚。背面 VL 对应 TP11 的 VLED，USB 插座与麦克风之间无字圆形测试点为 TP9 的 VBUS。预览图按各面正视，金色表示阻焊开窗，未绘出盖油过孔。

## 物料与导出

本次在 `70de0ad` 的基础上补齐 24 种物料、59 个位置的编号。原有 191 个实装位置的编号保留。仅下表 5 个位置改用同一 TDK 产品的卷标描述号，设计订货号保存在 `TDK Catalog`。电气参数、封装、位号、布局、走线、规则及装配范围不变。

| 位号 | 立创编号 | 采购型号 | 规格 |
| --- | --- | --- | --- |
| C6 | [C76615](https://www.jlc-smt.com/lcsc/search?q=C76615) | C1608X5R1E475KT000E | 4.7 µF ±10% · 25 V · X5R · 0603 |
| C18、C29 | [C694272](https://www.jlc-smt.com/lcsc/search?q=C694272) | C1005X5R1V105KT000E | 1 µF ±10% · 35 V · X5R · 0402 |
| C26、C27 | [C49296929](https://www.jlc-smt.com/lcsc/search?q=C49296929) | C1005X7R1H102KT000S | 1 nF ±10% · 50 V · X7R · 0402 · 软端头 |

**C26、C27 须按批次验料。** 商城附件指向普通系列。到料须核对完整卷标 `C1005X7R1H102KT000S` 和软端头规格 `C1005X7R1H102K050BE`。无法追溯时暂停贴装，拒收普通 `050BA` 或 `T000F`。[查看原厂编码与交叉证据](verification/tdk.md)。

**重新导出 BOM 时选择 `LCSC` 列。** 本工程沿用原理图和 PCB 的实例自定义属性 `LCSC`，未绑定商城器件库，默认 `Supplier Part` 留空。导入的本地器件中有 9 个模板分别对应多种物料，直接填写原生供应商编号的测试副本出现 `ATTRMATCHCODE` 警告。正式工程保留全部检查。选择实装项，按 `Manufacturer Part` 和 `LCSC` 分组，导出时将 `LCSC` 映射至「编号」。两端分开导出的 48 组型号、厂家、立创编号及位号集合均与发布清单对应。历史[导入基线](baseline/bom-assembly.csv)仅供比对。

[库存记录](verification/sourcing.csv)来自 2026-12-26 10:07–10:09（北京时间）的嘉立创 SMT 公开料库。5 套净用 1,250 件，估算含损耗和料带余量共 1,960 件，48 种均有足够库存，未锁料。`Planning_qty_5` 是估算值，按[小批损耗及料带说明](https://www.jlc.com/portal/q7i42767.html)预留，低价两脚扩展料按 0402 步距 2 mm、其他 4 mm 估计。余量最小的是 R3 的 [C543790](https://www.jlc-smt.com/lcsc/search?q=C543790)，查得 61 件，计划备料 40 件。U6–U9 和 D101–D176 在查询时标为标准型 SMT 专用。U6 的商城封装字段与模组不一致，须以完整模组型号与外接天线座复核。

## 更改与验证

本次从专业版 4.1.140 重新导出，逐项对比 `70de0ad`。两份坐标表的 250 行内容相同。解析实际使用的光圈后，Gerber、钻孔、钢网的成品几何全部相同。新旧压缩包的时间戳和光圈编号等可能不同。

1. [导入时的 10 项 DRC](verification/drc-before.csv) 中，6 项来自 USB 插座与灯珠，4 项来自禁铺边界。固定 J1，仅将 D127、D128 放在 (98, −133.9411)、(102, −133.9411)，均为正面 180°。调整局部走线及四个过孔。外圈半径 34 mm，USB 附近三个灯距约 6.89、4.00、6.89 mm。旧结构模型未更新，首件复核灯罩、亮斑与插拔。
2. 保留 3 个禁铺区，重建 8 个铺铜区。铺铜对相应铜对象的最小间距由 0.15 提至 0.165 mm，对孔槽由 0.20 提至 0.21 mm。未放宽间距或屏蔽违规。整理双面丝印和方向标记，并同步原理图中的封装副本。
3. [原生网表与 DRC](verification/netlist.json) 覆盖 10 张原理图和 1 块 PCB。专业版 4.1.140 重新打开及独立重新铺铜后，原理图检查、PCB DRC、失败检查、飞线均为 0。逐脚对照[引脚基线](baseline/pins.csv)，290 个位号、870 个编号引脚、846 个接入 150 条网络、24 个 NC。两端器件关联、电气与实装差异为 0。[检查记录](verification/rules.json)中的分类数量只统计命名网络。KiCad 基线的 164 条默认网还包括 24 个 NC。格式校验 21 份文件无错误或警告，12 条跨文件引用信息在整工程载入时复核。
4. [Gerber 与钻孔复核](verification/fabrication.json) 从四层成品图形和钻孔重建连接，883 个实体焊盘无开短路。核对 2,425 段走线、640 个过孔、4 个 G85 镀槽及 7 个非镀孔。最小异网铜距约 0.131 mm，非镀孔边到铜 0.207 mm，板边到铜 0.242 mm，过孔钻边到开窗 0.110 mm。按图形计算，未含制造公差。
5. [双面丝印复核](verification/silkscreen.txt) 的字形主体高约 1.08 mm，文字线宽 0.15 mm，图形线宽最小 0.12 mm。顶面和底面到开窗净距分别不低于 0.181 和 0.165 mm，到板边最小 0.246 mm。未发现穿字过孔或丝印压开窗。

## 布线规则

[PCB 实际绑定](verification/rules.json) 的默认值如下。数值单位为 mm，供新增布线使用。已有扇出和局部变宽保留，线宽下限 0.127。

| 类别 | 网络 | 默认线宽 | 过孔外径 / 钻孔 |
| --- | --- | ---: | ---: |
| Default | 其余 140 网 | 0.15 | 0.50 / 0.30 |
| Power | VBUS、VSYS、VBAT、VLED、VLED_SW、BATN、PROT_D、SPK_P、SPK_N | 0.40 | 0.60 / 0.30 |
| Rail | +3V3 | 0.30 | 0.50 / 0.30 |

清理 USB_DM 的重叠线段并调整 USB_DP 接口分支。原理图和 PCB 均已定义 USB_DP/DM、MCU_DP/DM 两对差分线。外层默认线宽/间距 0.16/0.24，内层 0.14/0.26。专业版按网络统计的长度差分别约 0.101 和 0.067 mm，限值 0.254 mm。统计包含分支，不代表端到端时延。底层 41.25 mm 和内层 13.23 mm 两段主干的参考地投影完整。换层和引出仍需实物验证。

## 送厂及首件条件

- 建议 1.6 mm、外层 1 oz、绿油白字、沉金、过孔双面盖油。按 JLC04161H-3313 假设复核实际铜厚、介质和两种 USB 截面，目标 90 Ω ±10%。参考[嘉立创阻抗说明](https://www.jlc.com/portal/server_guide_38565.html)和[工艺边说明](https://www.jlc.com/portal/server_guide_22406.html)。
- **U9 须先由工厂确认。** MMC5603NJ 为 0.40 mm 节距 WLP，按[原厂推荐图第 18 页](https://www.memsic.com/Public/Uploads/uploadfile/files/20220119/MMC5603NJDatasheetRev.B.pdf#page=18)保留 Ø0.23 mm 铜盘。Ø0.31 mm 开窗之间名义油桥 0.09 mm。[嘉立创通用 BGA 指引](https://www.jlc.com/portal/server_guide_4110.html)给出 Ø0.25 mm 下限，须单独确认该 WLP 的焊盘、阻焊桥和钢网脱模能力。请评估局部 0.08 mm 钢网、SPI 和 X 光检查。未经复核勿自行扩大焊盘。
- 首件检查 U2/U15 中心焊盘、U9 方向、U7 的 Ø0.50 mm 声孔、J1 壳体下方 VBUS、VLED 过孔盖油及绝缘。先断电确认无短路，再限流上电。充电和保护电压容差尚需配合验证，先使用可吸收电流的电池模拟器。J3 为 BATN，J5 为 GND，两者不可短接。上电后核对 U8 的一脚方向、静止零偏、三轴方向与 INT1 唤醒。

## 后续维护

切换版本或从 Git 更新前，先保存工作并关闭工程，更新完成后再打开。4.1.140 在已打开的 PCB 上热更新规则时，可能产生临时重复的大小写分类。批量替换文件后还可能单独保留原理图旧缓存，重新打开工程后应复核两端的物料及网表。

保留整个 [LightRing-v0.6](LightRing-v0.6/) 目录，使用仓库中的入口。修改原理图后，在 PCB 编辑器选择「设计 → 从原理图导入变更」。先检查增删、网络、封装和规则预览。当前版本原理图接口能读出分类成员和线宽定义，但分类的规则关联字段为空。PCB 上已验证分类和逐网绑定，导入后复查 140/9/1 的数量、线宽、过孔和两对差分线。每次变更后重新铺铜、检查 DRC 和飞线，更新制造资料。在仓库根目录用 `shasum -a 256 -c hardware/lceda/verification/SHA256SUMS` 校验本版文件。

[原始 KiCad 10 工程](baseline/LightRing-v0.6-KiCad.zip) 含迁入时的 21 份源文件。原始[贴片坐标](baseline/positions.csv)仅用于对照。后续在 `eda/lceda-v0.6` 分支维护专业版工程，修改不会自动回写 KiCad。仓库其余路径可能对应不同版本。

本地 LED 和 USB-C 封装分别基于 KiCad 10.0.9 库的 `LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm` 和 `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12`。v0.6 调整丝印与插座短槽，沿用 [KiCad 库许可](https://www.kicad.org/libraries/license/)（[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 及其例外条款）。U15 的封装和模型来自原工程。
