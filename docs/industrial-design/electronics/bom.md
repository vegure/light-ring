# 主板物料总表 · v0.6.2

[返回电路与制造](README.md) · [总表 CSV](bom.csv) · [逐位号 CSV](placements.csv) · [生产 BOM](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/release/Main_BOM.xlsx) · [贴片坐标](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/release/Main_CPL.xlsx)

每套用 **1 块裸板、250 件贴片和 3 只后焊探头**。五套净用 5 块板、1,250 件贴片和 15 只探头。另备线束、绝缘材料等。数量未加损耗、料带和起订量，价格及可用库存需重新确认。

**工厂贴片请使用原始两张 XLSX。** 本页和两个 CSV 供核料。C 号链接到 LCSC，旁边的「贴片」进入嘉立创 SMT 查料。后焊探头按原厂完整型号采购，发布表未指定立创编号。

## 裸板、手装与另备

| 类别 | 部位 | 物料与资料 | 一套 | 五套 | 说明 |
| --- | --- | --- | ---: | ---: | --- |
| 裸板 | PCB | [Light Ring v0.6.2](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/release/LightRing-v0.6.2-Gerber.zip) | 1 片 | 5 片 | Ø74 mm 四层 1.6 mm，另传工艺确认单 |
| 手装 | RT2 U2 顶面 · J6/J7 | [SEMITEC 104NT-4-R025H42G](https://www.semitec-global.com/uploads/2022/01/P18-NT-Thermistor.pdf) | 1 只 | 5 只 | 100 kΩ ±3% · B25/85 4267 K ±2% |
| 手装 | 电芯 TS · J4/J5 | [SEMITEC 103AT-2](https://www.semitec-global.com/uploads/2022/01/P12-13-AT-Thermistor.pdf) | 1 只 | 5 只 | 10 kΩ ±1% · B25/85 3435 K ±1% |
| 手装 | 电芯窗口 · J13/J14 | [SEMITEC 104NT-4-R025H42G](https://www.semitec-global.com/uploads/2022/01/P18-NT-Thermistor.pdf) | 1 只 | 5 只 | 100 kΩ ±3% · B25/85 4267 K ±2% |
| 自备 | RT2 | [绝缘套管](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md) | 2 段 | 10 段 | 两线分套，成形后单线外径 ≤0.35 mm |
| 自备 | RT2 | [柔性绝缘支点](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md) | 4 个 | 20 个 | 另备电子级绝缘导热胶和绝缘固定胶，按工艺用量 |
| 自备 | J2/J3 · J4/J5 · J13/J14 | [电池侧线束](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md) | 1 组 | 5 组 | 电源两线加两对独立探头线，计入随件引线 |
| 待定 | J2/J3 | [单节带保护板电池](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md) | 1 只 | 5 只 | 603450 仅为参考。先用模拟器，电气配合未放行 |
| 无线功能 | U6 天线座 | [外接天线及馈线](https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf) | 1 套 | 5 套 | 启用射频时需要，核对接口和净空 |
| 扬声器选配 | J15/J16 | [Same Sky CMS-160903-18SP-X8](https://www.sameskydevices.com/product/resource/cms-160903-18sp-x8.pdf#page=2) | 1 只 | 5 只 | 外形参考，未确认电感，普通版不装 |
| 扬声器选配 | J15/J16 | [双线与绝缘固定材料](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf#page=33) | 1 组 | 5 组 | 另验密封与声路，两输出均不得接地 |

两只 104NT 用在不同位置，电芯温度窗口和 RT2 各一只。另有一只 103AT 给 U2 的 TS。三只探头各用两根独立绝缘线。RT1 已贴在板上。电池、天线、扬声器的数字按配置需要列出，不能作为具体电芯或负载已获批准的依据。

## 双面贴片

按制造商、完整型号和立创编号合并，合计 **48 种，正面 153 位，背面 97 位**。正 / 背为每板件数。位号的连续段包含两端，逐位号 CSV 保留各自的数值、板面、坐标、角度和膏窗数。

**C26、C27 先核批次。** [TDK 验料说明](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/verification/tdk.md)列出的商城附件是普通系列。须同时核对软端头目录号和实际卷标，缺一暂停贴装。

| 立创编号 | 制造商与订货型号 | 封装 | 位号 | 正 / 背 | 一套 | 五套 | 规格或用途 |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| [C2167521](https://www.lcsc.com/product-detail/C2167521.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2167521) | TDK<br>C2012X7R1E475K125AB | 0805 | C1、C9–C11 | 0 / 4 | 4 | 20 | 4.7 µF · 25 V |
| [C15850](https://www.lcsc.com/product-detail/C15850.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C15850) | Samsung Electro-Mechanics<br>CL21A106KAYNNNE | 0805 | C2–C3、C16 | 0 / 3 | 3 | 15 | 10 µF |
| [C1525](https://www.lcsc.com/product-detail/C1525.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C1525) | Samsung Electro-Mechanics<br>CL05B104KO5NNNC | 0402 | C4、C8、C15、C17、C19–C23、C28、C32–C33、C101–C176 | 76 / 12 | 88 | 440 | 100 nF |
| [C76615](https://www.lcsc.com/product-detail/C76615.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C76615) | TDK<br>C1608X5R1E475KT000E<br>目录号 C1608X5R1E475K080AC | 0603 | C6 | 0 / 1 | 1 | 5 | 4.7 µF · 25 V X5R |
| [C19702](https://www.lcsc.com/product-detail/C19702.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C19702) | Samsung Electro-Mechanics<br>CL10A106KP8NNNC | 0603 | C7、C24、C34 | 0 / 3 | 3 | 15 | 10 µF |
| [C694272](https://www.lcsc.com/product-detail/C694272.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C694272) | TDK<br>C1005X5R1V105KT000E<br>目录号 C1005X5R1V105K050BC | 0402 | C18、C29 | 0 / 2 | 2 | 10 | 1 µF · 35 V X5R |
| [C49296929](https://www.lcsc.com/product-detail/C49296929.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C49296929) | TDK<br>C1005X7R1H102KT000S<br>目录号 C1005X7R1H102K050BE | 0402 | C26–C27 | 0 / 2 | 2 | 10 | 1 nF · 50 V X7R 软端头，逐批核卷标和目录号，缺证暂停 |
| [C19077497](https://www.lcsc.com/product-detail/C19077497.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C19077497) | R+O<br>SMF5.0A | SMF | D1 | 0 / 1 | 1 | 5 | VBUS 瞬态抑制 |
| [C84374](https://www.lcsc.com/product-detail/C84374.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C84374) | Nexperia<br>PESD5V0S1BL,315 | SOD-882 | D3–D4 | 0 / 2 | 2 | 10 | CC 防静电 |
| [C52917434](https://www.lcsc.com/product-detail/C52917434.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C52917434) | Worldsemi<br>WS2812B-2020-V6 | PLCC-4 2x2mm | D101–D176 | 76 / 0 | 76 | 380 | RGB 灯珠，V 标记指一脚 |
| [C165948](https://www.lcsc.com/product-detail/C165948.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C165948) | Korean Hroparts Elec<br>TYPE-C-31-M-12 | USB-C 16P | J1 | 0 / 1 | 1 | 5 | USB-C，按 Ref 复核，四个壳脚另查补焊 |
| [C2830320](https://www.lcsc.com/product-detail/C2830320.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2830320) | TECH PUBLIC<br>FS8205A | SOT-23-6 | Q1 | 0 / 1 | 1 | 5 | 电池低端保护双管 |
| [C15127](https://www.lcsc.com/product-detail/C15127.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C15127) | AOS<br>AO3401A | SOT-23 | Q2 | 0 / 1 | 1 | 5 | 灯环高边开关 |
| [C8545](https://www.lcsc.com/product-detail/C8545.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C8545) | JSCJ<br>2N7002 | SOT-23 | Q3、Q5 | 0 / 2 | 2 | 10 | 开关和充电许可 |
| [C278598](https://www.lcsc.com/product-detail/C278598.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C278598) | Panasonic<br>ERJ2RKF5101X | 0402 | R1–R2 | 0 / 2 | 2 | 10 | 5.1 kΩ |
| [C543790](https://www.lcsc.com/product-detail/C543790.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C543790) | Panasonic<br>ERJU2RD1201X | 0402 | R3 | 0 / 1 | 1 | 5 | 1.2 kΩ 0.5% · 输入限流设定 |
| [C307320](https://www.lcsc.com/product-detail/C307320.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C307320) | KOA<br>RK73H1ETTP4421F | 0402 | R4 | 0 / 1 | 1 | 5 | 4.42 kΩ 1% · 充电电流设定 |
| [C192169](https://www.lcsc.com/product-detail/C192169.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C192169) | Panasonic<br>ERJ2RKF1003X | 0402 | R6–R9、R12、R14、R19、R26、R29–R30、R38–R41、R47、R51 | 0 / 16 | 16 | 80 | 100 kΩ 1% |
| [C413063](https://www.lcsc.com/product-detail/C413063.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413063) | Panasonic<br>ERJ2RKF1000X | 0402 | R10、R20、R31–R35 | 0 / 7 | 7 | 35 | 100 Ω |
| [C242161](https://www.lcsc.com/product-detail/C242161.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C242161) | Panasonic<br>ERJ2RKF1001X | 0402 | R11 | 0 / 1 | 1 | 5 | 1 kΩ |
| [C191123](https://www.lcsc.com/product-detail/C191123.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C191123) | Panasonic<br>ERJ2RKF1002X | 0402 | R13、R21、R28、R44、R53 | 0 / 5 | 5 | 25 | 10 kΩ 1% |
| [C190124](https://www.lcsc.com/product-detail/C190124.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C190124) | Vishay<br>CRCW12060000Z0EA | 1206 | R15 | 0 / 1 | 1 | 5 | 0 Ω · 灯环直供，必须装 |
| [C413089](https://www.lcsc.com/product-detail/C413089.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413089) | Panasonic<br>ERJ2RKF2701X | 0402 | R22–R23 | 0 / 2 | 2 | 10 | 2.7 kΩ |
| [C3009317](https://www.lcsc.com/product-detail/C3009317.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C3009317) | Vishay<br>CRCW04022M49FKED | 0402 | R24 | 0 / 1 | 1 | 5 | 2.49 MΩ 1% |
| [C413126](https://www.lcsc.com/product-detail/C413126.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413126) | Panasonic<br>ERJ2RKF1004X | 0402 | R25 | 0 / 1 | 1 | 5 | 1 MΩ 1% |
| [C2076822](https://www.lcsc.com/product-detail/C2076822.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2076822) | Panasonic<br>ERJ2RKF2493X | 0402 | R27 | 0 / 1 | 1 | 5 | 249 kΩ 1% |
| [C413049](https://www.lcsc.com/product-detail/C413049.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413049) | Panasonic<br>ERJ2RKF22R0X | 0402 | R36–R37 | 0 / 2 | 2 | 10 | 22 Ω · USB 数据串阻 |
| [C413108](https://www.lcsc.com/product-detail/C413108.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413108) | Panasonic<br>ERJ2RKF1503X | 0402 | R42 | 0 / 1 | 1 | 5 | 150 kΩ 1% |
| [C413098](https://www.lcsc.com/product-detail/C413098.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413098) | Panasonic<br>ERJ2RKF1802X | 0402 | R43 | 0 / 1 | 1 | 5 | 18 kΩ 1% |
| [C413097](https://www.lcsc.com/product-detail/C413097.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413097) | Panasonic<br>ERJ2RKF1502X | 0402 | R45、R50 | 0 / 2 | 2 | 10 | 15 kΩ 1% |
| [C409882](https://www.lcsc.com/product-detail/C409882.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C409882) | Panasonic<br>ERJ2RKF1152X | 0402 | R46 | 0 / 1 | 1 | 5 | 11.5 kΩ 1% |
| [C413103](https://www.lcsc.com/product-detail/C413103.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C413103) | Panasonic<br>ERJ2RKF4702X | 0402 | R48 | 0 / 1 | 1 | 5 | 47 kΩ 1% |
| [C77607](https://www.lcsc.com/product-detail/C77607.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C77607) | Panasonic<br>ERJ2RKF6802X | 0402 | R49 | 0 / 1 | 1 | 5 | 68 kΩ 1% |
| [C22975](https://www.lcsc.com/product-detail/C22975.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C22975) | UNI-ROYAL<br>0603WAF2001T5E | 0603 | R52 | 0 / 1 | 1 | 5 | 2 kΩ |
| [C426654](https://www.lcsc.com/product-detail/C426654.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C426654) | Murata<br>NCU15WF104D60RC | 0402 | RT1 | 0 / 1 | 1 | 5 | 板温 NTC，100 kΩ |
| [C318884](https://www.lcsc.com/product-detail/C318884.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C318884) | XKB Connection<br>TS-1187A-B-A-B | TS-1187A | SW1 | 1 / 0 | 1 | 5 | 中心按键 |
| [C2827654](https://www.lcsc.com/product-detail/C2827654.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2827654) | TECH PUBLIC<br>USBLC6-2SC6 | SOT-23-6 | U1 | 0 / 1 | 1 | 5 | USB 数据保护 |
| [C54313](https://www.lcsc.com/product-detail/C54313.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C54313) | Texas Instruments<br>BQ24074RGTR | VQFN-16 3x3mm | U2 | 0 / 1 | 1 | 5 | 线性充电与电源路径，顶部贴 RT2 |
| [C351410](https://www.lcsc.com/product-detail/C351410.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C351410) | PUOLOP<br>DW01A | SOT-23-6 | U3 | 0 / 1 | 1 | 5 | 单节锂电保护 |
| [C485517](https://www.lcsc.com/product-detail/C485517.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C485517) | Texas Instruments<br>TLV75733PDBVR | SOT-23-5 | U4 | 0 / 1 | 1 | 5 | 3.3 V 稳压 |
| [C78541](https://www.lcsc.com/product-detail/C78541.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C78541) | Texas Instruments<br>SN74LV1T34DCKR | SC-70-5 | U5 | 0 / 1 | 1 | 5 | 灯带数据电平转换 |
| [C2980299](https://www.lcsc.com/product-detail/C2980299.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2980299) | Espressif<br>ESP32-S3-MINI-1U-N8 | ESP32-S3-MINI-1U | U6 | 0 / 1 | 1 | 5 | 主控模组，外接天线座 |
| [C5656610](https://www.lcsc.com/product-detail/C5656610.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C5656610) | TDK InvenSense<br>ICS-43434 | LGA-6 3.5x2.65mm | U7 | 0 / 1 | 1 | 5 | 底部进音，保护声孔 |
| [C967633](https://www.lcsc.com/product-detail/C967633.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C967633) | STMicroelectronics<br>LSM6DS3TR-C | LGA-14 3x2.5mm | U8 | 0 / 1 | 1 | 5 | 六轴惯性传感器 |
| [C404328](https://www.lcsc.com/product-detail/C404328.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C404328) | MEMSIC<br>MMC5603NJ | WLP-4 | U9 | 0 / 1 | 1 | 5 | 三轴磁力计，确认阶梯钢网 |
| [C2868382](https://www.lcsc.com/product-detail/C2868382.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C2868382) | Texas Instruments<br>TLV6700DDCR | SOT-23-6 | U13 | 0 / 1 | 1 | 5 | 电芯温度窗口 |
| [C5218924](https://www.lcsc.com/product-detail/C5218924.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C5218924) | Texas Instruments<br>TLV803EA30DBZR | SOT-23 | U14 | 0 / 1 | 1 | 5 | 监控 3.3 V，确认尾码和脚序 |
| [C910544](https://www.lcsc.com/product-detail/C910544.html)<br>[贴片](https://www.jlc-smt.com/lcsc/search?q=C910544) | Analog Devices<br>MAX98357AETE+T | TQFN-16 3x3mm | U15 | 0 / 1 | 1 | 5 | 板载功放，默认装配，扬声器另选 |

## 不上机的位置

- 空贴 9 位为 C5、C25、C30、C31、D2、Q4、R5、U10、U11。保留 R15 直供，R5 不装。
- 31 处焊盘和孔位为 J2–J16、TP1–TP12 和 H1–H4。J6、J7 已分配给 RT2。J12 第 5–8 脚与板载功放共用，不接旧功放板。
- [复算脚本](build_bom.py)只读 v0.6.6 标签下的主板工程和发布文件。[复核方法](README.md#复核物料表)列出了输入与适用范围。
