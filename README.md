# Light Ring · 掌上互动光环

摇一摇，让彩虹变成呼吸灯。放一首歌，灯光随音量从内圈向外扩散。Light Ring 把 76 颗 RGB 灯排成三圈，装进直径 84 mm 的机身。**单击中心键就能切换五种离线玩法。**

**[在线试玩](https://vegure.github.io/light-ring/#playground)** · [看 58 秒演示](https://vegure.github.io/light-ring/#product) · [软件 DIY 与固件下载](#软件-diy-与固件下载) · [制作与打样](#自制实体光环)

[![播放 Light Ring 整机渲染演示，查看五种离线玩法与可选语音问答](docs/industrial-design/site/cover-v0.6.10.jpg)](https://vegure.github.io/light-ring/#product)

> 目前处于首件试制前。影片使用三维模型和固件生成的灯效，实机操作、亮度与温升仍待验证。

## 五种玩法

| 玩法 | 怎么玩 |
| --- | --- |
| 氛围灯 | 摇一摇，在流动彩虹和呼吸灯之间切换 |
| 音乐律动 | 板载麦克风拾取环境声，声音越响，点亮的圈数越多 |
| 水平提示 | 光点指向较低的一侧，接近水平时内圈亮绿灯，可用于粗略找平 |
| 转盘 | 转动光环，外圈的光点逐渐减速，停下来帮你做选择 |
| 指南针 | 使用电池供电，远离磁扰，校准后静置，看外圈红点指北 |

基础版按住中心键 1.5 秒开机，**单击**依次切换上面的玩法，**双击**在供电和温度允许时调节亮度。灯面朝下 1 秒熄灯，长按 1.5 秒后松开关机。[按键与校准说明](firmware/README.md#操作)

## 软件 DIY 与固件下载

**直接用五种玩法**　[下载 v0.6.10 基础固件 ZIP](https://github.com/vegure/light-ring/releases/download/v0.6.10/LightRing-v0.6.10-firmware-stock.zip) · [SHA-256 校验清单](https://github.com/vegure/light-ring/releases/download/v0.6.10/SHA256SUMS)

基础包适用于 v0.6.10 装配 D 主板（ESP32-S3，8 MB Flash）。先完成[上电验收](hardware/lceda/assembly/charge.md)，核对 RT1、RT2 两路板温探头。校验并解压后，按包内 `flash_args` 通过 USB 写入引导程序、分区表和应用。普通电脑 USB 口冷启动时默认熄灯，处于下载待机状态。

**自己改灯效**　打开 [effects.c](firmware/components/core/src/effects.c)，把 `ambient()` 里的 `t * 30.0f` 改成 `t * 15.0f`，彩虹就会以一半的速度流动。想加一种新玩法，可以在 [effects.h](firmware/components/core/include/lr/effects.h) 里追加玩法编号，再把渲染函数注册到 `lr_plays`。先在电脑上跑[核心测试](firmware/test/)，再用 ESP-IDF v6.1.1 编译和烧录自己的固件。

**[软件 DIY 教程 · 从改代码到 USB 烧录](firmware/DIY.md)** · [固件构建与配置](firmware/README.md#测试与编译)

## 自制实体光环

[旋转、拆解整机模型](https://vegure.github.io/light-ring/v0.6.10/#explode) · [查物料](https://vegure.github.io/light-ring/#pcb) · [估算打样费用](https://vegure.github.io/light-ring/#quote)

### v0.6.10 基础产品和制造资料

以下报价、装配模型与仿真均未计入 RF1 天线或蓝牙常驻负载。装配、温升和光效仍需实物验证。

<details>
<summary>主板与结构 · 原理图、物料、装配和首件验收</summary>

#### 四层主板

[![正面 36、24、16 颗灯与中心键。背面布置主控、传感器、功放与电源。](docs/industrial-design/images/pcb.png)](https://vegure.github.io/light-ring/v0.6.10/#reverse)

**[查 250 个贴装位置](docs/industrial-design/electronics/placements.csv)** · [10 页原理图](hardware/lceda/verification/LightRing-v0.6.10-Schematic.pdf) · [嘉立创 EDA 工程](hardware/lceda/LightRing-v0.6.10/) · [电路与投产确认项](docs/industrial-design/electronics/README.md) · [按料号查看 BOM](docs/industrial-design/electronics/bom.md)

背面丝印为 LIGHT RING v0.6.10。装配 D 含 46 种机贴料、250 个贴装位，另备 3 只后焊 NTC。核对[32 个变更位号](hardware/lceda/verification/changes-D.csv)和[生产文件](hardware/lceda/release/)。参考电池包与充电器仍有 [5 mV 容差重叠](docs/industrial-design/electronics/README.md#接真电芯前)，先用电池模拟器核验。

贴片前需确认 R3 客供、U9 钢网和 C26/C27 软端头批次。详见[主板核查报告](hardware/lceda/verification/CHECK_D.md)、[嘉立创 EDA 重导复核](tools/repro/manufacturing/native-audit-v0.6.10/)和[工厂复核清单](tools/repro/manufacturing/native-audit-v0.6.10/factory-checklist.txt)。

#### 结构与装配

[![v0.6.10 分解图。暗扣上盖、透光按键、连续隔光环、四耳下架、主板、侧壁导热件、电池与封闭底座。](docs/industrial-design/site/exploded-v0.6.10.jpg)](https://vegure.github.io/light-ring/v0.6.10/#explode)

**[旋转与分解](https://vegure.github.io/light-ring/v0.6.10/#explode)**　·　[装配步骤](https://vegure.github.io/light-ring/v0.6.10/#assembly)　·　[拆卸上部](https://vegure.github.io/light-ring/v0.6.10/#disassembly)　·　[电池剖面](https://vegure.github.io/light-ring/v0.6.10/#section)　·　[侧壁导热](https://vegure.github.io/light-ring/v0.6.10/#bridge)　·　[输入实测尺寸](https://vegure.github.io/light-ring/v0.6.10/gauges.html)

含键帽和低脚垫总高 20.84 mm。参考电池包上方名义间隙 0.65 mm，增厚与不利偏差合计 0.50 mm 时只余 0.15 mm。先用无电假包试装，逐点测量软垫压缩量。最终粘接后只拆上部，禁止强提主板或撬电池。

[结构设计](enclosure/product/v0.6.10/README.md) · [接触与绝缘](enclosure/product/v0.6.10/edge-fit.md) · [六页检查报告](enclosure/product/v0.6.10/inspection.pdf) · [首件验收表](enclosure/product/v0.6.10/acceptance.csv)

</details>

<details>
<summary>打样预算 · 五套主板和正式打印件约 ¥2,117.93，电池与整机装配等另计</summary>

#### 嘉立创打样预算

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

##### SLA 打印参数

| 打印件 | 嘉立创材料与工艺 | 120 小时档 5 套 | 工艺要点 |
| --- | --- | ---: | --- |
| 封闭底座 | JLC Black 黑色，原面 | ¥103.60 | 底板平度、内底贴胶面无蜡、螺母窝和支承高度 |
| 暗扣上盖、键帽 | 8001 半透明，不细磨、不喷油 | ¥58.75 + ¥8.85 | 1.50 mm 扣臂、0.60 mm 根缝、0.80 mm 槽底、0.10 mm 键帽空程 |
| 下隔光架、连续上环 | 9600 哑光白，原面 | ¥8.85 + ¥8.85 | 1.00 mm 薄壁、环件翘曲、串光与四点实测压缩量 |

正式件选 72 / 48 小时档分别为 ¥202.90 / ¥385.80。按 120 小时档，5 套另加一组 9000HE 共用工装合计 ¥197.75，再含三种基础试片为 ¥208.52。先做一套、工装和基础试片共 ¥57.40。[分档报价](enclosure/product/v0.6.10/production/quote.csv) · [逐件报价、截图与材料参数](enclosure/product/v0.6.10/production/README.md)

[树脂工艺参数](https://www.jlc-3dp.cn/processParam)中，100 mm 以内未喷涂且无变形的零件一般尺寸参考 ±0.20 mm，孔径另按 ±0.30 mm。[JLC Black 物性表](https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html)脚注列出使用及保存条件为 25 °C 以下、相对湿度 38% 以下。应先核实真实工作环境与材料批次的适用性。受载热变形温度不能当作长期工作温限。

</details>

<details>
<summary>仿真 · 温升、光效与 ESP32-S3 算力</summary>

#### 热仿真

**[交互读取温度曲线](https://vegure.github.io/light-ring/#thermal)** · [全部 60 个主工况和 16 组截面](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk) · [建模参数](docs/thermal-assembly-v0.6.10/method.md) · [结果与验证](docs/thermal-assembly-v0.6.10/README.md)

在 25 °C、满电、普通木桌上持续活动一小时，前 15 分钟中亮，随后自动降到低亮。模型预测电芯热点最高 33.62 °C。40 °C 是这一工况的电芯设计目标，不能用作材料耐久或电池安全证明。

[![满电普通木桌一小时温升曲线及第 3600 秒的灯面、电芯与封闭底座截面](docs/industrial-design/images/thermal-v0.6.10.svg)](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk)

| 工况 | 电芯峰值 | 外壳峰值 | 关键行为 |
| --- | ---: | ---: | --- |
| [25 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk) | 33.62 °C | 32.35 °C | 第 900 秒降档，PCB 峰值 40.92 °C |
| [25 °C 不利装配与低读](https://vegure.github.io/light-ring/thermal/v0.6.10/#under) | 36.82 °C | 34.22 °C | 厚包、接触降效、板温低读 0.5 °C，约第 880 秒退档 |
| [25 °C 不利装配、桌面隔热和上盖遮挡](https://vegure.github.io/light-ring/thermal/v0.6.10/#occluded) | 38.82 °C | 37.58 °C | 距电芯设计目标仅约 1.18 °C |
| [30 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#t30) | 36.72 °C | 35.55 °C | 发生三次保护性熄灯，累计亮约 50.91 分钟 |
| [35 °C 普通木桌](https://vegure.github.io/light-ring/thermal/v0.6.10/#t35) | 37.17 °C | 37.25 °C | 第 302.1 秒熄灯，约第 602 秒关机，第 610 秒电芯才到峰值 |
| [40 °C 保护观察](https://vegure.github.io/light-ring/thermal/v0.6.10/#t40) | 40.82 °C | 41.21 °C | 开机即达保护门限，电芯超过目标 |
| [25 °C USB-C 冷启动](https://vegure.github.io/light-ring/thermal/v0.6.10/#usb) | 26.77 °C | 26.77 °C | 初始电量 25%，第 21.1 秒进入输入限流热锁，未确认电池可带载，保持熄灯 |

[固件验证边界](firmware/VALIDATION-v0.6.10.md) · [探头误差分析](docs/thermal-assembly-v0.6.10/probe_error.md)

#### 光学仿真

**[在线切换 31 个工况与 76 个灯位](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html)** · [建模方法与校准计划](enclosure/product/v0.6.10/optics/README.md) · [同曝光灯效](enclosure/product/v0.6.10/optics/images/effects.png)

[![同曝光下三组上盖材料假设。中圈入相邻圈的比例分别为 7.76%、2.77% 和 3.46%。](enclosure/product/v0.6.10/optics/images/materials.png)](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html)

用 76 个灯位做光线追踪，在三组材料假设下比较单独点亮中圈时落到相邻两圈的光。首件须用同批树脂校准散射和透射。[8001 材料说明](https://www.jlc-3dp.cn/technicalColumnsDetails/60021.html) · [公差敏感性图](enclosure/product/v0.6.10/optics/images/tolerance.png) · [逐灯收支](enclosure/product/v0.6.10/optics/data/ledger.csv)

#### 算力仿真

**[打开交互仿真](https://vegure.github.io/light-ring/compute/v0.6.10/) · [比较播放时序](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=play&load=stress&phase=10) · [试玩截住流光](https://vegure.github.io/light-ring/compute/v0.6.10/#ideas)**

[![每拍预算 10 ms。五种默认玩法在两档假设下均有余量，高开销下可选语音有越限风险](docs/compute-v0.6.10/budget.svg)](https://vegure.github.io/light-ring/compute/v0.6.10/)

五种默认玩法在三档稳态仿真中均未超出 10 ms 预算。高开销时，音乐律动最紧的一拍仅剩 0.458 ms。可选的独立语音功能在录音和播放时可能超时，实际音质和延迟仍需上板验证。

[八个场景与扩展方案](docs/compute-v0.6.10/README.md) · [固件回放与计算依据](tools/repro/compute/METHOD.md) · [四套构建的内存预算](tools/repro/compute/MEMORY.md) · [逐拍数据](tools/repro/compute/results/ticks.csv)

</details>

<details>
<summary>制造文件 · EDA、生产包、STEP、STL 与复核资料</summary>

#### 制造文件

| 用途 | 下载与复核 |
| --- | --- |
| 完整下载 | [嘉立创 EDA 源工程](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-EDA.zip) · [主板生产文件包](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-production.zip) · [版本与核验说明](docs/industrial-design/release.md) |
| 制板 | [Gerber 与钻孔](hardware/lceda/release/LightRing-v0.6.10-Gerber.zip) · [钢网](hardware/lceda/release/LightRing-v0.6.10-Stencil.zip) · [工程确认单](hardware/lceda/release/LightRing-v0.6.10-process.txt) |
| 贴片 | [嘉立创 BOM](hardware/lceda/release/LightRing-v0.6.10-BOM.xlsx) · [CPL 坐标](hardware/lceda/release/LightRing-v0.6.10-CPL.xlsx) · [后焊 NTC](hardware/lceda/release/LightRing-v0.6.10-Manual_NTC.csv) · [备料与报价](docs/industrial-design/electronics/pricing/five.csv) |
| 结构打样 | [总装与零件 STEP](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-STEP.zip) · [正式件 STL](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-SLA.zip) · [工装、试片与选配件](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Fitting.zip) · [打印工艺卡](enclosure/product/v0.6.10/print.txt) |
| 整机装配 | [结构与外购件 BOM](enclosure/product/v0.6.10/BOM.csv) · [打印件报价](enclosure/product/v0.6.10/production/quote.csv) · [侧壁实测表](enclosure/product/v0.6.10/output/edge-measure.csv) · [裁片图](enclosure/product/v0.6.10/output/drawings/) |
| 仿真与复核 | [热仿真原始曲线与热点场](https://vegure.github.io/light-ring/thermal/v0.6.10/reference/histories.zip) · [光学试验台与数据](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Optics.zip) · [算力数据与方法](docs/compute-v0.6.10/README.md) · [网页文件 SHA-256](https://vegure.github.io/light-ring/checksums-v0.7.0.txt) · [工程索引](docs/industrial-design/README.md) |

**[从原版提交重建 v0.6.10](https://github.com/vegure/light-ring/blob/bd3d53fd410d5753ac7e1bf9133594711901cddd/tools/repro/README.md)**　·　[下载发布包和校验值](https://github.com/vegure/light-ring/releases/tag/v0.6.10)　·　[生产文件复现范围](tools/repro/manufacturing/README.md)

[原始标签](https://github.com/vegure/light-ring/tree/v0.6.10)保留发布时的内容。后续的概念片、英语问答演示与算力仿真另见 [GitHub Pages](https://vegure.github.io/light-ring/)。

</details>

<details>
<summary>历史演示 · 五种玩法、独立语音问答和 Agent 概念片</summary>

影片由装配模型、固件灯帧与模拟光场渲染。音乐律动用麦克风拾音，基础装配不含扬声器。水平提示仅用于粗略找平，指南针应校准后在电池供电、远离磁扰时静置观察。[固件与按键操作](firmware/README.md)

- **整机演示**　[横版 1080p](https://vegure.github.io/light-ring/media/promo-v0.6.10-voice.mp4) · [轻量横版 720p](https://vegure.github.io/light-ring/media/lite-v0.6.10-voice.mp4) · [38 秒竖版](https://vegure.github.io/light-ring/media/short-v0.6.10-voice.mp4) · [原版 48 秒](https://vegure.github.io/light-ring/media/promo-v0.6.10.mp4) · [分镜和字幕](video/v0.6.10-voice/README.md)
- **[独立语音问答](https://vegure.github.io/light-ring/#voice)**　[10 秒短片](https://vegure.github.io/light-ring/media/voice-v0.6.10.mp4)使用合成英文对白，压缩了等待时间。独立方案另需扬声器、天线、[语音固件](firmware/README.md)和[网关](voice-gateway/README.md)。
- **[Agent 状态同步概念片](https://vegure.github.io/light-ring/#agent)**　40 秒，任务和额度均为模拟。片中手势为早期设计，v0.7.0 实体环轻点再长按用于[切换模式](firmware/agent/README.md#启动和按键)。[1080p 原片](https://vegure.github.io/light-ring/media/agent-v0.6.10.mp4) · [灯效说明与字幕](video/v0.6.10-agent/README.md) · [更多历史演示](video/history/README.md)

</details>

<a id="light-ring-v070--codex-桌面光环"></a>

## 可选扩展 · 用光环看 Codex 任务

v0.7.0 提供 Mac 虚拟光环和单独的蓝牙固件。单击切换会话，双击看额度，启用听写后可以按住说话。**五种基础玩法无需安装这套扩展。**

[预览任务与额度](https://vegure.github.io/light-ring/#companion) · [下载 Mac Companion](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-macOS-arm64-codex.zip) · [下载 v0.7.0 蓝牙扩展固件](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-firmware-agent.zip)

<details>
<summary>查看 Mac 界面、接入步骤和实体环配对要求</summary>

[![Mac 离线示例。12 项测试已通过 8 项，外圈亮起 24 颗蓝灯，中圈蓝光旋转。](docs/agent-v0.7.0/companion.png)](https://vegure.github.io/light-ring/#companion)

### 从虚拟光环开始

1. **打开应用**　在 Apple Silicon Mac（macOS 14 及以上）上解压下载包，打开 Light Ring。应用使用本地临时签名，未经 Apple 公证。[发布说明与校验文件](https://github.com/vegure/light-ring/releases/tag/v0.7.0)
2. **试用离线示例**　首次启动无需登录。点「示例回放」看测试进度，再双击中心键。示例中，外圈显示 5 小时剩余 75%，中圈显示 7 天剩余 50%。[查看额度截图](docs/agent-v0.7.0/quota.png)
3. **接入自己的会话**　选择「本机 Codex」和「只读联调 · 禁止投递」，再打开目标会话。若独立窗口的状态显示未知，可按[接入说明](companion/INSTALL.md)配置项目 Hooks。

想用语音时，点「启用本机听写」并授权麦克风和语音识别。按住中心键约半秒，看到内圈变青再说话，松开结束。发送普通文字需切换到完整连接，并在 Mac 上逐条确认。**审批始终在原窗口完成。**

### 灯光如何跟随 Codex

[Mac Companion](companion/PROVIDERS.md) 从本机 Codex 服务或项目 Hooks 读取所选会话的状态。**蓝光旋转**表示正在执行，**琥珀色双弧**表示等你回复，**橙灯双闪**表示等待审批。

上图的离线示例中，12 项测试通过了 8 项，外圈 36 颗灯就亮起 24 颗。没有总数时，只显示旋转动画。查询额度时，缺失的数据会标为未知。

虚拟环和 ESP32-S3 共用[同一套 C 灯效代码](firmware/components/agent/src/agent.c)。连接实体环后，蓝牙只传 20 字节的状态帧和按键帧。录音、识别和播报都由 Mac 完成。

[双会话时延实测](docs/agent-v0.7.0/README.md#codex-双会话实测) · [测试与待验项目](docs/agent-v0.7.0/README.md)

实体环需要另装 [RF1 外接天线](hardware/antenna-v0.7.0/README.md)。扩展固件默认进入 Agent 模式，轻点后再长按可切回五种离线玩法。实机配对仍待验证。请按[烧录与配对说明](firmware/agent/README.md)核对分区和按键。

</details>

<details>
<summary>Mac 扩展的源码构建、升级与开发版说明</summary>

在安装了 Swift 6 命令行工具的 Mac 上，完整克隆仓库后从根目录运行。

```sh
./companion/build-app.sh
open "companion/dist/Light Ring.app"
```

[Mac 使用说明](companion/README.md)介绍按键、菜单栏和本机听写。旧版用户可按[升级说明](companion/INSTALL.md#安装与升级)保留原有的 Codex Hook 命令。

v0.7.0 下载包未包含发布后对额度关联和按住说话的修复。要使用这些更改，请从 [dev 分支](https://github.com/vegure/light-ring/tree/dev/companion)构建。

</details>
