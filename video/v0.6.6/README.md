# Light Ring · v0.6.6 宣传片

> 旧版 Ø80 mm 影片，现版请看 [v0.6.7 宣传片](../v0.6.7/README.md)。

[横版主片 · 84 秒](#横版主片) · [影片与配图整包](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-promo.zip) · [4K 母片](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-4K.mp4) · [4K 封面](Light-Ring-v0.6.6-cover-4K.png) · [4K 爆炸图](Light-Ring-v0.6.6-exploded-4K.png) · [历史版本](../history/README.md)

## 竖屏短片

https://github.com/user-attachments/assets/9532f268-d855-4ec0-975e-2ecf69efdf96

竖版采用独立运镜和上下展开的结构图，保留主板及五种玩法。00:02.40 开始分解，00:05.44 可暂停看全貌，00:10 进入音乐律动。[下载 30 秒竖版](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-short.mp4)

## 横版主片

https://github.com/user-attachments/assets/04adb70e-717a-49e1-a3dc-62dfa1c2a855

[下载 84 秒横版](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6.mp4) · [中文字幕](Light-Ring-v0.6.6.zh-CN.srt) · [装配与拆盖视频](../../enclosure/product/v0.6.6/film/README.md)

两支影片均使用 H.264、每秒 50 帧、BT.709 和 48 kHz 双声道 AAC。横版 1920 × 1080，竖版 1080 × 1920。3840 × 2160 母片与横版同剪辑。成片已含中文文案和对话，外置 SRT 供字幕编辑或无障碍播放。

## 看点

| 横版时间 | 画面 |
| --- | --- |
| 00:00 | 灯面微距、整机、USB-C 与中心按键 |
| 00:08.80 | 普通通风版结构分解，约第 12–15 秒可暂停看标注 |
| 00:16.12 | 正面三圈 76 颗灯珠，随后翻至板背 U15 |
| 00:20 | 板载 MAX98357A 功放、选装扬声器及五道出音槽 |
| 00:26 | 单击切换玩法、双击调亮度 |
| 00:28 / 00:32 | 呼吸灯和音乐律动 |
| 00:40 / 00:44 / 00:48 | 水平仪、转盘、指南针 |
| 00:51.60 | 从氛围模式进入选装按键对话 |
| 00:56 / 01:04 / 01:12 | 星空猜谜、故事接龙、聚会挑战 |
| 01:20 | 整机彩虹灯效 |

## 画面依据

- [结构 v0.6.6](../../enclosure/product/v0.6.6/README.md) 的通风版 35 组、扬声器版 40 组装配网格均对照 [motion.json](../../enclosure/product/v0.6.6/output/motion.json) 的 SHA-256。四颗 M2×12 螺钉由灯面穿过下架小耳、PA66 垫圈和主板，锁入底装六角螺母。四片压垫位于隔光上环下方，支承于下架平座。上盖三处暗扣随分离释放。
- 横、竖版分解镜头都拉开了层间距离。螺钉只作轴向分离，电池采用 603450 参考包络，扬声器外观按机电包络示意。实际装拆顺序见[分步装配影片](../../enclosure/product/v0.6.6/film/README.md)。
- [PCB v0.6.2](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/README.md) 的三维装配模型与同版 Gerber 铜层、丝印、阻焊开窗和钻孔数据叠合。贴图保持板坐标，背面通过翻板观察。器件外观、金属光泽及油墨颜色为渲染表现。
- [固件核心](https://github.com/vegure/light-ring/tree/v0.6.6/firmware/components/core) 在本机回放按键、声音、加速度、角速度与磁场输入，得到 D101–D176 的限流 RGB 结果。音乐律动以主片第 32–40 秒混音作理想麦克风输入，竖版第 10–15.5 秒对应同一音轨位置。图中的频谱装饰、方位刻度、按压提示与小场景属于画面说明。
- [光学模型 v0.6.6](../../enclosure/product/v0.6.6/optics/README.md) 为每颗灯提供朝前 30° 接收锥内的出光分布。按 LED 各自发射样本数归一化后逐帧叠加，再按实际 XY 坐标投到磨砂前盖和透光键帽。保留导音管附近的亮度变化。扬声器版沿用相同前壳和灯位的通风版出光结果。
- Metal 渲染使用灯光、阴影、景深、辉光和显示曲线。成片展示灯色和空间变化，不能用来读出实物照度、斜视亮度、材料透射率、串光量或磁北指向精度。实物表现仍待样机确认。
- 横版沿用原片的完整 AAC 音轨，已原样封装为 [soundtrack.m4a](https://github.com/vegure/light-ring/blob/v0.6.6/video/v0.6.6/soundtrack.m4a)，复现时无需原片。竖版取其中第 22–52 秒并淡入淡出。全部画面重新制作。三段对话为预设演示，选装扬声器、语音固件、Wi-Fi 和自建 HTTPS 网关的条件见[固件说明](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/README.md)。未进行实机录放音、联网或时延测试。

## 复现和检查

复现时请使用 [v0.6.6 完整工程](https://github.com/vegure/light-ring/tree/v0.6.6)，其中包含生成脚本、电子工程和基准数据。

使用装有 Apple Metal、Clang、苹方、Avenir Next、FFmpeg（含 libx264）、ffprobe 和 uv 的 Mac。在仓库根目录执行下列命令。场景输出目录需为新路径。手头已有两份对应装配网格时，可直接使用已有的 `scene` 与相邻的 `scene-speaker`。不使用翻至打印方向的单件 STL。

```sh
D=video/v0.6.6
M=enclosure/product/v0.6.6
W="$(mktemp -d)"
mkdir -p "$W/fields" "$W/maps"
uv run "$M/mount.py" "$W/scene" --variant vent
uv run "$M/mount.py" "$W/scene-speaker" --variant speaker
uv run "$D/board_maps.py" --scene "$W/scene/scene.json" --out "$W/maps"
uv run "$D/fields.py" --bake "$W/fields/fields.npz"
uv run "$D/cues.py" --bake "$W/fields/cues.npz"
uv run "$D/produce.py" build --work "$W"
uv run "$D/produce.py" stills --raw "$W/scene" --work "$W"
uv run "$D/produce.py" render --raw "$W/scene" --work "$W"
uv run "$D/produce.py" mux --work "$W"
uv run "$D/produce.py" share --work "$W"
uv run "$D/produce.py" render --vertical --raw "$W/scene" --work "$W"
uv run "$D/produce.py" mux --vertical --work "$W"
uv run "$D/verify.py" --raw "$W/scene" --work "$W"
```

结果位于 `$W/out`。渲染可用 `--only 2` 重制横版结构分解一章，之后重新合并与转码。原声、固件、PCB 或结构变动时需重建对应的输入缓存。

[交付核查记录](release.json) 列出文件摘要、时长、章数、帧数和抽检结果。核查对三支 MP4 全部解码，逐包检查时间，确认每章以关键帧起播。另在横版各 50 帧、竖版 21 帧投影全部 76 个灯位，比较成片颜色分布和独立 CPU 光学预测。相似度只用于查错，不代表实物准确率。
