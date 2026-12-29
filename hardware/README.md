# Light Ring v0.6.10 · 硬件与制造

**[嘉立创 EDA 专业版工程](lceda/LightRing-v0.6.10/) · [Gerber、钢网、BOM、坐标与工艺单](lceda/release/) · [电路设计和首件试验](../docs/industrial-design/electronics/README.md)**

与 [v0.6.10 结构](../enclosure/product/v0.6.10/README.md)和 [v0.6.10 固件](../firmware/README.md)配套。[10 页原理图](lceda/verification/LightRing-v0.6.10-Schematic.pdf) · [装配 D 的 32 个位号变化](lceda/verification/changes-D.csv) · [独立电气与制造复核](lceda/verification/CHECK_D.md)。复核可运行 `python3 -B hardware/lceda/check_v0610.py`。本批版本仍印 v0.6.10，装配用料以本分支 46 种料、250 个机贴位为准。

> **投产前请看[工艺确认单](lceda/release/LightRing-v0.6.10-process.txt)。** 使用四层沉金与免费叠层，取消付费阻抗管控。R24 / R25 同时装 249 kΩ / 100 kΩ，勿与旧值混用。R3 的 SMT 料库快照只有 1 颗，计划另购同型号剪带。查看[五套预算与备料](../docs/industrial-design/electronics/pricing/README.md)和[整机热模型](../docs/thermal-assembly-v0.6.10/README.md)。

## 历史资料 · KiCad 原型

本级 KiCad 文件仅供追溯。当前加工文件来自上面的嘉立创工程。

用 KiCad 10 打开 [light-ring.kicad_pro](light-ring.kicad_pro)。[原理图](light-ring.kicad_sch)、[四层 PCB](light-ring.kicad_pcb)、项目库表和 [本地符号与封装](lib/) 已随工程保存，无需先运行生成脚本。

板径 74 mm，三圈灯的半径从外到内为 34、24、15 mm。按正面视角，外圈起点为 5°，中圈和内圈起点为 0°，各圈沿逆时针串联。尺寸、电源和传感器朝向见[整机方案 v0.4](../docs/system-design.md)。

**扬声器选件**用 [J12 单声道功放板](speaker/README.md) 和 [带声孔的后盖](../enclosure/product/speaker.md)。沿用本页主板和 ICS-43434 麦克风，新增的 6 件贴片、8 Ω 扬声器与飞线单独备料。下文的检查、BOM 和导出脚本仅针对主板。

## 检查结果与打样条件

2026-12-24 用 KiCad 10.0.9 重新铺铜并核对原理图。[DRC](reports/drc.rpt) 和 [ERC](reports/erc.rpt) 均为 **0 错误、0 警告**，未连接焊盘和原理图差异均为 0。在副本中重新启用项目忽略的 10 类 PCB 检查后，[扩展 DRC](reports/drc-full.rpt) 仍为 0 项。

**可以送板厂做裸板工艺审核。** 如需可靠的原生 USB 下载或接电芯充电，建议先完成[首板评审](reports/prototype-review.md)中的 USB 布线和温度保护验证。贴装前还要确认磁力计工艺、钢网开口和未选料的阻容。

本次修剪了悬空支线，保留所有焊盘和过孔的连通关系。J2–J12 是裸焊盘，不列入采购和贴装清单。U8 用 I²C Mode 1 专用符号表达 SA0、SDx 的实际用途。USB-C 附近的丝印已避开板边和焊盘，背面电池极耳箭头指向 J12。

VLED 的 160 个焊盘已全部连通。供电路径包含局部短线和 3 个新增过孔（外径 0.50 mm、孔径 0.30 mm），C157 与 D157 在正面直连。BATN 走线、R17 的 2 脚接地过孔以及 LED_D41、LED_D56、CHG_STAT 已局部调整。In2.Cu 低优先级地铜在中心留出半径 13 mm 的圆形缺口，与中心地铜分开后，覆铜重填已收敛。

## 复查和导出

在仓库根目录运行以下命令。`KICAD_CLI` 可指定其他安装路径。输出目录必须为空，省略参数时默认写入 `hardware/fab/`。已有文件会保留，脚本会提示改用新目录。

```sh
out=$(mktemp -d)
echo "$out"
sh hardware/export.sh "$out"
```

[导出脚本](export.sh) 按工程规则运行 ERC、重铺铜 DRC、原理图一致性检查和[网表核对](scripts/check_netlist.py)，再[比对 BOM 和贴装坐标](scripts/check_assembly.py)。任一检查报错就停止打包。扩展 DRC 是单独的副本检查。修改设计后请重新核对。

| 文件 | 用途 |
|---|---|
| `light-ring-gerbers.zip` | 11 层 Gerber 及 PTH、NPTH 钻孔文件。锡膏层含未贴位，开钢网前需处理 |
| `bom.csv` | 234 个位号，含 15 个默认不贴位 |
| `bom-assembly.csv`、`positions.csv` | 默认贴装 219 位，正面 153，背面 66 |
| `bom-unassigned.csv` | 缺少 LCSC 料号的已装配物料，当前 18 组共 127 件 |
| `schematic.pdf`、`light-ring.step`、`render-*.png` | 设计预览。部分 KiCad 器件模型缺失，装配参考[整机模型](../enclosure/product/README.md) |

## 设计源文件和库

**以已保存的 [PCB](light-ring.kicad_pcb) 为准。** 重新运行 Freerouting 无法复现手工布线，生成脚本会覆盖工程文件。请在副本中操作。脚本默认使用 macOS 的 KiCad 库路径。

- [design.py](scripts/design.py) 定义器件、网络和坐标。[gen_sch.py](scripts/gen_sch.py) 据此重建原理图、工程设置与本地库。
- [gen_pcb.py](scripts/gen_pcb.py) 的 `place` 步骤生成布局和 DSN，`finish` 步骤导入 Freerouting 输出的 SES。[route_rest.py](scripts/route_rest.py) 尝试补齐剩余连接。两者均依赖 KiCad 自带的 Python 和 `pcbnew`。
- 本地封装库中的 `*_USB_Clearance` 与 `*_BoardEdge` 分别基于 KiCad 10.0.9 库的 `LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm` 和 `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12`。除名称外仅修剪丝印，沿用 [KiCad 库许可](https://www.kicad.org/libraries/license/)（[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 及其例外条款）。
