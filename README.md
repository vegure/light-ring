# Light Ring v0.7.0 · Codex 桌面光环

在 Mac 上打开虚拟灯环，就能跟踪多个 Codex 会话。蓝光旋转表示执行中，琥珀色双弧表示等待回复，橙灯双闪提醒你回到电脑审批。单击中心键切换会话，双击查看会员额度，按住半秒通过 Mac 说话。

**[下载 Mac Companion](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-macOS-arm64-codex.zip)**　·　**[下载 ESP32-S3 固件](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-firmware-agent.zip)**　·　[发布说明与校验文件](https://github.com/vegure/light-ring/releases/tag/v0.7.0)　·　[在线查看灯效与整机设计](https://vegure.github.io/light-ring/)

Mac 版适用于 Apple Silicon、macOS 14 及以上，使用本地临时签名，未经 Apple 公证。固件供 v0.6.10 装配 D 台架验证，无线功能需要 RF1 外接天线，尚未在样机上验证。

**[在 Mac 上启动虚拟光环](companion/README.md)**　·　[接入 Codex](companion/PROVIDERS.md)　·　[ESP32-S3 固件](firmware/agent/README.md)　·　[外接天线与装配图](hardware/antenna-v0.7.0/README.md)　·　[测试与待验项目](docs/agent-v0.7.0/README.md)

[![Light Ring Companion 的 Mac 原生窗口，离线示例中的 Codex 正在执行任务](docs/agent-v0.7.0/companion.png)](companion/README.md)

### 从虚拟光环开始

解压 Mac 版，打开 Light Ring，先试三个离线示例。选择「本机 Codex」后才连接现有客户端。建议首次使用「只读联调」，麦克风和蓝牙可分别启用。

如需从源码构建，请在装有 Swift 6 命令行工具的 Mac 上从仓库根目录运行以下命令。

```sh
./companion/build-app.sh
open "companion/dist/Light Ring.app"
```

| 使用方式 | 可验证的内容 |
| --- | --- |
| 离线示例 | 直接试九种状态、三会话切换、按键和语音，回放 12 项示例测试。选择「关联自检」还可以显示仓库单元测试的真实计数 |
| 只读联调 | 在多个 Codex 会话间切换，按需查询账户额度，禁止投递。可选[安装项目 Hooks](companion/INSTALL.md)补充独立窗口状态 |
| 完整连接 | 用户另行选择后，支持向指定会话确认投递普通文字。审批和受阻问答保留在原窗口 |
| 实体光环 | 蓝牙传输 20 字节状态与按键帧，Mac 负责采集、识别和播报。需安装外接天线，主板供电和温度保护允许后才能使用无线 |

**v0.7.0 只接入 Codex。** 已安装双客户端版本时，请按[升级说明](companion/INSTALL.md#安装与升级)保留原有 Codex Hook 命令。新版打包应用在离线回放中通过 5 次状态变化和 6 次会话切换。两个模拟空闲会话累计观察 60 秒，读取索引 2 次，读取会话元数据 4 次，未重启代理。此前的[真实双会话时延实测](docs/agent-v0.7.0/README.md#codex-双会话实测)单独记录。

虚拟环与 ESP32 共用 C 灯效核心，实物配对、射频、电流、温升和语音质量仍待测。普通电脑 USB100 冷启动保持熄灯，蓝牙关闭。

### v0.6.10 基础产品和制造资料

v0.7.0 沿用以下 PCB、参考电池和封闭式结构，新增独立天线附件。原有报价、仿真和装配预览没有计入该附件或蓝牙常驻负载。下方影片与原始交付保留其制作时的版本。

一枚直径 84 mm 的桌面光环。按中心键切换氛围、音乐律动、水平提示、转盘和指南针。三圈共 76 颗 RGB 灯，声音和倾斜都能改变灯效。

**[播放 58 秒宣传片](https://vegure.github.io/light-ring/#product)**　·　[只看英文问答 · 10 秒 / 363 KB](https://vegure.github.io/light-ring/media/voice-v0.6.10.mp4)　·　[38 秒竖版](https://vegure.github.io/light-ring/media/short-v0.6.10-voice.mp4)　·　[在线分解整机](https://vegure.github.io/light-ring/v0.6.10/#explode)　·　[查物料与五套预算](docs/industrial-design/electronics/pricing/README.md)

[![播放 Light Ring v0.6.10 宣传片，含英文问答和中英字幕](docs/industrial-design/site/cover-v0.6.10.jpg)](https://vegure.github.io/light-ring/#product)

[横版 1080p](https://vegure.github.io/light-ring/media/promo-v0.6.10-voice.mp4)　·　[轻量横版 720p · 8.73 MB](https://vegure.github.io/light-ring/media/lite-v0.6.10-voice.mp4)　·　[在线切换画幅与字幕](https://vegure.github.io/light-ring/#product)　·　[分镜、字幕与 4K 原图](video/v0.6.10-voice/README.md)　·　[固件与按键操作](firmware/README.md)　·　[原版 48 秒](https://vegure.github.io/light-ring/media/promo-v0.6.10.mp4)　·　[历史演示](video/history/README.md)

**[播放 Agent 状态同步概念片 · 40 秒](https://vegure.github.io/light-ring/#agent)**　·　[1080p](https://vegure.github.io/light-ring/media/agent-v0.6.10.mp4)　·　[灯效说明与双语字幕](video/v0.6.10-agent/README.md)

这部 v0.6.10 概念片用模拟配音、任务和额度展示灯效。**v0.7.0 的语音手势已更新**。启用 Mac 听写后直接按住约 0.5 秒，看到内圈变青再说话。实体环轻点再长按用于[切换模式](firmware/agent/README.md#启动和按键)。可操作的演示见 [Companion](companion/README.md)。

**[v0.6.10 独立语音问答](https://vegure.github.io/light-ring/#voice)**　影片用合成英文对白展示录音、等待和播放，等待时间已压缩。这套独立方案需要另配扬声器、天线，并配置[语音固件](firmware/README.md)和[网关](voice-gateway/README.md)。v0.7.0 的 Codex 语音交互由 Mac 负责。

> **v0.6.10 · 首件试制前**　主板、结构、基础固件和生产文件沿用 [v0.6.10 发布版](https://github.com/vegure/light-ring/releases/tag/v0.6.10)。原宣传片由装配模型、固件灯帧与模拟光场渲染。装配、温升和光效均待实物验证。音乐模式使用麦克风，当前装配不含扬声器。水平提示用于粗略找平，指南针需校准后在电池供电、远离磁扰、静置时观察。

[四层主板](#四层主板)　/　[结构与装配](#结构与装配)　/　[嘉立创打样预算](#嘉立创打样预算)　/　[热仿真](#热仿真)　/　[光学仿真](#光学仿真)　/　[算力仿真](#算力仿真)　/　[制造文件](#制造文件)

**[从原版提交重建 v0.6.10](https://github.com/vegure/light-ring/blob/bd3d53fd410d5753ac7e1bf9133594711901cddd/tools/repro/README.md)**　·　[下载发布包和校验值](https://github.com/vegure/light-ring/releases/tag/v0.6.10)　·　[生产文件复现范围](tools/repro/manufacturing/README.md)

Agent 概念片、英文语音演示和算力仿真随 `main` 与 [GitHub Pages](https://vegure.github.io/light-ring/) 提供。原 [v0.6.10 标签](https://github.com/vegure/light-ring/tree/v0.6.10)与 Release 仍保留发布时的内容。

## 四层主板

[![正面 36、24、16 颗灯与中心键。背面布置主控、传感器、功放与电源。](docs/industrial-design/images/pcb.png)](https://vegure.github.io/light-ring/v0.6.10/#reverse)

**[查 250 个贴装位置](docs/industrial-design/electronics/placements.csv)** · [10 页原理图](hardware/lceda/verification/LightRing-v0.6.10-Schematic.pdf) · [嘉立创 EDA 工程](hardware/lceda/LightRing-v0.6.10/) · [电路与投产确认项](docs/industrial-design/electronics/README.md) · [按料号查看 BOM](docs/industrial-design/electronics/bom.md)

| 功能 | 器件与设计 | 首件要点 |
| --- | --- | --- |
| 主控与发光 | U6 ESP32-S3-MINI-1U-N8，D101–D176 为 WS2812B-2020-V6。正面 153 位，背面 97 位 | 逐灯核对方向、颜色、位序和实际电流。无线功能另需天线 |
| 拾音与姿态 | U7 ICS-43434，U8 LSM6DS3TR-C，U9 MMC5603NJ，U15 MAX98357A | 保护 U7 的 Ø0.50 mm 声孔，复核 U9 方向及磁扰。功放默认关断 |
| 电源与温控 | U2 BQ24074，603450 / 1,000 mAh 参考包。两路板温取高值，另有独立的电池温度保护 | 3 只后焊 NTC 单独备料。参考包与充电器仍有 [5 mV 容差重叠](docs/industrial-design/electronics/README.md#接真电芯前)，先用电池模拟器核验 |
| 制板与 USB | Ø74 mm、四层 FR-4、1.6 mm、外铜 1 oz / 内铜 0.5 oz、绿油白字、沉金 | 采用免费 JLC04161H-3313，90 Ω 为差分设计目标。不购买精密阻抗管控。首件核对叠层，测试正反插、枚举、烧录与传输 |
| 印刷与贴装 | U9 为 0.40 mm 节距 WLP，4 个 Ø0.24 mm 锡膏开口。C26、C27 为软端头电容 | 局部 0.08 mm 钢网待厂方批准。核对 C49296929 批次卷标，查 U2、U9、U15 隐蔽焊点 |

**核对背面丝印 LIGHT RING v0.6.10 和同版物料表。** 本版沿用降本方案 D，机贴料从 48 种合并至 46 种。保留 76 颗灯的位置、顺序、型号和原有灯效逻辑。5 种富捷 FRP 共用在 31 个位置。R24 改用 R27 的 249 kΩ，R25 改用 R6 的 100 kΩ，两处都须贴装，勿混用原阻值。分压倍率仍为 3.49，3.7 V 时分压电流增加约 9.54 µA，首件需测静态电流与欠压动作。[32 个位号的变化](hardware/lceda/verification/changes-D.csv) · [电池采样验收](hardware/lceda/assembly/charge.md)

原生工程 10 页、290 个板端位置，严格 ERC、DRC 及飞线为零。46 种机贴料逐位匹配 250 个实装位。四层铜与钻孔按成品文件独立复核，150 个网络未发现开短路。详见[核查报告](hardware/lceda/verification/CHECK_D.md)及[生产文件](hardware/lceda/release/)。送厂须附[工艺确认单](hardware/lceda/release/LightRing-v0.6.10-process.txt)，并使用本版同批生产文件。历史归档可能对应早期装配。

**2026-12-29 [嘉立创 EDA 重铺与重导复核](tools/repro/manufacturing/native-audit-v0.6.10/)**　重新打开工程后，六份文件的制造内容与 Release 一致。裸板可送工程审单。贴片前仍须确认 R3 客供、U9 钢网和 C26/C27 软端头批次，详见[工厂复核清单](tools/repro/manufacturing/native-audit-v0.6.10/factory-checklist.txt)。

## 结构与装配

[![v0.6.10 分解图。暗扣上盖、透光按键、连续隔光环、四耳下架、主板、侧壁导热件、电池与封闭底座。](docs/industrial-design/site/exploded-v0.6.10.jpg)](https://vegure.github.io/light-ring/v0.6.10/#explode)

**[旋转与分解](https://vegure.github.io/light-ring/v0.6.10/#explode)**　·　[装配步骤](https://vegure.github.io/light-ring/v0.6.10/#assembly)　·　[拆卸上部](https://vegure.github.io/light-ring/v0.6.10/#disassembly)　·　[电池剖面](https://vegure.github.io/light-ring/v0.6.10/#section)　·　[侧壁导热](https://vegure.github.io/light-ring/v0.6.10/#bridge)　·　[输入实测尺寸](https://vegure.github.io/light-ring/v0.6.10/gauges.html)

含键帽与低脚垫总高 20.84 mm。三处暗扣固定上盖。四孔托具从底面定位六角螺母，M2 × 12 黄铜半圆头螺钉从正面共锁 PCB 与下架小耳。隔光上环保持连续。**底面为 3.40 mm 连续树脂板**，无铜片、无散热口。四段可拆的绝缘导热件连接板边和侧壁，低脚垫使底面离桌 0.50 mm。

| 数字装配已核查 | 仍需试装和测量 |
| --- | --- |
| 47 组模型、879 个实体，核查 1,007 对静态关系、185 次布尔求交、1,453 对运动关系和 32 个卡扣姿态。名义尺寸下未发现超阈值干涉 | 软垫预压目标 10–25%，名义 17.5%。分别取 512 组极端公差组合，软垫组 212 组硬碰，紧固件组 12 组轴向不合格。计数不代表良率 |
| 含保护板参考包 53 × 34 × 6 mm。计入底胶与绝缘膜后，名义上方间隙 0.65 mm，增厚与不利偏差合计 0.50 mm 时只余 0.15 mm | 用无电假包分开验证引线避让、干装提板和粘接流程，核实膨胀、压力、贴合与拆装寿命。最终粘接后只拆上部，禁止强提主板或撬电池 |

[结构设计](enclosure/product/v0.6.10/README.md) · [接触与绝缘](enclosure/product/v0.6.10/edge-fit.md) · [六页检查报告](enclosure/product/v0.6.10/inspection.pdf) · [首件验收表](enclosure/product/v0.6.10/acceptance.csv)

## 嘉立创打样预算

按 **5 套**，单位为人民币。沿用 2026 年 12 月 29 日的询价快照，主板工艺、用料与打印件几何均未再变更。下表区分官网参数试算、料库价格和加工预算。未下单。

| 项目 | 5 套 | 依据及边界 |
| --- | ---: | --- |
| 裸 PCB | ¥153.83 | [官网参数](docs/industrial-design/electronics/pricing/evidence/setup.png) · 四层板 50、1 µin 沉金 103.83、阻抗管控 0。临近焊盘的过孔需确认盖油和绝缘 |
| SMT 元器件 | ¥791.50 | [逐料库存与价格](docs/industrial-design/electronics/pricing/five.csv) · 净用 1,250 件，含预留 1,895 件。45 种公库料 ¥762.04，R3 另按 50 颗剪带 ¥29.45。按未舍入金额求和 |
| 双面 SMT 加工 | ¥983.70 | [费率推导](docs/industrial-design/electronics/pricing/README.md) · 标准型双面、46 种上料、每板按 813 点估计，含 J1 和 30 颗 X 光检查预留，特殊钢网另核 |
| **PCBA 小计** | **¥1,929.03** | 约 ¥385.81/块。正式价格以工厂审板、核料及计点为准 |
| SLA 正式件 | ¥188.90 | [官网试算截图](enclosure/product/v0.6.10/production/evidence/five.png) · 120 小时档，25 件，未税未含运费 |
| **PCBA 加正式打印件** | **¥2,117.93** | 约 ¥423.59/套。未统一税费口径，电池、手装探头、导热件、五金、工装、整机装配和运费等另计 |

**R3 须落实客供。** [松下 ERJU2RD1201X / C543790](https://www.jlc-smt.com/lcsc/search?q=C543790) 的公库快照仅 1 颗，净用 5 颗，差 4 颗。预算采用[同型号整段剪带](docs/industrial-design/electronics/pricing/evidence/R3-CT.png)单独采购并预入库，不混用公库余料。先确认带长、型号及交期。每套 3 只手装 NTC 另计，五套约 ¥96.79。单算 PCBA 与这批探头约 ¥2,025.82，未含手装工费。

### SLA 打印参数

| 打印件 | 嘉立创材料与工艺 | 120 小时档 5 套 | 工艺要点 |
| --- | --- | ---: | --- |
| 封闭底座 | JLC Black 黑色，原面 | ¥103.60 | 底板平度、内底贴胶面无蜡、螺母窝和支承高度 |
| 暗扣上盖、键帽 | 8001 半透明，不细磨、不喷油 | ¥58.75 + ¥8.85 | 1.50 mm 扣臂、0.60 mm 根缝、0.80 mm 槽底、0.10 mm 键帽空程 |
| 下隔光架、连续上环 | 9600 哑光白，原面 | ¥8.85 + ¥8.85 | 1.00 mm 薄壁、环件翘曲、串光与四点实测压缩量 |

正式件选 72 / 48 小时档分别为 ¥202.90 / ¥385.80。按 120 小时档，5 套另加一组 9000HE 共用工装合计 ¥197.75，再含三种基础试片为 ¥208.52。先做一套、工装和基础试片共 ¥57.40。[分档报价](enclosure/product/v0.6.10/production/quote.csv) · [逐件报价、截图与材料参数](enclosure/product/v0.6.10/production/README.md)

[树脂工艺参数](https://www.jlc-3dp.cn/processParam)中，100 mm 以内未喷涂且无变形的零件一般尺寸参考 ±0.20 mm，孔径另按 ±0.30 mm。[JLC Black 物性表](https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html)脚注列出使用及保存条件为 25 °C 以下、相对湿度 38% 以下。应先核实真实工作环境与材料批次的适用性。受载热变形温度不能当作长期工作温限。

## 热仿真

**[交互读取温度曲线](https://vegure.github.io/light-ring/#thermal)** · [全部 60 个主工况和 16 组截面](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk) · [建模参数](docs/thermal-assembly-v0.6.10/method.md) · [结果与验证](docs/thermal-assembly-v0.6.10/README.md)

在 25 °C、满电、普通木桌上活动一小时，**电芯热点最高 33.62 °C**。前 15 分钟中亮，随后自动降到低亮。静置 5 分钟可能更早待机。下面只展示 v0.6.10 封闭整机和当前固件。

[![满电普通木桌一小时温升曲线及第 3600 秒的灯面、电芯与封闭底座截面](docs/industrial-design/images/thermal-v0.6.10.svg)](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk)

1. **从几何到网格**　以装配坐标为准，84 × 84 个 1 mm 单元每格投射 36 条射线，求壳体、胶层与电池厚度。四层 Gerber 先按 0.025 mm 栅格积分，保留铜覆盖、跨格接触和孔壁通道。
2. **从电流到热源**　逐帧统计 76 颗 LED 负载，加入主控、稳压、USB 充电与电池内阻损耗。三种 SLA 树脂分设密度和比热，名义导热率均假设为 0.28 W/(m·K)。四段侧壁导热件、气隙、壳体辐射、对流、低脚垫与桌面参与传热。
3. **计算与反馈**　瞬态有限体积模型每秒求解温度，板温反馈给 10 ms 节拍的固件控制代码。高亮单次最多 60 秒，中高亮共享 900 秒。过热会更早限流或熄灯。电芯热点取上下表层和芯部所有单元中的最大值。

| 工况 | 电芯峰值 | 外壳峰值 | 关键行为 |
| --- | ---: | ---: | --- |
| [25 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk) | 33.62 °C | 32.35 °C | 第 900 秒降档，PCB 峰值 40.92 °C |
| [25 °C 不利装配与低读](https://vegure.github.io/light-ring/thermal/v0.6.10/#under) | 36.82 °C | 34.22 °C | 厚包、接触降效、板温低读 0.5 °C，约第 880 秒退档 |
| [25 °C 不利装配、桌面隔热和上盖遮挡](https://vegure.github.io/light-ring/thermal/v0.6.10/#occluded) | 38.82 °C | 37.58 °C | 距电芯设计目标仅约 1.18 °C |
| [30 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#t30) | 36.72 °C | 35.55 °C | 发生三次保护性熄灯，累计亮约 50.91 分钟 |
| [35 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#t35) | 37.17 °C | 37.25 °C | 第 302.1 秒熄灯，约第 602 秒关机，第 610 秒电芯才到峰值 |
| [40 °C 保护观察](https://vegure.github.io/light-ring/thermal/v0.6.10/#t40) | 40.82 °C | 41.21 °C | 开机即达保护门限，电芯超过目标 |
| [25 °C USB-C 冷启动](https://vegure.github.io/light-ring/thermal/v0.6.10/#usb) | 26.77 °C | 26.77 °C | 初始电量 25%，第 21.1 秒进入输入限流热锁，未确认电池可带载，保持熄灯 |

30 组网格和时间步复核中，电芯峰值最大差约 0.038 °C。这反映数值离散误差，实物误差仍取决于树脂、胶接、探头和电池。**40 °C 是 25 °C 环境下的电芯设计目标**，不能用作材料耐久或电池安全证明。[固件验证边界](firmware/VALIDATION-v0.6.10.md) · [探头误差分析](docs/thermal-assembly-v0.6.10/probe_error.md)

## 光学仿真

**[在线切换 31 个工况与 76 个灯位](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html)** · [建模方法与校准计划](enclosure/product/v0.6.10/optics/README.md) · [同曝光灯效](enclosure/product/v0.6.10/optics/images/effects.png)

用 47 组装配三角网格和 76 个真实灯位做蒙特卡洛光线追踪，计算界面反射、折射、树脂内散射和吸收。32 组整机仿真含一组独立复算，共 131,328,000 条光路。另算 6 组平片，隔离材料透射和散射角的影响。

[![同曝光下三组上盖材料假设。中圈入相邻圈的比例分别为 7.76%、2.77% 和 3.46%。](enclosure/product/v0.6.10/optics/images/materials.png)](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html)

[嘉立创 8001 原生半透明材料说明](https://www.jlc-3dp.cn/technicalColumnsDetails/60021.html)给出超过 85% 的透光率，未给对应厚度与接收角。这里以 1.50 mm 平片设定两组高透假设，并保留宣传片采用的扩散参考。整机正面出光率按 76 灯等量发射计算。中圈串光指单独点亮中圈时，落在内外圈的光占本次正面出光的比例。

| 假设 | 1.50 mm 平片总透射 | 整机正面出光 | 中圈串光 | 中圈灯位 / 灯间亮度比 |
| --- | ---: | ---: | ---: | ---: |
| 高透 A | 85.67% | 62.55% | 2.77% | 1.13 |
| 高透 B | 86.22% | 61.51% | 3.46% | 1.26 |
| 扩散参考 | 45.23% | 35.19% | 7.76% | 1.10 |

**上盖和白色隔光壁要一起试。** 按一般尺寸公差 ±0.20 mm 扫描，高透 B 的上盖由 1.30 增至 1.70 mm 时，中圈串光由 2.74% 增至 4.32%。薄端对应的 0.60 mm 槽底低于制造建议，只作风险试算。名义厚度下给 9600 白件增加 5% 透射通道，串光升至 4.86%。首件应测同批试片的总透射、直透和角分布，再以固定曝光校准单灯与单圈效果。[公差敏感性图](enclosure/product/v0.6.10/optics/images/tolerance.png) · [逐灯收支](enclosure/product/v0.6.10/optics/data/ledger.csv)

## 算力仿真

**[打开交互仿真](https://vegure.github.io/light-ring/compute/v0.6.10/) · [比较播放时序](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=play&load=stress&phase=10) · [试玩截住流光](https://vegure.github.io/light-ring/compute/v0.6.10/#ideas)**

这套固件在 ESP32-S3 上配置为双核 160 MHz。主任务每 10 ms 读传感器、检查供电并更新状态，灯带每 20 ms 刷新一帧。把五种玩法和按键问答的三个阶段分别回放，就能看到新任务适合放在哪一拍。

[![每拍预算 10 ms。五种默认玩法在两档假设下均有余量，高开销下可选语音有越限风险](docs/compute-v0.6.10/budget.svg)](https://vegure.github.io/light-ring/compute/v0.6.10/)

**五种默认玩法在三档稳态仿真中都未越限。** 中等开销下，最紧的一拍用时 5.588–6.060 ms。高开销时，音乐律动仅剩 0.458 ms。先复用现有按键、姿态和音量输入，适合做反应挑战、专注计时、重力追光或节拍配色。

**语音要优先验证录音和播放调度。** 录音平均每拍约 21,055 次 C 源运算。高开销下，同一批播放工作错开 10 ms，越限从 100/200 拍降至 20/200 拍。回答由网关接入的服务生成。实际联网、峰值堆和连续播放仍需上板验证。

图中用时含硬件等待、算法和后台开销假设。每种场景取 200 拍，越限计数不能当作实际丢帧率。页面可逐拍查看，或每拍追加 0–5 ms 同步任务试算余量。

[八个场景与扩展方案](docs/compute-v0.6.10/README.md) · [固件回放与计算依据](tools/repro/compute/METHOD.md) · [四套构建的内存预算](tools/repro/compute/MEMORY.md) · [逐拍数据](tools/repro/compute/results/ticks.csv)

## 制造文件

| 用途 | 下载与复核 |
| --- | --- |
| 完整下载 | [嘉立创 EDA 源工程](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-EDA.zip) · [主板生产文件包](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-production.zip) · [版本与核验说明](docs/industrial-design/release.md) |
| 制板 | [Gerber 与钻孔](hardware/lceda/release/LightRing-v0.6.10-Gerber.zip) · [钢网](hardware/lceda/release/LightRing-v0.6.10-Stencil.zip) · [工程确认单](hardware/lceda/release/LightRing-v0.6.10-process.txt) |
| 贴片 | [嘉立创 BOM](hardware/lceda/release/LightRing-v0.6.10-BOM.xlsx) · [CPL 坐标](hardware/lceda/release/LightRing-v0.6.10-CPL.xlsx) · [后焊 NTC](hardware/lceda/release/LightRing-v0.6.10-Manual_NTC.csv) · [备料与报价](docs/industrial-design/electronics/pricing/five.csv) |
| 结构打样 | [总装与零件 STEP](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-STEP.zip) · [正式件 STL](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-SLA.zip) · [工装、试片与选配件](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Fitting.zip) · [打印工艺卡](enclosure/product/v0.6.10/print.txt) |
| 整机装配 | [结构与外购件 BOM](enclosure/product/v0.6.10/BOM.csv) · [打印件报价](enclosure/product/v0.6.10/production/quote.csv) · [侧壁实测表](enclosure/product/v0.6.10/output/edge-measure.csv) · [裁片图](enclosure/product/v0.6.10/output/drawings/) |
| 仿真与复核 | [热仿真原始曲线与热点场](https://vegure.github.io/light-ring/thermal/v0.6.10/reference/histories.zip) · [光学试验台与数据](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Optics.zip) · [算力数据与方法](docs/compute-v0.6.10/README.md) · [网页文件 SHA-256](https://vegure.github.io/light-ring/checksums-v0.7.0.txt) · [工程索引](docs/industrial-design/README.md) |

[返回在线工业设计首页](https://vegure.github.io/light-ring/) · [查看历史演示](video/history/README.md)
