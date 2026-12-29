# Light Ring v0.6.10 嘉立创 EDA 原生复核

2026 年 12 月 29 日，使用嘉立创 EDA 专业版 4.1.140.8cc86230，在[发布工程](https://github.com/vegure/light-ring/tree/fd64f76725128acc31b1d1b614aae5ef21d723aa/hardware/lceda/LightRing-v0.6.10)的离线副本中重建 8 个铜区。保存后在新会话中重新打开，再导出和筛选实装文件。

**最终六件套与 [GitHub Release](https://github.com/vegure/light-ring/releases/tag/v0.6.10) 的制造内容一致，其中两件逐字节相同。** 裸板可用[原发布文件](../../../../hardware/lceda/release/)送工程审单。5 套 PCBA 须先确认料源和工艺。本次未改设计，未送审或下单。

## 六件套如何比对

| 文件 | [逐项核对结果](files.csv) |
| --- | --- |
| 手装 NTC 清单、工艺确认单 | 按项目脚本补齐，两个文件的 SHA-256 均与发布版相同 |
| BOM、CPL | 46 种物料、250 个贴装位置，表头与单元格逐项相同，工作簿时间等元数据不同 |
| Gerber、钢网 | [制板 13 项、钢网 3 项](cam.csv)的有效指令及钻孔记录一致，四层铜的[几何对称差](area.json)均为零。生成注释、未用光圈及编号会改变摘要 |

## 重铺、复开与电气检查

重铺后立即导出的顶、底铜未通过[严格指令比对](comparison-status.json)。底层轮廓分段变化，铜形相同。顶层 J1、C128 附近 VLED 多出约 4.566 × 10⁻⁷ mm²，差异三角形的最短高约 2.81 nm。复开后导出的四层铜与发布版重合。板框的未用光圈也会触发原始指令差异，比对时保留实际选用的光圈尺寸和绘制顺序。

[三次完整原生检查](native-checks.json)的 ERC、DRC 和飞线数均为零。[电气核查](electrical.json)覆盖 10 页原理图。[872 个原理图引脚](../../../../hardware/lceda/verification/independent-d/pins.csv)中，870 个对应 PCB，另两脚属于接到 J6 和 J7 的手装 RT2。150 个电气网络未发现断路或短路。

直接导出的原理图会多显示符号辅助属性。[原理图 PDF 比对记录](pages.json)显示，使用与发布时相同的打印显示设置后，10 页内容流、文字和 144 dpi 渲染结果一致。

[源文件严格比对](source-diff.json)仍有差异。编辑器给已有网络补写 137 条默认显示记录，未新增电气网络。保存副本中 DRC、PROHIBITEDREGION、PARTITION 三项图元缺少 `display` 字段，格式校验报 3 项错误。发布工程的 11 份图纸格式校验均通过，核查副本不覆盖正式工程。

## 试制前请工厂确认

- [圆板锣边](edge-drill-copper.json)附近，J1 壳脚铜边与槽边距板边分别约 0.242 和 0.442 mm，另一个地过孔的环铜距板边约 0.255 mm。[工艺能力表](https://www.jlc.com/portal/vtechnology.html)列 0.20 mm，[锣边优化说明](https://www.jlc.com/portal/server_guide_39801.html)建议 0.30 mm。请厂方确认余量。
- [内层过孔孔边至异网铜](inner-via-screen.csv)最小 0.2373 mm。按[技术员须知](https://www.jlc.com/portal/q7i356.html)的 0.20 mm 筛查无命中，按[制造工艺要求](https://www.jlc.com/portal/1/serviceGuide)的 0.30 mm 筛查有 620 个不同过孔。两内层共 868 条记录，按坐标去重。请厂方确认实际规则。
- 按[过孔到开窗的距离](../../../../hardware/lceda/verification/via-clearance.csv)筛查，551 个过孔的孔边至开窗距离小于 0.35 mm。请确认塞油范围及 J1 壳下绝缘。这批孔与内层筛查有重叠，不能相加。[丝印与孔槽](silk-drills.json)复核未发现丝印压窗。
- [U9 与 C24 的锡膏开口](u9-stencil.json)最近相隔 0.955 mm。请确认局部减薄至 0.08 mm 的阶梯边界，并核实 C26、C27 [软端头卷标](../../../../hardware/lceda/verification/tdk.md)、非镀孔退铜和麦克风声孔通畅。详见[工厂复核清单](factory-checklist.txt)。

[北京时间 21:28 的嘉立创 SMT 库存快照](supply.json)仅覆盖三种物料。U9（C404328）50,309 颗，C26、C27（C49296929）5,179 颗，R3（C543790）仅 1 颗。五套实装需 5 颗 R3，计划客供 50 颗连续料带，投产前须重查库存并确认收料条件。

## 核验本次记录

本目录保留本次复核结果。新导出文件的摘要列在 `files.csv` 中。生产仍使用 v0.6.10 原六件套，编辑器副本、原始导出和重复的生产包均留在本地。

在仓库根目录运行以下命令，可校验本目录的报告与记录、6 份正式文件和 11 份本次重算后逐字节相同的既有明细。需要重新生成固定版本时，按[生产文件离线复核](../README.md)执行。

```sh
shasum -a 256 -c tools/repro/manufacturing/native-audit-v0.6.10/SHA256SUMS.txt
```
