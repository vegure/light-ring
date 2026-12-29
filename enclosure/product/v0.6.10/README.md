# Light Ring v0.6.10 · 封闭底座

**[在线旋转装配](https://vegure.github.io/light-ring/v0.6.10/)　[爆炸分解](https://vegure.github.io/light-ring/v0.6.10/#explode)　[装配与拆解](https://vegure.github.io/light-ring/v0.6.10/#assembly-b)　[电池与板边剖面](https://vegure.github.io/light-ring/v0.6.10/#section)　[检查报告](inspection.pdf)**

离线入口　[结构总览](index.html) · [三维预览](preview/assembly.html) · [温升曲线与热图](../../../docs/thermal-assembly-v0.6.10/index.html) · [四孔与软垫选配](gauges.html)

[![装配分解，含 v0.6.10 主板、603450 参考外包络、低脚垫和连续塑料底座](preview/exploded.png)](https://vegure.github.io/light-ring/v0.6.10/#explode)

中心直径 50 mm 范围为 3.40 mm 厚的连续树脂，电池经底胶贴在树脂内底。四段绝缘导热件连接板边和侧壁，四枚低脚垫支承整机。底壳没有铜片和专用散热孔，仍有 USB-C、导音、紧固和开盖接口，未验证防水防尘。

## v0.6.10 的配套关系

主板、结构和固件使用同一版本号。D 表示主板的装配选料。五种正式打印件、工装和试片的 STL 与原询价样本逐字节一致。PCB 和整机 STEP 更新了产品名称，装配核对仍采用实装件的参考包络。板上丝印请查同版生产图。启动新的试制批次前请核实[打印条件与原报价](production/README.md)。

## 拿哪份文件

| 用途 | 本版文件 | 适用范围 |
|---|---|---|
| 核对装配 | [总装 STEP](output/step/light-ring-closed.step) · [PCB STEP](output/step/pcb-v0.6.10.step) · [单件 STEP](output/step/) | 外径 84 mm，含键帽和脚垫总高 20.84 mm。PCB 为装配用三维表达，生产仍按 v0.6.10 |
| 打印首件 | [封闭底座](output/stl/rear-closed.stl) · [上盖](output/stl/front.stl) · [键帽](output/stl/button.stl) · [下架](output/stl/baffle.stl) · [上环](output/stl/upper.stl) | 每套各一件。用五个自由态 STL，单位 mm。装配态和临时占位禁止送印。[工艺卡](print.txt) |
| 配套试验 | [工装](output/tools/) · [试片](output/coupons/) · [尺寸分档](output/adjust/) · [裁片 DXF](output/drawings/) | 四孔托、接板托各一，拆盖楔需三只。先检查局部试片，再做整壳。分档备选按实测选用 |
| 物料与验收 | [每套与五套用量](BOM.csv) · [待验表](acceptance.csv) · [侧桥实测表](output/edge-measure.csv) | 物料表涵盖机械件及辅料。空白表请先另存副本 |
| 追溯结构 | [装配说明](mechanical.md) · [侧桥工艺](edge-fit.md) · [三维操作](preview.md) · [参数源](design.py) | [总装回读](output/fit.json) · [拆装扫查](output/motion.json) · [边缘核查](output/edge-check.json) · [壁厚](output/walls.csv) · [文件摘要](output/checks.json) |
| 电控与热 | [固件](../../../firmware/README.md) · [编译和测试](../../../firmware/VALIDATION-v0.6.10.md) · [仿真方法和数据](../../../docs/thermal-assembly-v0.6.10/README.md) | 固件 v0.6.10，主板 v0.6.10，双板温反馈。硬件充电限制仍独立生效 |

在电脑上先完整解压，从 `index.html` 进入。三维预览和温升页面各自嵌入所需数据，不依赖服务器或 CDN。浏览器禁用 WebGL 2 时，三维页可切换到软件绘制。Markdown 和 STEP 建议用本地阅读器与 CAD 工具查看。

## 首件与材料确认

[嘉立创打印清单、材料和报价](production/README.md) · [灯效与材料公差](optics/README.md)

五套正式件共 25 件，120 小时档试价 ¥188.90，未含税、运费、共用工装和试片。先确认树脂工作条件和试片。嘉立创 [JLC Black 物性表](https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html)列出的使用与保存条件为 25 °C 以下、相对湿度 38% 以下。25 °C 和高温算例用于评估热风险，底座材料的长期适用性仍须供应商确认。8001 的散射和透光特性须实测同批次、同厚度和同后处理试片。

## 三个最容易出错的环节

1. **先做无电假包试装。** 电池参考外形含保护板 53 × 34 × 6 mm。板背净高名义 7.00 mm，减底胶 0.25、包厚 6.00 和顶面绝缘膜 0.10，名义余 0.65 mm。按增厚 0.40 与其余偏差 0.10 试算仅余 0.15 mm。寿命厚度、胶接、压力和引线须获实物确认。底胶按板心定位，包体向左 1.25、向上 0.40 mm。[层叠剖面](preview/assembly.html#clearance) · [引线](preview/assembly.html#wires) · [低脚剖面](preview/assembly.html#foot)
2. **A、B、C 是独立试验。** [A 带线试合](preview/assembly.html#assembly-a)只倒装试合和原路提壳。[B 无线干装](preview/assembly.html#assembly-b)独立验证提板。[C 粘接假包](preview/assembly.html#assembly-c)必须先抽出临时薄片并清点，再装下架。最终粘接后只允许拆上部，禁止直接提板、撬包或拉焊线。四段侧桥按[平面图](output/edge-layout.svg)定位，绝缘、可拆、实测后定量。
3. **四孔和四垫要逐点测。** M2 × 12 黄铜半圆头内六角螺钉从正面固定下架小耳和 PCB，背面六角螺母用托具定位。软垫压缩目标 10–25%，四处须共用同一档下架。名义 17.5%。未筛极端公差组合中，软垫相关的 512 组有 212 组发生硬碰，紧固件另一组 512 组有 12 组未过轴向条件。该计数用于找到失效方向，不代表实际良率。[测量选配页](gauges.html)只评估几何条件，仍须测力、复核止转、声孔、回弹和光缝。

## 已经核对的内容

- [结构校验](output/checks.json)记录本版嘉立创 PCB、Gerber、坐标表和 KiCad 参考板的 SHA-256。按 v0.6.10 贴片表核对 250 个贴装位置与 76 颗 LED，电池仍按 603450 1000 mAh 参考包建模。保护板型号和电池供应商尚未最终确认。
- 47 组装配、879 个实体。1,007 对装配与功能包络检查，其中 185 对进入实体布尔运算。未见超过阈值的名义体积干涉。1,453 对运动关系和另行抽查的 32 个卡扣姿态通过所建几何判据。实际打印形变、疲劳、粘接、挤胶、装配力与线材可弯性需实测。
- 中档累计到 15 分钟自动降低，高亮占同一段时间且单次最多 60 秒。温度、低电与静置可提前限制。25 °C 满电木桌连续活动 1 小时，仿真电芯最高 33.62 °C，不利厚包并低读 0.5 °C 时 36.82 °C。25 °C 不利厚包及遮挡算例达到 38.82 °C。35 °C 普通桌面会提前限亮并熄灯。详见[温控权衡](../../../docs/thermal-assembly-v0.6.10/control_notes.md)与[误差分析](../../../docs/thermal-assembly-v0.6.10/probe_error.md)。
- **这些记录覆盖数字试装、软件和模型。尚无实物验收或充电放行。** [参考包与充电芯片极限重叠 5 mV](../../../docs/thermal-assembly-v0.6.10/control_notes.md#充电单独把关)，不得仅凭固件或低温曲线推定充电相容。先按[限流台架要求](../../../hardware/lceda/assembly/charge.md)确认硬件保护与测温。

## 当前版装配复验

按 [D 装配输入清单](assembly-D.json)重新生成 47 组装配网格和四份工装网格。所有装配 STL、场景记录与工装网格均匹配本版发布文件。独立回读 879 个总装实体，按 [装配核验](output/fit.json)和[动作扫查](output/motion.json)记录的几何条件通过。三份裁切图的轮廓、圆角和图层与原件一致。

四段侧桥重新读取生产 Gerber 的 643 个导通过孔和背面 1,887 个丝印包络。版本字样调整后，四段的名义接触面积、净距和用量保持不变，合计约 74.90 µL。装配偏差与导热填料的实际用量仍须首件复测。

## 复核与离线导出

在本版结构目录执行以下命令。[装配场景与工装网格](../../../assembly-mesh/)仅供预览和复核。打印正式件请只用 `output/stl` 内的五份单件。

```sh
python3 -B release.py
python3 -B viewer/check_preview.py ../../../assembly-mesh/scene preview/assembly.html --fixtures ../../../assembly-mesh/fixtures
```

[校验脚本](release.py)在完整仓库中逐项核对四份主板输入、54 份制造文件、三份 DXF、场景、工装、固件与热数据。机械基准的历史键名为 `hardware/light-ring.kicad_pcb`，读取时使用工程内固定的 KiCad 归档成员及 SHA-256。现行生产依据为嘉立创 EDA v0.6.10。

给第一条命令追加 `--target` 和仓库外的新空目录可生成三个分包、检查报告、离线预览及完整检查包。检查包保留坐标表、装配场景和冻结的热网格，打印报价与光仿真链接到公开仓库。解压后运行同一脚本会复核随包清单。参数化 CAD 重建与从铜图重建热网格须使用完整仓库，参见[结构复算](mechanical.md)和[热模型说明](../../../docs/thermal-assembly-v0.6.10/README.md)。
