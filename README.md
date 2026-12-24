# light-ring

手掌大的圆盘形 EDC 灯效玩具。ESP32-S3 驱动三圈共 76 颗 RGB 灯，响应声音、按压与运动，内置锂电池。

## 项目进展

| 模块 | 当前进展 | 下一步 |
|---|---|---|
| [整机方案设计](docs/system-design.md) | v0.4 已记录 PCB 布局带来的尺寸和电路调整 | 用实物核对电池尺寸与整机空间 |
| [硬件](hardware/README.md) | [KiCad 工程](hardware/light-ring.kicad_pro) 已有原理图和四层板布线，**尚未通过 DRC** | 优先修复 6 处 VLED 未连通、间距和热焊盘问题，复查后再打样 |
| [固件（ESP-IDF）](firmware/README.md) | 已实现五种玩法、传感器驱动、电源管理和主机测试 | 上板核对灯链、传感器轴向、功耗与唤醒 |
| [扩散样片与按键试配件](enclosure/README.md) | 已有参数化模型、18 个 STL 和预览图 | 先测扩散板厚度与气隙，再试按键，最后定整机外壳 |

固件和结构样件由 v0.3 起步。v0.4 将外圈灯半径改为 **34 mm**，[固件坐标函数 `lr_led_xy()`](firmware/components/core/src/ring.c) 仍按 **33 mm** 计算。灯珠角度和链序未变，使用毫米坐标前需同步半径。
