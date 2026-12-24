# Light Ring v0.4 首板评审

2026-12-24 · KiCad 10.0.9 · 与 `70b7b62` 对比

**建议先送板厂做可制造性审核（DFM）。** 如果目标是试装、验证灯链和传感器，能接受用 UART 下载，板厂确认工艺后可先做 2–5 片工程裸板。若希望首版就稳定使用原生 USB 或只准备打一次板，建议先改 USB 布线并复核电源布局。暂缓整板代贴和接入真实锂电池充电。

## 修复与复查

| 项目 | 结果 | 复查依据 |
|---|---|---|
| 悬空走线 | 39 → 0 | 修剪无效支线至分支交点，保留有效路径。827 个焊盘和 494 个过孔在修复前后的 173 个连通组完全一致 |
| BOM 属性不一致 | 11 → 0 | J2–J12 是电线连接或扩展用裸焊盘，保留铜和网络，排除采购与贴装。J1 仍须贴装 |
| ERC 警告 | 2 → 0 | U8 按 [ST 手册表 18 和第 6.3 节](https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf#page=47)建模。I²C Mode 1 下 CS 拉高，SA0 接地选 0x6A，SDx 和 SCx 接地。只调整 1、2 脚的电气类型，未改接线 |
| 重铺铜和网表 | [DRC](drc.rpt)、[ERC](erc.rpt) 均零错误、零警告 | 无未连接焊盘和原理图差异。脚本定义的 778 个引脚核对通过，导出网表的 799 条引脚记录含未连接项，网络归属全部不变 |
| 扩展 DRC | [0 项违规](drc-full.rpt) | 在副本中将原先忽略的 10 类 PCB 检查启用为警告，丝印间距设为 0.10 mm。修正过孔接入和 USB-C 附近的丝印，未放宽工程规则 |
| 结构配合 | [133 对检查，0 干涉](../../enclosure/product/output/checks.json) | 板框、261 个封装的位置、焊盘及过孔位置不变。含 59 对实体求交，4 件 STL 和整机 STEP 已重新生成校验。电池极耳朝 J12 |
| 贴装数据 | BOM 与坐标逐位匹配 | 默认贴装 219 位，正面 153，背面 66。排除 15 个 DNP 位。D127、D128 仅改丝印，与其余 74 颗灯同料 |

## 送板前决定的事项

1. **USB 数据链路。** 从 PCB 量得 In2.Cu 上 D+ 和 D− 在约 32.96 mm 的共同纵向区间内相距 13.55 mm，分别经过 3 和 2 个过孔。尚未按板厂叠层验证差分阻抗，也未预留串联电阻。按乐鑫的 [USB 布局指南](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html#usb)和[原理图建议](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html#usb)，优先改为连续地参考、平行等长的 90 Ω ±10% 差分对，减少换层，并在模组端预留串阻。现版可用 TP1、TP2、TP3、TP4、TP5 分别接 U0TXD、U0RXD、BOOT、EN、GND 调试，原生 USB 需实测。
2. **电源布局。** U6 的 3V3 引脚到 C16、C17 电源焊盘的直线距离约 18.21、17.59 mm，U2 的 IN 到 C1 约 6.78 mm。这些值是焊盘中心距。改板时优先缩短去耦回路，首板用示波器检查无线发射、灯链负载突变时的电压跌落与复位。
3. **板厂工艺。** 按板框中心线直径 74 mm、四层、厚 1.6 mm、工程最小线宽和间距 0.127 mm 送审。复核 494 个 Ø0.30 mm 金属化过孔、4 个 USB-C 金属化槽孔、4 个 Ø2.20 mm 安装孔、2 个 Ø0.65 mm 定位孔和 1 个 Ø0.50 mm 麦克风声孔。后三组均为非金属化孔。送审包内有 11 份 Gerber 和 2 份 Excellon 钻孔文件。

## 贴装与通电前

- **先确认封装与钢网。** U9 的 WLP4 间距 0.40 mm，铜、阻焊和锡膏的名义圆形开口直径均为 0.23 mm。对照 [MEMSIC 封装图](https://www.memsic.com/Public/Uploads/uploadfile/files/20220119/MMC5603NJDatasheetRev.B.pdf#page=17)与工厂确认对位、阻焊开窗和回流工艺。U6 复用了 S2-MINI-1U 封装，按实际 S3-MINI-1U-N8 模组复核焊盘和方向。原始锡膏层仍含 R5、R18 等不贴位置，制钢网前按默认装配清单去除相应开口。
- **先选料再下贴片单。** [导出脚本](../export.sh)生成的 `bom-unassigned.csv` 列出 18 组共 127 件无 LCSC 编码的阻容。确认采购型号、额定值和电容直流偏压特性。默认装 R15、不装 R18，两者不可同时装。
- **先用模拟器验证充电保护。** [TI BQ24074 手册第 9.3.6 节](https://www.ti.com/lit/gpn/bq24074)给出的 103AT-2 典型温区约为 0–50 °C，[参考 603450 电芯规格](https://www.fpbattery.com/wp-content/uploads/2024/06/fpbattery-603450-3.7V-1000mAh-Lithium-Polymer-Battery-Specification.pdf#page=2)只允许 0–45 °C 充电。按最终电芯与 NTC 的曲线和公差复核冷热停充点。保持 R5 不贴，J4/J5 接电芯 NTC，RT1 只测板温。断开实物电池，用限流电源、电池模拟器和等效温阻验证停充、恢复及保护，确认符合电芯规格后再接电池。
- **实测结构和磁干扰。** 部分 KiCad 三维库模型缺失，[整机模型](../../enclosure/product/README.md)使用简化包络。实物确认 USB 插拔、按键、声孔及电池走线。U9 周围 5 mm 范围仍有邻近灯珠焊盘和过孔，比较灭灯、恒亮与动态灯效时的航向偏差。

以上为设计文件和导出数据复查，尚无板厂 DFM、实物试装、通电或温升测试结果。
