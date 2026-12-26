# Light Ring v0.6.2

手掌大的圆盘形 EDC 灯效玩具。ESP32-S3 驱动三圈共 76 颗 RGB 灯，响应声音、按键与运动，内置锂电池。

[嘉立创 EDA 专业版工程与生产文件](hardware/lceda/README.md) · [RT2 安装定位](hardware/lceda/assembly/rt2.md) · [固件与测试](firmware/README.md) · [功耗、续航和温升](docs/power-v0.6.2/README.md)

**本版用四层主板和板载功放，保持 603450 电池方案，不加散热片。** J6/J7 接 U2 顶面的独立 100 kΩ 探头 RT2。贴片 250 位，另备[三只后焊探头](hardware/lceda/release/Manual_NTC.csv)。不要在 J12 上再接旧功放板，也不要接压力片。临时高亮最多 60 秒，随后回中档或更低。外供时 RGB 发光预算最高 100 mA。

**首件用浮地双向电池模拟器。** 实物温升、保护板与充电终压配合仍待确认。先读[电芯接线与验收](hardware/lceda/assembly/charge.md)，J3 与 J5 不能短接。硬件、生产文件和固件需来自同一版。

## 历史版本与演示

后文保留早期版本的演示、试算和设计记录。v0.6.2 的装配、接线和固件操作以上方链接为准。

## 扬声器版演示

打开声音，听听单击和双击的区别，再让光环出个谜语、接着讲故事，或给聚会里的下一位玩家出道挑战题。

https://github.com/user-attachments/assets/bb5c0fc1-d2a4-476e-82e3-f879853cdb23

**00:20** 扬声器与功放 · **00:26** 离线提示音 · **00:28** 五种原有玩法 · **00:52** 按键对话 · **00:56** 三个 AI 互动示例

这段 84 秒的 3D 动画使用固件中的两种提示音。对话采用预设问题和 AI 生成的中文配音，实机效果仍待验证。[查看 4K 封面](video/Light-Ring-Voice-Cover-4K.png)

## v0.4 的扬声器与 AI 对话

在 v0.4 主板的 J12 接一块 [MAX98357A 功放板](hardware/speaker/README.md)，配一只 8 Ω、1 W 微型扬声器和[带出音槽的后盖](enclosure/product/speaker.md)。原有麦克风和前盖继续使用，整机厚度不变。

- **离线音效**。切换玩法和亮度时有两种不同的提示音。
- **按键对话**。启用[语音固件](firmware/README.md#扬声器与按键对话)后，点一下，再按住中心键。青灯亮起后说话，松手发送，蓝灯亮起时播放 AI 回答。需要 Wi-Fi 和[自建 HTTPS 网关](voice-gateway/README.md)，默认关闭。

[扬声器版整机 STEP](enclosure/product/output/step/light-ring-speaker.step) · [替换后盖 STL](enclosure/product/output/stl/rear-speaker.stl) · [接线和安装图](enclosure/product/preview/speaker.svg)

## v0.4 设计演示

原版 48 秒的 3D 动画展示了整机拆解、三圈灯阵和五种玩法。

https://github.com/user-attachments/assets/15e311f3-0c2f-47d4-be48-a42e74c8d121

[![Light Ring 整机灯效示意，未经光学仿真](enclosure/product/preview/assembled.png)](enclosure/product/README.md)

[原版整机 STEP](enclosure/product/output/step/light-ring.step) · [原版打印清单](enclosure/product/README.md#打印清单) · [爆炸装配图](enclosure/product/preview/exploded.png) · [背面视图](enclosure/product/preview/back.png)

## v0.4 时期的项目进展

| 模块 | 当前进展 | 下一步 |
|---|---|---|
| [整机方案设计](docs/system-design.md) | v0.4 已记录 PCB 布局带来的尺寸和电路调整 | 用实物核对电池尺寸与整机空间 |
| [硬件](hardware/README.md) | [KiCad 四层板](hardware/light-ring.kicad_pro) DRC、ERC 均为零错误、零警告，默认贴装 219 位 | [首板评审](hardware/reports/prototype-review.md)建议先做工程样板，复核 USB、充电温度和贴装工艺 |
| [固件（ESP-IDF）](firmware/README.md) | 已实现五种玩法、传感器驱动、电源管理和主机测试 | 上板核对灯链、传感器轴向、功耗与唤醒 |
| [音效与语音](hardware/speaker/README.md) | 功放板电气和布线检查、后盖装配检查、固件构建及网关模拟测试通过 | 打样前确认扬声器电感，实测音量、温升、指南针偏差和联网对话 |
| [整机结构](enclosure/product/README.md) | 已按 v0.4 与现有 PCB 建立参数化模型，前后盖、按键帽和隔光架已通过几何检查 | 实测电池和紧固件，打印试装，核对串光、按键与 USB-C 开口 |
| [扩散样片与按键试配件](enclosure/README.md) | 18 个测试用 STL 和预览图 | 先测扩散板厚度与气隙，再将按键试配结果代入整机参数 |

v0.6.2 的[固件坐标函数](firmware/components/core/src/ring.c)已按外圈标称半径 **34 mm** 计算。D127、D128 为避开 USB 插座做了局部调整，实际位置见[贴装核对表](hardware/lceda/verification/placements.csv)。
