# Light Ring v0.6.10 发布核对

[看整机与影片](https://vegure.github.io/light-ring/) · [下载本版文件](https://vegure.github.io/light-ring/#downloads) · [返回项目首页](../../README.md)

**当前处于首件试制前。** [VERSION](../../VERSION) 记录整机版本。板背丝印、专业版工程、结构、固件应用描述符和生产资料均使用 **v0.6.10**。文档中的 D 沿用降本方案代号，表示这一套选料。历史委托报价、原始对照和早期演示保留产生时的版本及日期。

## 先核对手里的文件

| 用途 | 正确入口 | 核对方法 |
| --- | --- | --- |
| 编辑电路 | [嘉立创 EDA 完整工程](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-EDA.zip) | 解压并保留 22 个文件的相对路径，打开 `LightRing-v0.6.10.eprj3`。原理图总览及 PCB 底面可见版本号 |
| 制板与贴片 | [主板生产包](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-production.zip) · [工程确认单](../../hardware/lceda/release/LightRing-v0.6.10-process.txt) | 先解开外层包。内含 Gerber、钢网、BOM、CPL、手装 NTC 清单和工艺单。制板使用内部 Gerber ZIP，钢网仅供另行制网，手装探头不导入 SMT |
| 结构件 | [结构及工艺卡](../../enclosure/product/v0.6.10/README.md) · [打印件](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-SLA.zip) · [STEP](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-STEP.zip) · [工装及试片](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Fitting.zip) | 全封闭塑料底壳、四段侧壁导热件、低脚垫。打印正式件前先测卡扣、螺母窝与配合试片 |
| 固件 | [构建与操作](../../firmware/README.md) · [四种配置记录](../../firmware/validation-v0.6.10/builds.txt) | ESP32-S3 的 `project` 应为 `light_ring`，`app_version` 应为 `v0.6.10`。基础版不含扬声器与联网语音选配 |
| 核价 | [五套工作簿](electronics/pricing/LightRing-v0.6.10-cost-5.xlsx) · [费用说明](electronics/pricing/README.md) · [SLA 试算](../../enclosure/product/v0.6.10/production/README.md) | 2026 年 12 月 29 日的报价及库存快照。未重新上传文件、锁料或下单。五块 PCBA 暂估 ¥1,929.03，另计后焊探头、打印件、电池、辅料及其他费用 |

## 本次核对了什么

- **电路与制造。** 在[降本提交](https://github.com/vegure/light-ring/commit/91903d29c935c01b2aaec92f1a8cf1cb72505fe3)基础上改工程名、原理图总览和背面丝印。相对[原参考板](https://github.com/vegure/light-ring/commit/95dd321e9ebe09c1aea18859100b8ad3ade1e78a)，[32 个位置](../../hardware/lceda/verification/changes-D.csv)的订购编号变化。R24 与 R27 共用 249 kΩ，R25 与 R6 共用 100 kΩ，两个分压位均保留。四层铜、阻焊、钻孔、板框和钢网几何不变。沿用四层沉金与免费叠层，取消付费阻抗管控。
- **历史基准。** 结构模型沿用的 KiCad 板文件取自[迁移时的归档](../../hardware/lceda/baseline/LightRing-v0.6-KiCad.zip)。`hardware/` 顶层的早期 KiCad 原型只供追溯。制板、贴片和板面图均使用本版嘉立创 EDA 输出。
- **检查记录。** [原生 ERC、DRC 与飞线](../../hardware/lceda/verification/rules.json)均为零。独立核对 870 个板端逻辑引脚与 2 个手焊 RT2 引脚，复铺 8 个铜区。按生产铜层及钻孔重建 150 网，未发现开路或短接。[原始证据与复现方法](../../hardware/lceda/verification/CHECK_D.md)列出检查范围。
- **结构与固件。** 保留打印件实际尺寸与 76 个灯位。[装配核对](../../enclosure/product/v0.6.10/inspection.pdf)覆盖 1,007 对静态关系、1,453 对运动关系和 32 个卡扣姿态。四种固件配置离线编译通过，详见[测试及镜像证据](../../firmware/VALIDATION-v0.6.10.md)。尚未烧录样机。
- **仿真。** [热模型](../thermal-assembly-v0.6.10/README.md)重新计算 60 个主工况和 30 个复核工况。25 °C 满电、普通木桌、持续活动一小时，前 15 分钟中亮、随后低亮，模拟电芯峰值 33.62 °C。[光学模型](../../enclosure/product/v0.6.10/optics/README.md)复算 31 个可选工况与 1 次重复计算，共 131,328,000 条路径。实物仍需校准树脂透射、串光、探头误差和热接触。

## 首件仍需放行的项目

1. **供料。** [R3](electronics/pricing/README.md) 的 SMT 公库快照仅 1 颗，五套净需 5 颗。估算采用 50 颗同型号连续剪带客供，需确认库存、带长和工厂接料条件。
2. **制板和装配。** 请工厂确认 U9 局部钢网厚度、过孔塞油范围、C26/C27 软端头卷标、实际叠层和工艺边。对 USB-C 两种插向做枚举与传输测试，运行灯效时复测分压采样和欠压保护。
3. **电池与结构。** 603450 仍为参考包络。[充电终压与参考保护板存在 5 mV 容差重叠](../../hardware/lceda/assembly/charge.md)。先用无电假包和电池模拟器验证，再核实实购电芯、保护板及温度探头。用[验收表](../../enclosure/product/v0.6.10/acceptance.csv)记录公差、软垫预压、导热接触与拆装。极限组合下仍可能发生碰撞。

## 本地复核

在仓库根目录运行以下命令。首条只用 Python 标准库，交叉检查版本、硬件文件摘要、配置记录和仿真清单。后续两条复查用量与预算。它们读取归档证据，详细的重新导出、复铺、编译和仿真步骤分别见上文各模块。

```sh
python3 docs/industrial-design/check_release.py
python3 docs/industrial-design/electronics/build_bom.py hardware/lceda --check
python3 docs/industrial-design/electronics/pricing/calculate.py --check
```

[构建网页](site/README.md)后执行 `python3 docs/industrial-design/check_release.py --pages "$T/pages"`，核对[在线文件摘要](https://vegure.github.io/light-ring/checksums-v0.6.10.txt)及两个硬件包内的每个文件。旧工程与旧网页可从[工程历史](https://github.com/vegure/light-ring/tree/95dd321e9ebe09c1aea18859100b8ad3ade1e78a)和[站点历史](https://github.com/vegure/light-ring/tree/86c9cb952f372a4836c5363970ad6cebd46d5bab)查阅。
