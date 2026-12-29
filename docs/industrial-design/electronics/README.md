# Light Ring v0.6.10 · 电路与制造

[装配 D 位号、型号与立创编号](bom.md) · [逐位坐标](placements.csv) · [五套计价](pricing/README.md) · [分工序生产文件][release]

[返回首页](../../../README.md) · [采购核对 CSV](bom.csv) · [嘉立创 EDA 工程][project] · [旋转看灯面](https://vegure.github.io/light-ring/v0.6.10/#face) · [查看背面](https://vegure.github.io/light-ring/v0.6.10/#reverse)

**一块直径 74 mm 的四层板**，正面放 76 颗可寻址 RGB 灯珠、76 颗相邻电容和一颗中心按键。背面集成 ESP32-S3 模组、麦克风、惯性传感器、磁力计、充电保护和扬声器功放。主板 v0.6.10 配合 [固件 v0.6.10][firmware] 和 [封闭机身](../../../enclosure/product/v0.6.10/README.md)。

| 灯面 · 153 个贴装位 | 背面 · 97 个贴装位 |
| :---: | :---: |
| [![灯面 Gerber，三圈 LED 的 V 标记朝向一脚](../../../hardware/lceda/verification/top.png)][front] | [![背面 Gerber，USB-C 在下，J6 和 J7 改接 RT2](../../../hardware/lceda/verification/bottom.png)][back] |

两图由[制板图层绘图程序](board_views.py)生成，均从该面正视，金色表示阻焊开窗，白色圆点同时标示钻孔位置。过孔设计为双面盖油。点击可放大。焊盘、轮廓和丝印可用于查位置，元件朝向还要对照坐标表与原厂封装。

> **首件尚待厂审和台架验证。** 先确认 R3 连续剪带、富捷电阻焊盘与钢网、U9 局部网厚及 C26/C27 批次。首次上电用浮地双向电池模拟器和绝缘样块，真实电芯先断开。**禁止短接 J3 与 J5。**

## 五块主板的采购预算

2026 年 12 月 29 日，按境内嘉立创的四层沉金板与双面标准型 SMT 估算，**5 块 PCBA 约 ¥1,929.03，均摊 ¥385.81/块**。包含裸板参数试算 ¥153.83、元件备料 ¥791.50、贴装加工 ¥983.70。后焊用 15 只探头另约 ¥96.79。查看[计算依据与费用范围](pricing/README.md)、[逐料金额](pricing/five.csv)和[官网参数快照](pricing/evidence/setup.png)。

45 种由 SMT 料库供应，快照库存均覆盖计划。输入限流电阻 R3（C543790）仍指定松下 ERJU2RD1201X。库中仅见 1 颗，预算按[同型号 50 颗剪带](pricing/evidence/R3-CT.png)全额客供，须先确认连续料带和入库条件。价格、库存和工厂接单条件尚未锁定。

## 如何确认主板与用料

本版采用降本方案 D。背面丝印 **LIGHT RING v0.6.10**，原理图、工程和贴片清单采用同一版本。领料时用同一发布清单的 [BOM][bom] 与 [CPL][cpl]，凭 R24、R25 的标值和立创编号区分装配。**R24、R25 必须成对核对。** R24 与 R27 同为松下 ERJ2RKF2493X，R25 与 R6 同为富捷 FRP0402F1003TS。五种富捷 FRP 共 31 个贴装位，另有 R24 改用已有的松下料号。

| 立创编号 | 规格 | 位号 | 上电前与首件检查 |
| --- | --- | --- | --- |
| [C2076822](https://www.lcsc.com/product-detail/C2076822.html) | 249 kΩ | R24、R27 | R24 为电池分压上臂，R27 为 RT1 上拉 |
| [C7468291](https://www.lcsc.com/product-detail/C7468291.html) | 100 kΩ | R6–R9、R12、R14、R19、R25、R26、R29、R30、R38–R41、R47、R51 | R25 为分压下臂。检查 CC 双向识别、充电默认状态和 TEMP_OK |
| [C7468283](https://www.lcsc.com/product-detail/C7468283.html) | 100 Ω | R10、R20、R31–R35 | 检查 U3 供电滤波、LED 首灯和扩展口限流 |
| [C7468310](https://www.lcsc.com/product-detail/C7468310.html) | 1 kΩ | R11 | 复核 U3 检测支路和保护动作 |
| [C7468294](https://www.lcsc.com/product-detail/C7468294.html) | 10 kΩ | R13、R21、R28、R44、R53 | 核对复位、RT2 曲线、电芯温窗和功放静音 |
| [C56267418](https://www.lcsc.com/product-detail/C56267418.html) | 150 kΩ | R42 | 复测 RT1 读数、开短路和温控门限 |

这六种均为 0402、±1%。按[富捷 FRP V3.0 规格书](https://datasheet.lcsc.com/datasheet/pdf/784909bedfcbd279e96fc2cb082bf2da.pdf?productCode=C56267418#page=5)，五种富捷电阻在 70 °C 的额定功率均为 100 mW，温度系数为 ±100 ppm/K。核对来料系列、批次和额定条件。现有焊盘内间距 0.48 mm、外跨度 1.56 mm、横向宽 0.64 mm。[原厂建议](https://datasheet.lcsc.com/datasheet/pdf/784909bedfcbd279e96fc2cb082bf2da.pdf?productCode=C56267418#page=12)依次为 0.50–0.60、1.30–1.60、0.40–0.60 mm。内间距小 0.02 mm、横向宽多 0.04 mm，须由贴片厂确认锡量及贴装窗口，并在首件抽查偏移、立碑和焊点。

电池分压倍率仍为 3.49。C19 保持 100 nF，名义时间常数约 7.13 ms。3.7 V 下分压约 10.60 µA，比原装配多 9.54 µA。固件保留冷启动和恢复计时。负载突变时采样更容易看到短时压降，须检查低电量降档、关机反灌和深睡电流。见[新版验收步骤][charge]、[固件假设][firmware]及[整机热模型][heat]。

<details>
<summary>首件验证建议 · 两个瞬态算例</summary>

以下为一阶 RC 估算，尚未得到实板波形。先用浮地电池模拟器验证。

- **负载压降。** 假设 VBAT 从 3.70 V 降到 3.45 V，持续 10 ms。用 `3.45 + 0.25 × exp(−10 ms / τ)` 估算脉冲末端折回电池端的读数，原装配约 3.667 V，装配 D 约 3.512 V。D 若在此时采样，可能触发 3.55 V 的临界保护。100 ms 的采样周期也可能错过脉冲。需同步记录电源、GPIO1 和固件动作，并改变脉冲相对采样时刻的偏移。
- **保护芯片上电。** R10 串在 VBAT 与 U3 供电端之间，C4 接到 BATN。忽略芯片耗流和电源内阻，按 4.23 V 理想阶跃、R10 下偏至 99 Ω、C4 为 100 nF 且初始无电荷计算。瞬时峰值 `V²/R` 约 181 mW，时间常数 9.9 µs，电阻吸收能量 `CV²/2` 约 0.895 µJ。峰值仅在上电瞬间出现。[富捷短时过负荷试验](https://datasheet.lcsc.com/datasheet/pdf/784909bedfcbd279e96fc2cb082bf2da.pdf?productCode=C56267418#page=6)按额定功率五倍加载 5 秒，实际接触抖动和重复冲击仍需另查。复测 U3 的供电、过流检测和保护恢复。

</details>

## 拿齐同版文件

| 工序 | 打开或下载 | 使用要点 |
| --- | --- | --- |
| 修改电路 | [完整工程目录][project] · [工程入口][entry] · [PCB][pcb] | 保存整个工程，用嘉立创 EDA 专业版打开。发布检查使用 4.1.140。改图后重新导入变更、铺铜、查飞线和执行 ERC、DRC |
| 制板 | [Gerber 压缩包][gerber] · [工艺确认单][process] | 单板 13 个文件，含四铜层、两面阻焊、两面丝印、板框、两钻带和两面锡膏。工程确认单单独传递 |
| 双面贴装 | [实装 BOM][bom] · [贴片坐标][cpl] | 标准型双面 SMT。工厂若拼板或加边，须同步调整钢网、坐标、Mark 点和工装孔 |
| 单独制网 | [钢网压缩包][stencil] | 两面锡膏和板框与 Gerber 逐字节一致。不要重复缩孔。局部厚度要另行约定 |
| 补焊及后装 | [三只探头][manual] · [RT2 定位图][rt2] · [电芯接线][charge] | 先核对 J1 壳脚、测板，再装 RT2。两只电芯探头保持独立 |
| 首板检验 | [台架记录表][bench] · [固件与验证][firmware] | 先用可吸收充电电流的模拟器，实测停充、回差、终压、热响应与负载电流 |

单套 **46 种贴片共 250 件，另加 3 只手装探头**。五套净用 1,250 件贴片、10 只 SEMITEC 104NT 和 5 只 103AT。含这两种外接探头共 48 个型号。裸板、线束、绝缘支点、天线和可选扬声器另列在[物料总表](bom.md)。这里不计料带余量、损耗或最低起订量。

**不要把默认导出的整张 BOM 或坐标表直接用于贴装。** PCB 共 290 个位置，去掉 31 个裸盘或孔位和 9 个空贴位才是这 250 件。原理图 BOM 还多一只不上机的 RT2。核料要选实例属性 `LCSC`，按制造商、完整型号和立创编号合并。R15 装 0 Ω 直供，R5 空贴。J6/J7 留作探头焊盘，不装连接器或压力片。

## 三项投产前确认

### 1　叠层与 USB 差分

设计按 **FR-4、四层、1.6 mm、外铜 1 oz、内铜 0.5 oz、绿油白字、沉金 1 µin、过孔双面阻焊不开窗**。选 JLC04161H-3313 免费叠层，阻抗管控选「无要求」，不购买阻抗测试条或报告。USB 差分保留 **90 Ω 设计目标**，成品阻抗公差未承诺。若换叠层或要求改线，先复核再生产。

全板 643 个导通过孔，孔径 0.30 mm、焊盘外径 0.50 mm。满足条件的过孔采用四层板默认塞油。邻近开窗无法塞油时，须先回传盖油与绝缘方案。确认 J1 壳下无裸铜，保持 LED、U7、U9 和 J1 原有开窗。

| USB 主干 | 走线宽 / 铜边间距 | 等宽直段 | 参考地 |
| --- | --- | ---: | --- |
| L4 底层 GBL | 0.16 / 0.24 mm | 41.25 mm | L3 的 G2 地铜 |
| L3 内层 G2 | 0.14 / 0.26 mm | 13.23 mm | L2 的 G1 和 L4 的 GBL 地铜 |

[板文件][pcb]把两侧 3313 介质分别设为 0.0994 mm，中间 FR-4 为 1.265 mm。两段主干的参考地投影完整，延长到换层过渡处则有避空。按两种插向分别算至 U6，D+ 与 D− 的平面主路径相差约 0.0341 和 0.0081 mm。该算法排除了另一支路、电阻内部和孔壁。首件仍须双向插拔，验证枚举、下载和持续传输。[路径与回流复核][usb] · [乐鑫布线指南][espusb] · [嘉立创阻抗说明][jlcusb]

### 2　U9 微型焊盘与磁干扰

背面 U9 为 MEMSIC MMC5603NJ，四球 WLP，节距 **0.40 mm**。四个铜盘 Ø0.23 mm，阻焊开窗 Ø0.31 mm，相邻油桥名义仅 0.09 mm。四个锡膏开口为 Ø0.24 mm。请厂方确认油桥、对位、脱模和局部减薄边界。

建议 U9 局部钢网厚 **0.08 mm**。按开孔直径除以四倍网厚计算，面积比为 0.75。若统一用 0.10 mm 则降至 0.60。局部减薄方案尚未获厂方确认。首件做锡膏印刷检查，X 光检查 U9 和 U2、U15 的隐蔽焊点。[MEMSIC 封装图][memsic] · [工艺能力][ability] · [钢网说明][paste]

L3 的 I²C 时钟线已绕出 U9 本体投影。装机时仍须筛查螺钉、螺母等零件的磁性。先记录裸板静止三轴基线，再比较装壳、亮灯、充电及音频负载下的偏移。装有扬声器时还要比较拆掉单元的结果，静音不能消除永磁体的影响。

### 3　C26 与 C27 软端头

[立创 C49296929][cc] 用于两路 USB-C 配置通道。每片须为 0402、1 nF、±10%、50 V、X7R 软端头。校核原厂卷标 `C1005X7R1H102KT000S` 与设计目录号 `C1005X7R1H102K050BE` 的批次关系。商城通用附件指向普通系列，无法追溯时暂停贴装，拒收 `050BA` 或 `T000F`。[TDK 特性表][tdkdata] · [推荐焊盘][tdkpad] · [三种卷标核对][tdk]

圆角铜盘 0.45 × 0.55 mm，中心距 0.85 mm，内间距 0.40 mm。锡膏窗已收至 0.42 × 0.52 mm。下图右侧几何沿用至本版。图中的 0.08 mm 是 U9 的工艺建议。

[![U9 和 C26、C27 的铜盘、阻焊与锡膏开口改版对比](../../../hardware/lceda/verification/pads.png)][pads]

## 贴装与后焊

- 坐标以 mm 计，板心为 (100, −100)，底面无需手工镜像。J1 和 U7 采用封装参考点，须在工厂预览中核吸取点与零度。J1 背面 (100, −134.65)，180°。U7 背面 (90.2524, −127.4912)，0°。
- 保护 U7 进音处的 Ø0.50 mm 非镀声孔，检查 J1 壳脚补焊及壳下 VBUS、VLED 过孔的阻焊绝缘。灯面 V 标记指向 LED 一脚。U6 必须是带外接天线座的 `ESP32-S3-MINI-1U-N8`，避免按旧封装库名误配 S2。
- 板载 U15 已占用 J12 第 5–8 脚，勿接旧功放板。普通版 J15/J16 悬空。选装扬声器前核对阻抗、功率及[无滤波时串联电感大于 10 µH 的要求][amp]。两端为桥接输出，均不得接地或接示波器地夹。

| 位置 | 接法 | 实际作用 |
| --- | --- | --- |
| RT1 | 已在 SMT 表内 | 板温测点 |
| RT2 | 独立 104NT，焊至 J6/J7，分别套管并绝缘贴在 U2 顶面中央 | 监测充电芯片表面温度，25 °C 时 J7 典型约 258 mV，另验温升响应以排除脱胶 |
| 电芯 TS | 103AT-2 接 J4/J5，J5 为系统地，R5 空贴 | U2 硬件独立检测温度 |
| 电芯窗口 | 另一只 104NT 接 J13/J14，均不接地 | U13 判断温度窗口，U14 监视 3.3 V，经 Q5 控制 U2 充电许可 |

三只外接探头各用两根独立引线。两只贴在电芯上的探头共四线，加上 J2、J3 电池电源线，电池侧共六线。RT2 是另两线。板温降档不能代替电芯禁充。[查看 RT2 绝缘与走线图][wire] · [查看温控与充电验收][charge]

## 接真电芯前

**J2 接 VBAT，J3 接 BATN。** J3 与系统地之间有 U3 驱动的保护双管 Q1。J3 和 J5 共线会旁路这道保护。先确认模拟器负端与 USB 地、串口地和测量地隔离。跨保护管测量使用隔离或差分探头，保留仪器保护接地。

1. 先用绝缘样块查装配净空。603450 加保护板暂按 53 × 34 × 6 mm 预留，电池型号待定。[U2 终压上限][bq] 4.230 V 与[参考保护板过充门限下限][battery] 4.225 V 重叠 **5 mV**。实际电芯允许终压、充电电流、保护动作及解除条件尚须逐项确认。
2. 仅接限流 5 V USB 和浮地双向电池模拟器。断电布置两路独立故障模拟，分别验证探头开短路、双向温度扫阻及 3.3 V 欠压。测电池端真实充电电流，不能只读状态脚。R4 设定快充典型约 201 mA，与 USB 输入限流、灯效预算分开记录。
3. 合盖复测降档、停机热浸、最热点和实物探头响应。第一轮若绝缘电芯样块或预期持续接触面达到 40 °C，先停测分析。这是项目内部门槛。真实电池和两级保护配合确认、台架合格后才进入受控真电芯测试。[电源与热验证][heat]

## 已完成的检查

| 检查记录 | 结果与范围 |
| --- | --- |
| [专业版网表][net] · [规则][rules] | 10 张原理图，板上 870 个编号脚，846 个接入 150 条网络，24 个 NC。原理图另有 RT2 两脚。编辑器检查的运行时间与适用范围见[工程记录][details] |
| [Gerber 与钻带][fab] | 883 个编号焊盘，643 个过孔、4 个 J1 镀槽、7 个非镀孔。重建连接无开短路。异网铜距最小约 0.131 mm，非镀孔至铜 0.207 mm，板边至铜 0.242 mm，过孔钻边至开窗 0.110 mm |
| [贴片与钢网][sites] | 9 个空贴位共去掉 33 条锡膏记录。实装正面 460、背面 362 条，J1 含 4 对重叠开口。默认全量导出须重新筛选 |

这些数值来自源文件和生产图形，未包含板厂蚀刻、钻偏、贴装和装配误差。[查看完整工程说明][details]。

## 复核物料表

在[完整仓库][tag]的本页目录下执行。只用 Python 标准库，无需联网。依次复查发布工程与接线、三份派生表和报价数据。仍须进行专业版 DRC 和板厂 DFM。

```sh
H="../../../hardware/lceda"
python3 -B "$H/check_v0610.py"
python3 -B build_bom.py "$H" --check
python3 -B pricing/calculate.py --check
```

[生成脚本](build_bom.py)核对 8 份直接输入与[发布文件摘要][sums]、板端实装属性、BOM、CPL、物料记录、坐标、钻带及钢网。去掉 `--check` 可在本目录重建三份表。库存与单价单独保存在[询价目录](pricing/)。

[tag]: ../../../
[project]: ../../../hardware/lceda/LightRing-v0.6.10
[release]: ../../../hardware/lceda/release
[entry]: ../../../hardware/lceda/LightRing-v0.6.10/LightRing-v0.6.10.eprj3
[pcb]: ../../../hardware/lceda/LightRing-v0.6.10/pcb/light-ring.epcb2
[front]: ../../../hardware/lceda/verification/top.png
[back]: ../../../hardware/lceda/verification/bottom.png
[pads]: ../../../hardware/lceda/verification/pads.png
[gerber]: ../../../hardware/lceda/release/LightRing-v0.6.10-Gerber.zip
[process]: ../../../hardware/lceda/release/LightRing-v0.6.10-process.txt
[bom]: ../../../hardware/lceda/release/LightRing-v0.6.10-BOM.xlsx
[cpl]: ../../../hardware/lceda/release/LightRing-v0.6.10-CPL.xlsx
[manual]: ../../../hardware/lceda/release/LightRing-v0.6.10-Manual_NTC.csv
[stencil]: ../../../hardware/lceda/release/LightRing-v0.6.10-Stencil.zip
[rt2]: ../../../hardware/lceda/assembly/rt2.md
[wire]: ../../../hardware/lceda/assembly/rt2.svg
[charge]: ../../../hardware/lceda/assembly/charge.md
[tdk]: ../../../hardware/lceda/verification/tdk.md
[sites]: ../../../hardware/lceda/verification/placements.csv
[details]: ../../../hardware/lceda/README.md
[net]: ../../../hardware/lceda/verification/netlist.json
[rules]: ../../../hardware/lceda/verification/rules.json
[fab]: ../../../hardware/lceda/verification/fabrication.json
[usb]: ../../../hardware/lceda/verification/usb.json
[sums]: ../../../hardware/lceda/verification/SHA256SUMS
[firmware]: ../../../firmware/README.md
[heat]: ../../thermal-assembly-v0.6.10/README.md
[bench]: ../../power-v0.6.10/README.md
[espusb]: https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html#usb
[jlcusb]: https://www.jlc.com/portal/server_guide_38565.html
[memsic]: https://www.memsic.com/Public/Uploads/uploadfile/files/20220119/MMC5603NJDatasheetRev.B.pdf#page=18
[ability]: https://www.jlc.com/portal/vtechnology.html
[paste]: https://www.jlc.com/portal/q7i132.html
[cc]: https://item.szlcsc.com/51750887.html
[tdkdata]: https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1005x7r1h102k050be.pdf
[tdkpad]: https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/specification/mlccspec_commercial_soft_en.pdf#page=17
[amp]: https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf#page=33
[bq]: https://www.ti.com/lit/ds/symlink/bq24074.pdf#page=13
[battery]: https://www.fpbattery.com/wp-content/uploads/2024/06/fpbattery-603450-3.7V-1000mAh-Lithium-Polymer-Battery-Specification.pdf#page=2
