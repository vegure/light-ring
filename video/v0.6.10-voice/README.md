# Light Ring v0.6.10 · 英语语音演示版

**[播放 58 秒横版](https://vegure.github.io/light-ring/#product) · [只看 10 秒英文问答](https://vegure.github.io/light-ring/media/voice-v0.6.10.mp4) · [38 秒竖版](https://vegure.github.io/light-ring/media/short-v0.6.10-voice.mp4) · [算力仿真](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=record&load=loaded)**

[![Light Ring 三圈彩虹光环，点击播放含英文对话的演示片](../../docs/industrial-design/site/cover-v0.6.10.jpg)](https://vegure.github.io/light-ring/#product)

**Can a rainbow be a full circle?**<br>
*Yes! You can sometimes see the whole ring.*

影片保留了[原片](../v0.6.10/README.md)的整机分解、主板、热设计和五种玩法。在指南针与片尾之间，加入 10 秒按键对话。问答使用两段合成英文录音，画面有英文原句与中文译文，播放器还可切换全片中英文字幕。

| 片段 | 横版 | 竖版 | 交互与灯效 |
| --- | ---: | ---: | --- |
| 可选语音 | 44.0 s | 25.4 s | 轻点中心键，第二次按住。按键轮廓显示触点与保持过程。 |
| 录音 | 45.0 s | 26.4 s | 内圈青色亮弧，提问者用英语说话。 |
| 松开发送 | 47.8 s | 29.2 s | 等待时为琥珀色，片中等待时长为剪辑设定。 |
| 收听回答 | 49.0 s | 30.4 s | 内圈蓝色，播放英文回复。 |
| 恢复灯效 | 53.4 s | 34.8 s | 返回彩虹氛围，随后接回原片片尾。 |

默认装配有麦克风和板载功放，未配扬声器。[语音选配](../../firmware/README.md)还需合适的扬声器、2.4 GHz 天线、启用并配置语音固件及[问答网关](../../voice-gateway/README.md)。示例由主机模拟状态回报。没有实机录音、扬声器试听、联网调用或云端响应测速。此演示也不代表设备支持任意语音控制灯效。

## 播放与字幕

| 文件 | 规格 | 片长 | 字幕 |
| --- | --- | ---: | --- |
| [横版主片](Light-Ring-v0.6.10-voice.mp4) | 1920 × 1080，50 fps，32.78 MB | 58 s | [简中](Light-Ring-v0.6.10-voice.zh-CN.srt) · [English](Light-Ring-v0.6.10-voice.en.srt) |
| [轻量横版](Light-Ring-v0.6.10-voice-inline.mp4) | 1280 × 720，25 fps，8.73 MB | 58 s | 与横版主片共用 |
| [竖屏短片](Light-Ring-v0.6.10-voice-short.mp4) | 1080 × 1920，50 fps，18.97 MB | 38 s | [简中](Light-Ring-v0.6.10-voice-short.zh-CN.srt) · [English](Light-Ring-v0.6.10-voice-short.en.srt) |
| [单独问答](Light-Ring-v0.6.10-voice-excerpt.mp4) | 960 × 540，25 fps，363 KB | 10 s | 画面保留中英对照 |

四个文件都采用 H.264、BT.709、YUV 4:2:0 和前置索引，支持渐进播放。三部完整影片含 48 kHz 双声道 AAC，保留原有章节并新增英语语音章节。独立问答截取主片 44 至 54 秒，使用 48 kHz 单声道 AAC。轻量版和独立问答采用单线程视频编码，避免并行码率控制造成重复编码差异。浏览器若禁止有声自动播放，[章节入口](https://vegure.github.io/light-ring/#voice)会提供一次点击开播。

[原版横屏 48 秒](https://vegure.github.io/light-ring/media/promo-v0.6.10.mp4) · [原版竖屏 28 秒](https://vegure.github.io/light-ring/media/short-v0.6.10.mp4) · [4K 封面](../v0.6.10/Light-Ring-v0.6.10-cover-4K.png) · [4K 分解图](../v0.6.10/Light-Ring-v0.6.10-exploded-4K.png) · [原 Release](https://github.com/vegure/light-ring/releases/tag/v0.6.10)

## 如何制作

- [三维镜头](render/README.md)读取装配、按键行程、PCB 和逐灯光场。分别用横竖两台虚拟相机渲染。灯效由固件 C 逻辑每 10 ms 推进，再按 50 fps 采样。亮度与树脂扩散均为模拟。
- [动态图形](overlay.py)跟随每帧键心轨迹绘制按压提示。波形由最终对白的短时均方根计算。它用于解释声音，不代表实物麦克风或扬声器的频率响应。
- 两个合成声部由 Sound 生成，选取清楚的提问和回答片段，经过裁切、均衡与音量匹配，合成 10 秒单声道 PCM。仓库只提供剪辑所需的成品对白。配乐沿用项目原片，[剪辑脚本](edit.py)把原片中的伴奏片段降到较低电平并做交叉淡化。
- [字幕脚本](captions.py)保留原有中文时码，将片尾后移 10 秒，添加交互时码和逐条英文译文。网页把交互字幕放在画面上方以避开下方说明。
- [算力回放](../../docs/compute-v0.6.10/README.md)独立设置较长的录音和播放窗口，便于稳定统计，不能用影片剪辑时长推算运算开销。

## 从仓库复现

只校验成片时需要 Python 3.12、NumPy、SciPy、Pillow、FFmpeg 和 ffprobe。重新渲染还需 macOS、Metal、系统字体、Clang 与[镜头依赖](render/README.md)。在仓库根目录执行，无需语音服务或任何私有录音。

```sh
set -e
D=video/v0.6.10-voice
python3 -B "$D/captions.py"
python3 -B "$D/verify.py"
W="$(mktemp -d)"
export PYTHONDONTWRITEBYTECODE=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B "$D/render/render.py" prepare --work "$W"
python3 -B "$D/render/render.py" movie --work "$W" --batch final
python3 -B "$D/render/render.py" movie --work "$W" --batch final --vertical
python3 -B "$D/render/verify.py" --work "$W" --batch final
python3 -B "$D/edit.py" --decor "$W/final" --out "$W/finished"
python3 -B "$D/captions.py" --out "$W/subtitles"
python3 -B "$D/verify.py" --films "$W/finished" --subtitles "$W/subtitles"
```

[核验脚本](verify.py)完整解码并检查帧数、时间戳、关键帧、色彩阶段、保留镜头的缩图差异、原声与两句对白的对齐，以及字幕和文件摘要。[核验记录](checks.json)覆盖四个文件。三部完整影片合计 6,250 帧，其中原片 5,000 帧，新增 1,250 帧。独立问答另有 250 帧。脚本将其与主片同一段的隔帧缩图和单声道混音比对，检查灯效顺序及音频偏移。不同的渲染器、字体和编码器允许有像素与码流差异，重新编码时按内容校验。

[返回 Light Ring](../../README.md)
