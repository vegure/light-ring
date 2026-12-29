# Light Ring · v0.6.7 宣传片

**[在线播放 84 秒宣传片](https://vegure.github.io/light-ring/media/promo-v0.6.7.mp4)** · [竖版 30 秒](https://vegure.github.io/light-ring/media/short-v0.6.7.mp4) · [热模型影片](https://vegure.github.io/light-ring/thermal/v0.6.7/#film) · [历史演示](../history/README.md)

[84 秒横版](Light-Ring-v0.6.7.mp4) · [84 秒轻量版](Light-Ring-v0.6.7-inline.mp4) · [30 秒竖版](Light-Ring-v0.6.7-short.mp4) · [中文字幕](Light-Ring-v0.6.7.zh-CN.srt) · [4K 封面](Light-Ring-v0.6.7-cover-4K.png) · [4K 分解图](Light-Ring-v0.6.7-exploded-4K.png)

[![三圈光，五种玩法。Light Ring v0.6.7，外径 84 mm，结构渲染与灯效仿真](Light-Ring-v0.6.7-cover-4K.png)](https://vegure.github.io/light-ring/media/promo-v0.6.7.mp4)

**本片根据装配模型、固件和逐灯光场制作。** 画面展示通风版与选装扬声器版的设计。树脂外观、实际亮度、扬声器表现和按键手感都还需首件验证。三个对话场景使用预设音轨。

## 在哪一秒看什么

| 横版时间 | 画面 |
| --- | --- |
| 00:00 | 灯面微距、USB-C 充电口和中心键 |
| 00:08.80 | 三点暗扣上盖与双层隔光件展开。暂停在 00:13.68 可看清四片软垫与紧固件 |
| 00:16.12 | 三圈共 76 颗 RGB 灯珠。镜头翻到主板背面，定位 U15 |
| 00:20 | 板载 MAX98357A 功放、选装扬声器及五道出音槽 |
| 00:26 | 单击换玩法，双击调亮度 |
| 00:28 和 00:32 | 氛围灯与音乐律动 |
| 00:40、00:44 和 00:48 | 水平仪、转盘与指南针 |
| 00:51.60 | 从氛围模式进入选装按键对话 |
| 00:56、01:04 和 01:12 | 星空猜谜、故事接龙和聚会挑战 |
| 01:20 | 彩虹灯效 |

竖版单独设计了运镜与上下分解画面，00:05.44 可暂停看结构。五种玩法从 00:08.20 开始。要看选装扬声器和语音演示，请打开横版。

## 结构和材料

![三点暗扣、四片软垫、上下隔光件、主板、参考电池和通风底座的分解图](Light-Ring-v0.6.7-exploded-4K.png)

[通风版](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/README.md) 外径 84 mm，按[嘉立创 SLA 选材清单](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/production/five.csv)表现原面树脂。上盖与键帽用 8001 半透明，连续上环与四耳下架用 9600 哑光白，底座用 JLC Black 黑色。模型保留三条宽 3.40、厚 1.50 mm 的直弹臂。四片软垫粘在上环下方，压在下架平座上，含胶自由厚度 2.00 mm，合盖名义厚度 1.65 mm。

分解镜头拉开了零件间距，螺钉只沿轴向移动。实装需用四孔托具。603450 电池仅示意参考包络，选装扬声器按机电包络表现。装配顺序和试装要求见[结构说明](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/README.md)。

## 画面和声音的依据

- 影片采用通风版 35 组与扬声器版 40 组装配网格，逐件校验 [SHA-256](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/output/motion.json)。[四层主板 v0.6.2](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/README.md) 双面贴图来自同版 Gerber 铜层、丝印、阻焊开窗和钻孔。翻转主板时保持板坐标不变。
- 按键、加速度、角速度、磁场与声音输入在[固件核心](https://github.com/vegure/light-ring/tree/v0.6.6/firmware/components/core)中回放。灯光取限流后的 RGB 码值。音乐律动以横版第 32–40 秒的原混音作为理想麦克风输入。指南针用模拟校准磁场，实物需校准，仅供娱乐。
- [逐灯光场](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/optics/README.md)覆盖 84 × 84 mm。每颗灯按各自的发射样本数归一化，取正面半角 30° 内的出光，逐帧叠加并按真实坐标投到上盖与键帽。扬声器版沿用同一前盖和灯位的通风版光场。尚无这批树脂的实测散射参数。片中另有摄影布光、景深和辉光，定量比较请看[光学报告](https://github.com/vegure/light-ring/blob/main/enclosure/product/v0.6.7/optics/README.md)。
- 横版保留[原项目音轨](https://github.com/vegure/light-ring/blob/v0.6.6/video/v0.6.6/soundtrack.m4a)，竖版取第 22–52 秒并淡入淡出。提示音需要扬声器和相应固件。语音功能另需天线、Wi-Fi、语音固件和自建 HTTPS 网关，详见[固件说明](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/README.md)。影片中的回答内容和等待时间仅用于演示。

[媒体核查记录](release.json)包含文件摘要和解码检查结果。横版和竖版分别为 1920 × 1080 和 1080 × 1920，每秒 50 帧。轻量版保留横版的 16 章，1280 × 720，每秒 25 帧。视频均使用 H.264、BT.709 与 48 kHz 双声道 AAC，横版和轻量版共用一份外置中文字幕。
