# Light Ring v0.6.10 · 工程索引

**[工业设计主页](https://vegure.github.io/light-ring/) · [英语语音示例](https://vegure.github.io/light-ring/#voice) · [交互算力仿真](https://vegure.github.io/light-ring/compute/v0.6.10/) · [主仓库](../../README.md)**

[v0.6.10 版本与核验说明](release.md)涵盖四层主板、结构、固件、热与光学仿真和全部制造资料。参考电池尚未定型。以下设计和生产资料用于首件评审。

| 任务 | 在线查看 | 源文件、数据与检查 |
| --- | --- | --- |
| 了解功能 | [横版及竖版](https://vegure.github.io/light-ring/#product) · [英语问答](https://vegure.github.io/light-ring/#voice) | [含语音的影片与字幕](../../video/v0.6.10-voice/) · [固件功能](../../firmware/README.md) · [测试记录](../../firmware/VALIDATION-v0.6.10.md) |
| 审主板 | [灯面](https://vegure.github.io/light-ring/v0.6.10/#face) · [背面](https://vegure.github.io/light-ring/v0.6.10/#reverse) | [原生工程](../../hardware/lceda/LightRing-v0.6.10/) · [硬件说明](electronics/README.md) · [生产包](../../hardware/lceda/release/) |
| 对账 | [装配 D 的 46 种料与价格](electronics/pricing/five.csv) | [主板清单](electronics/bom.md) · [备料与计价](electronics/pricing/README.md) · [结构外购件](../../enclosure/product/v0.6.10/BOM.csv) |
| 拆解外壳 | [分解](https://vegure.github.io/light-ring/v0.6.10/#explode) · [电池剖面](https://vegure.github.io/light-ring/v0.6.10/#section) | [参数化结构](../../enclosure/product/v0.6.10/README.md) · [装配网格](../../assembly-mesh/scene/) · [装配说明](../../enclosure/product/v0.6.10/mechanical.md) |
| 评估试制 | [打印交期与报价](../../enclosure/product/v0.6.10/production/quote.csv) · [实测选配](https://vegure.github.io/light-ring/v0.6.10/gauges.html) | [打印工艺卡](../../enclosure/product/v0.6.10/print.txt) · [树脂物性与询价](../../enclosure/product/v0.6.10/production/README.md) · [验收表](../../enclosure/product/v0.6.10/acceptance.csv) |
| 分析温升 | [工况与热点](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk) | [建模](../thermal-assembly-v0.6.10/method.md) · [工况结果](../thermal-assembly-v0.6.10/results.md) · [实测记录空表](../power-v0.6.10/measurements.csv) |
| 分析光效 | [逐灯与材料试验台](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html) | [方法与数据](../../enclosure/product/v0.6.10/optics/README.md) · [平片](../../enclosure/product/v0.6.10/optics/data/coupons.csv) · [整机](../../enclosure/product/v0.6.10/optics/data/summary.csv) |
| 评估主控 | [10 ms 时间预算](https://vegure.github.io/light-ring/#compute) · [录音压力场景](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=record&load=stress) | [固件回放与模型](../../tools/repro/compute/) · [四个构建的内存核验](../../tools/repro/compute/MEMORY.md) · [数据](../../tools/repro/compute/results/model.json) |

中心键默认切换五种玩法。语音问答需另配天线、扬声器、语音固件、Wi-Fi 与网关。影片中的录音、等待和播放灯效来自真实固件逻辑模拟，英语对白由合成语音演示，等待过程已压缩，未进行实机联网录制。

## 怎样区分证据

- **文件核对**覆盖主板网络与贴装、装配几何、文件摘要、数字网格、演示片和浏览器功能。主板沿用降本方案 D，按 v0.6.10 清单备料。库存请查[最新快照](electronics/pricing/README.md)。
- **官网试算**包括裸 PCB 工艺参数和 SLA 逐个 STL 的价格。贴片元件按公开库存与价档计，双面加工按公开规则估算。R3 公库不足，预算按原型号连续剪带客供，均未锁价或下单。
- **模型结果**包括控温下的温度时程、不同散射假设下的灯效，以及五种玩法和三个语音阶段的时间预算。实际任务延迟、联网峰值内存、真实材料和装配寿命仍需验证。物料替换或壳体尺寸调整后须更新模型输入。
- **首件实测**从无电安装、模拟器和独立测点开始。壳材温湿度限制、WLP 印刷、电池匹配与探头故障保护是前置检查项。光学试片和结构试片用途不同。

## 复现与历史

[站点生成方法](site/README.md) · [当前在线文件与校验值](https://vegure.github.io/light-ring/checksums-v0.6.10.txt) · [原版影片](../../video/v0.6.10/README.md) · [历史演示](../../video/history/README.md)

共享的板层解析、装配和几何算法会从对应版本目录导入。当前交付尺寸与材料只按 v0.6.10 的工艺卡取值。
