# Light Ring · 工程索引

**[工业设计主页](https://vegure.github.io/light-ring/) · [宣传片](../../video/v0.6.9/README.md) · [主仓库](../../README.md)**

结构、控制固件、热模型和光学场景为 v0.6.9，四层主板为 v0.6.2 装配 D。参考电池尚未定型。以下设计和生产资料用于首件评审。

| 任务 | 在线查看 | 源文件、数据与检查 |
| --- | --- | --- |
| 了解功能 | [横版及竖版](https://vegure.github.io/light-ring/#product) | [制作程序](../../video/v0.6.9/REPRODUCE.md) · [固件功能](../../firmware/README.md) · [测试记录](../../firmware/VALIDATION-v0.6.9.md) |
| 审主板 | [灯面](https://vegure.github.io/light-ring/v0.6.9/#face) · [背面](https://vegure.github.io/light-ring/v0.6.9/#reverse) | [原生工程](../../hardware/lceda/LightRing-v0.6.2/) · [硬件说明](electronics/README.md) · [生产包](../../hardware/lceda/release/) |
| 对账 | [装配 D 的 46 种料与价格](electronics/pricing/five.csv) | [主板清单](electronics/bom.md) · [备料与计价](electronics/pricing/README.md) · [结构外购件](../../enclosure/product/v0.6.9/BOM.csv) |
| 拆解外壳 | [分解](https://vegure.github.io/light-ring/v0.6.9/#explode) · [电池剖面](https://vegure.github.io/light-ring/v0.6.9/#section) | [参数化结构](../../enclosure/product/v0.6.9/README.md) · [装配网格](../../assembly-mesh/scene/) · [装配说明](../../enclosure/product/v0.6.9/mechanical.md) |
| 评估试制 | [打印交期与报价](../../enclosure/product/v0.6.9/production/quote.csv) · [实测选配](https://vegure.github.io/light-ring/v0.6.9/gauges.html) | [打印工艺卡](../../enclosure/product/v0.6.9/print.txt) · [树脂物性与询价](../../enclosure/product/v0.6.9/production/README.md) · [验收表](../../enclosure/product/v0.6.9/acceptance.csv) |
| 分析温升 | [工况与热点](https://vegure.github.io/light-ring/thermal/v0.6.9/#desk) | [建模](../thermal-assembly-v0.6.9/method.md) · [工况结果](../thermal-assembly-v0.6.9/results.md) · [实测记录空表](../power-v0.6.2/measurements.csv) |
| 分析光效 | [逐灯与材料试验台](https://vegure.github.io/light-ring/v0.6.9/optics/bench.html) | [方法与数据](../../enclosure/product/v0.6.9/optics/README.md) · [平片](../../enclosure/product/v0.6.9/optics/data/coupons.csv) · [整机](../../enclosure/product/v0.6.9/optics/data/summary.csv) |

## 怎样区分证据

- **文件核对**覆盖主板网络与贴装、装配几何、文件摘要、数字网格、演示片和浏览器功能。本分支的主板备料和生产数据请以仓库内装配 D 为准。库存请查[最新快照](electronics/pricing/README.md)。
- **官网试算**包括裸 PCB 工艺参数和 SLA 逐个 STL 的价格。贴片元件按公开库存与价档计，双面加工按公开规则估算。R3 公库不足，预算按原型号连续剪带客供，均未锁价或下单。
- **模型结果**包括控温下的温度时程与不同散射假设下的灯效。真实材料、软垫、粘接、保护阈值及寿命需单独验证。物料替换或壳体尺寸调整后须更新模型输入。
- **首件实测**从无电安装、模拟器和独立测点开始。壳材温湿度限制、WLP 印刷、电池匹配与探头故障保护是前置检查项。光学试片和结构试片用途不同。

## 复现与历史

[站点生成方法](site/README.md) · [当前在线文件与校验值](https://vegure.github.io/light-ring/checksums-v0.6.9.txt) · [历史演示](../../video/history/README.md)

共享的板层解析、装配和几何算法会从对应版本目录导入。当前交付尺寸与材料只按 v0.6.9 的工艺卡取值。
