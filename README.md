# light-ring

手掌大的圆盘形 EDC 灯效玩具。ESP32-S3 驱动三圈共 76 颗 RGB 灯，响应声音、按压与运动，内置锂电池。

## v0.4 设计演示

这段 48 秒的 3D 动画展示了整机拆解、三圈灯阵和五种玩法。

https://github.com/user-attachments/assets/15e311f3-0c2f-47d4-be48-a42e74c8d121

[![Light Ring 整机灯效示意，未经光学仿真](enclosure/product/preview/assembled.png)](enclosure/product/README.md)

[整机 STEP](enclosure/product/output/step/light-ring.step) · [四件打印 STL](enclosure/product/output/stl/) · [爆炸装配图](enclosure/product/preview/exploded.png) · [背面视图](enclosure/product/preview/back.png)

## 项目进展

| 模块 | 当前进展 | 下一步 |
|---|---|---|
| [整机方案设计](docs/system-design.md) | v0.4 已记录 PCB 布局带来的尺寸和电路调整 | 用实物核对电池尺寸与整机空间 |
| [硬件](hardware/README.md) | [KiCad 四层板](hardware/light-ring.kicad_pro) DRC、ERC 均为零错误、零警告，默认贴装 219 位 | [首板评审](hardware/reports/prototype-review.md)建议先做工程样板，复核 USB、充电温度和贴装工艺 |
| [固件（ESP-IDF）](firmware/README.md) | 已实现五种玩法、传感器驱动、电源管理和主机测试 | 上板核对灯链、传感器轴向、功耗与唤醒 |
| [整机结构](enclosure/product/README.md) | 已按 v0.4 与现有 PCB 建立参数化模型，前后盖、按键帽和隔光架已通过几何检查 | 实测电池和紧固件，打印试装，核对串光、按键与 USB-C 开口 |
| [扩散样片与按键试配件](enclosure/README.md) | 18 个测试用 STL 和预览图 | 先测扩散板厚度与气隙，再将按键试配结果代入整机参数 |

固件和结构样件由 v0.3 起步。v0.4 将外圈灯半径改为 **34 mm**，[固件坐标函数 `lr_led_xy()`](firmware/components/core/src/ring.c) 仍按 **33 mm** 计算。灯珠角度和链序未变，使用毫米坐标前需同步半径。
