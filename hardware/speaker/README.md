# J12 单声道功放板

[KiCad 10 工程](speaker.kicad_pro) · [原理图](speaker.kicad_sch) · [双层 PCB](speaker.kicad_pcb) · [贴片 BOM](bom.csv) · [后盖与走线](../../enclosure/product/speaker.md) · [固件设置](../../firmware/README.md)

在 Light Ring v0.4 主板背面 J12 引出六根线。MAX98357A 驱动一只 8 Ω 扬声器，原有 ICS-43434 继续收音。只做离线音效时打开 `LR_SPEAKER` 即可。语音对话另开 `LR_VOICE` 并配置网关。**目前仅通过设计检查，尚未打样或试听。**

## 焊线

下图为功放板元件面，左边六个输入焊盘从上到下为 J1.1–6，右边两个输出为 J2.1–2。方形焊盘是各自的 1 脚。断电后按丝印和焊盘号接线。

![功放板元件面。左侧从上到下为 WS、BC、DI、E、G、V，右侧上负下正。](board.png)

| 功放板焊盘 | 丝印 | 另一端 | 信号 |
|---|---|---|---|
| J1.1 | WS | 主板 J12.6 | GPIO37，LRCLK |
| J1.2 | BC | 主板 J12.5 | GPIO36，BCLK |
| J1.3 | DI | 主板 J12.7 | GPIO38，ESP32 数据输出 |
| J1.4 | E | 主板 J12.8 | GPIO47，高电平启用左声道，低电平关断 |
| J1.5 | G | 主板 J12.2 | GND |
| J1.6 | V | 主板 J12.10 | VSYS，约 3.0–4.4 V |
| J2.1 | − | 扬声器负极 | OUTN |
| J2.2 | + | 扬声器正极 | OUTP |

**装入后盖时将图中功放板旋转 180°**。按[装配图](../../enclosure/product/preview/speaker.svg)的方向看，USB-C 朝下，右侧 J1 自上而下为 J1.6（VSYS）、J1.5（GND）、J1.4（EN）、J1.3（DIN）、J1.2（BCLK）、J1.1（LRCLK），左侧 J2 上正下负。主板 J12.1 是 3V3，不给功放供电。J12.1、3、4、9 均留空。上电前用通断档复核 VSYS 和 GND。

**J2 为全桥差分输出，两根线都不能接地**，也不能把接地示波器的地夹接到任一端。两线并拢或轻绞，远离麦克风和天线。测量输出用差分探头。

## 备料与电路

- 功放板 16 × 12 × 1.0 mm，六个贴片全在正面。J1、J2 是无锡膏开窗的裸焊盘。另备一只 [Same Sky CMS-160903-18SP-X8](https://www.sameskydevices.com/product/resource/cms-160903-18sp-x8.pdf)（16 × 9 × 3 mm，8 Ω，额定 1 W）、绝缘软线、薄绝缘胶和振膜周边密封垫。
- U1 用 MAX98357AETE+T（Philips I²S）。B 版的串行格式为左对齐。按 [ADI 90-0031 Rev C](https://mds.analog.com/api/public/content/90-0031.pdf) 制作 T1633+4 封装，中心 1.23 mm 方形散热焊盘接 GND，分四窗印膏。[外形模型](T1633-4.step)只表示本体和 1 脚标记。
- R1 为 100 kΩ 上拉至 VSYS，选择最低档 +3 dB。主板 R31–R34 各串 100 Ω，扩展板 R2 再给 SD_MODE 串 2 kΩ，R3 用 10 kΩ 下拉，GPIO47 悬空时功放关断。电阻选 ±1%。C1 为 100 nF、C2 为 10 µF，均选 ≥10 V X5R/X7R。C2 优先选薄型 0805，核对直流偏压下的有效容量。板、焊点、导线与胶合计限高 2.6 mm。
- [ADI 数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf)第 15、17–19、28、33 页给出引脚、启停、增益、去耦及负载要求。无滤波输出要求扬声器串联电感 **>10 µH**。所选单元的数据表未列电感，打样前向供应商确认或实测。1 W 是单元额定值，实际输出受 VSYS、增益及固件音量限制。

## 复核和首板测试

在仓库根目录执行 `python3 hardware/speaker/check.py`。可用环境变量 `KICAD_CLI` 指定 KiCad 10 命令行程序。脚本在临时目录重跑 [ERC](reports/erc.rpt) 和 [重新铺铜 DRC](reports/drc.rpt)，比对两张原理图、35 个功放板引脚、贴片 BOM 和固件 GPIO。当前 ERC、DRC、未连接和原理图差异均为零。主板与小板需分别导出制板文件。

1. 遵循[主板首板评审](../reports/prototype-review.md)，先断开电芯，使用限流电源和电池模拟器。确认上电、复位、翻面静音和深睡时功放关断。先验证时钟与电平，再断电接扬声器。
2. 观察 Philips I²S 的 48 kHz LRCLK、1.536 MHz BCLK、每帧两个 16 位槽，左右样本相同。固件将 24 kHz 单声道数据插值到 48 kHz，先建立时钟再拉高 GPIO47，随后送 15 ms 静音。停止时先拉低 GPIO47 再停时钟。检查启动爆音、首字丢失和播放结束后的回声。
3. 主板 J12.10 与 J12.2 引出段线宽分别为 0.40 和 0.25 mm。实测 Wi-Fi 发射、灯效与播放叠加时的 VSYS、3V3 跌落、电池电流和温升。按实际电芯及电源路径限制调整音量和 LED 预算。检查扬声器磁体对指南针的影响，装好后重新校准并测量方向误差。
