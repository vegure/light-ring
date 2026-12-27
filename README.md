# Light Ring

三圈光，五种玩法。直径 80 mm 的掌上灯盘由 ESP32-S3 驱动 76 颗 RGB 灯珠，能随音乐起伏，也能当水平仪、转盘和指南针。

**结构 v0.6.6** · **主板与固件 v0.6.2**　 [下载本版](https://github.com/vegure/light-ring/releases/tag/v0.6.6) · [结构与装配](enclosure/product/v0.6.6/README.md) · [完整工程](https://github.com/vegure/light-ring/tree/v0.6.6) · [历史版本](video/history/README.md)

## 宣传片 · 84 秒

https://github.com/user-attachments/assets/04adb70e-717a-49e1-a3dc-62dfa1c2a855

打开声音可听提示音和对话。**00:09** 看整机分解，**00:16** 看主板正反面，**00:28** 开始演示呼吸灯、音乐律动、水平仪、转盘和指南针，**00:52** 进入选装语音互动。

[播放 30 秒竖版](video/v0.6.6/README.md#竖屏短片) · [下载 1080p](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6.mp4) · [下载 4K 母片](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-4K.mp4) · [中文字幕](video/v0.6.6/Light-Ring-v0.6.6.zh-CN.srt) · [影片与制作说明](video/v0.6.6/README.md)

## 通风版结构 · v0.6.6

[![Light Ring v0.6.6 通风版爆炸图。从灯面到背面依次为暗扣上盖、透光键帽、导音管、隔光上环、四耳下架、主板、电池和底座，图中拉大了装配间距。](video/v0.6.6/Light-Ring-v0.6.6-exploded-4K.png)](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-exploded-4K.png)

[下载 4K 爆炸图](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-exploded-4K.png) · [播放装配与拆盖视频（4 分 23 秒）](enclosure/product/v0.6.6/film/README.md) · [下载可旋转的三维装配图](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-3D.zip)

四颗 **M2×12 黄铜半圆头内六角螺钉**从灯面穿过下架小耳、绝缘垫圈和主板，拧入底座背面的六角螺母，无需截短。连续隔光上环由四片软垫支承。用三片起盖片松开暗扣，即可拆盖，主板仍固定在底座上。

| 想做什么 | 从这里开始 |
| --- | --- |
| 看装配与剖面 | 解压 [3D 预览](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-3D.zip)，用浏览器打开其中的 HTML。也可解压[结构整包](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-kit.zip)，从 `index.html` 进入分步影片、四孔选配和光学演示 |
| 量尺寸、改结构 | [STEP 包](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-step.zip)含通风、封闭和扬声器三种总装及单件。[装配公差与干涉](enclosure/product/v0.6.6/fit.md) · [参数化源文件](https://github.com/vegure/light-ring/tree/v0.6.6/enclosure/product/v0.6.6) |
| 打印首件 | [STL 包](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-print.zip)含试片、四孔托具和起盖片。[试打卡](enclosure/product/v0.6.6/print.txt) · [五套采购表](enclosure/product/v0.6.6/procurement/README.md) · [首件记录表](enclosure/product/v0.6.6/trial.csv) |
| 核对电路和程序 | [嘉立创 EDA 与生产文件](https://github.com/vegure/light-ring/tree/v0.6.6/hardware/lceda) · [ESP-IDF 固件与测试](https://github.com/vegure/light-ring/tree/v0.6.6/firmware) · [功耗与温升估算](https://github.com/vegure/light-ring/tree/v0.6.6/docs/power-v0.6.2) |

## 样机状态

影片使用本版装配模型、固件灯效和[光学仿真](enclosure/product/v0.6.6/optics/README.md)。三段对话是预设演示。实机语音需要扬声器、语音固件、Wi-Fi 和[自建网关](https://github.com/vegure/light-ring/tree/v0.6.6/voice-gateway)。实际发光、装拆寿命、录放音和温升仍待首件验证。

- **拿对版本。** `main` 汇集新版结构和影像，早期 KiCad 与固件目录保留作历史参考。复现本版请检出 [v0.6.6 标签](https://github.com/vegure/light-ring/tree/v0.6.6)，后续电子工程在 [eda/lceda-v0.6](https://github.com/vegure/light-ring/tree/eda/lceda-v0.6)。先试打一套通风版，不要给旧底座换装长螺钉。
- **首次通电。** 使用浮地双向电池模拟器。603450 电池采用参考包络，实物保护板与充电终压仍要核对。[电池接线与验收](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md)要求 J3 与 J5 分开。板载功放已占用 J12 的部分引脚，勿再接旧功放板或压力片。
- **温控。** J6/J7 接 U2 顶面的 [100 kΩ 探头 RT2](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md)。高亮最多 60 秒，随后回到中档或更低。外供时 RGB 发光预算上限为 100 mA。
