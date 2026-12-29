# 在本机重建 v0.6.10 影片

主片、竖版和两张 4K 静帧直接从装配坐标渲染。轻量版从主片每两帧取一帧，保留章节边界。只看成片请回到[影片页](README.md)。

## 准备工程

使用包含本版 [结构与光学数据](../../enclosure/product/v0.6.10/)、[固件核心](../../firmware/components/core/)、[嘉立创生产文件](../../hardware/lceda/)和 [Gerber 解析程序](../../docs/power-v0.6.10/)的完整仓库。本机需要 Apple Metal 图形设备、Clang、苹方、Avenir Next、Helvetica Neue、uv、FFmpeg 和 ffprobe。FFmpeg 需支持 libx264。生成本次成片使用 Python 3.12.10、Apple Clang 21 和 FFmpeg 8.0.1。

以下命令从仓库根目录执行。优先读取封闭底座的装配网格。已有离线包也可将 SCENE 直接设为包内的 `assembly-mesh/scene`。仅在两个位置均无装配网格时才从 CAD 源码重新生成。打印用 STL 的方向和卡扣状态不同，不能替代装配网格。

```sh
set -e
D=video/v0.6.10
M=enclosure/product/v0.6.10
W="$(mktemp -d)"
mkdir -p "$W/maps" "$W/fields"
SCENE="$M/assembly-mesh/scene"
if [ ! -f "$SCENE/scene.json" ]; then
    SCENE=assembly-mesh/scene
fi
if [ ! -f "$SCENE/scene.json" ]; then
    SCENE="$W/scene"
    uv run "$M/design.py" --scene "$SCENE" --meshes-only
fi
uv venv --python 3.12 "$W/env"
P="$W/env/bin/python"
uv pip install --python "$P" numpy==2.6.0 scipy==1.18.1 pillow==13.0.0 shapely==2.2.0
export PYTHONDONTWRITEBYTECODE=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$P" "$D/board_maps.py" --scene "$SCENE/scene.json" --out "$W/maps"
"$P" "$D/fields.py" --bake "$W/fields/fields.npz"
"$P" "$D/produce.py" build --work "$W"
"$P" "$D/produce.py" stills --raw "$SCENE" --work "$W"
"$P" "$D/produce.py" render --raw "$SCENE" --work "$W"
"$P" "$D/produce.py" mux --work "$W"
"$P" "$D/produce.py" inline --work "$W"
"$P" "$D/produce.py" render --vertical --raw "$SCENE" --work "$W"
"$P" "$D/produce.py" mux --vertical --work "$W"
"$P" "$D/verify.py" --raw "$SCENE" --work "$W"
cp "$D/"*.zh-CN.srt "$W/out/"
printf '%s\n' "$W/out"
```

成片、两张 PNG 和核验摘要写入 `$W/out`。两份中文 SRT 是随镜头编写的文本源，核验时直接读取本目录的文件。单独重拍横版分解镜头可在横版 `render` 命令中增加 `--only 2`，随后重做横版 `mux`、`inline` 和媒体核验。修改固件、光学或声音输入后，先重新生成灯效缓存。

## 复核现有成片和制作网页图

只复核仓库中的影片时，前面准备步骤执行到灯效缓存生成即可。保留同一个终端窗口，执行以下命令。核验记录只写入临时目录，原有影片和发布清单不会更改。

```sh
"$P" "$D/verify.py" --raw "$SCENE" --work "$W" --output "$D" --check
```

发布页的横版首图与分解图按 4K 静帧缩小。竖版海报取 1.1 秒处。以下命令在临时目录生成三张 JPEG。发布脚本读取仓库内同名的网页图片。

```sh
mkdir -p "$W/posters"
for name in cover exploded; do
    ffmpeg -nostdin -y -loglevel error -i "$D/Light-Ring-v0.6.10-$name-4K.png" -vf scale=2208:-2:flags=lanczos -q:v 2 -frames:v 1 -update 1 "$W/posters/$name-v0.6.10.jpg"
done
ffmpeg -nostdin -y -loglevel error -ss 1.1 -i "$D/Light-Ring-v0.6.10-short.mp4" -vf scale=810:-2:flags=lanczos -q:v 2 -frames:v 1 -update 1 "$W/posters/short-v0.6.10.jpg"
```

## 画面和声音的来源

1. [studio.py](studio.py) 对照 [checks.json](../../enclosure/product/v0.6.10/output/checks.json) 逐一检查 47 组装配网格和场景文件。[board_maps.py](board_maps.py) 从 v0.6.10 生产包读取顶底铜层、丝印、阻焊开窗与钻孔。两面均使用同一套板坐标，分别核对 76 个灯位、4 个安装孔和麦克风孔。
2. [stimulus.c](stimulus.c) 在主机调用固件核心，输入为 3.90 V 电池、两路 25 °C 板温和中档设置，步长 10 ms。每 20 ms 输出一帧限流后的 RGB 码值。氛围灯使用摇晃检测切到呼吸效果。指南针使用固定校准场，外部供电、语音和扬声器均关断。
3. [fields.py](fields.py) 读取 [nominal.npz](../../enclosure/product/v0.6.10/optics/data/nominal.npz)，采用**扩散假设下的相对光场**。每灯 192,000 个发射样本。取正面半角 30° 内出光，按每灯发射数归一化，在 0.25 mm 像素网格上以 σ = 0.60 mm 平滑，按 RGB 码值线性叠加。光场覆盖 84 × 84 mm，沿真实坐标映射到透光盖与键帽。8001 树脂光学常数仍待实测。摄影布光、曝光、景深和辉光会影响成片，定量比较请查看[光学仿真](../../enclosure/product/v0.6.10/optics/)。
4. [direction.py](direction.py) 和 [portrait.py](portrait.py) 分别定义横版与竖版运镜。[stage.mm](stage.mm) 与 [studio.metal](studio.metal) 通过 Metal 绘制几何、阴影、反射与景深。[typography.py](typography.py) 将标注投影到运动中的零件。分解距离只服务于辨认各层。
5. [本地配乐](soundtrack.m4a)为项目初版 48 秒影片的纯音乐。横版直接复用 AAC 音频包，竖版取第 14–42 秒并加淡入淡出。将配乐第 24–32 秒转为单声道 32 kHz PCM，交给固件的声音电平处理逻辑。竖版第 10–15.50 秒使用相同时间位置的配乐。图中的音量条是画面说明，设备不播放这条配乐。

## 校验输出

[verify.py](verify.py) 全解码三版音视频，检查帧数、时间戳、章节关键帧、编码、色彩、MP4 快速起播、意外暗帧和长时间静帧。逐个核对影片标题、章节和字幕中的版本号。再由正式 Gerber 独立重建两张板面纹理，并从固件和光学原始数据重算 1,800 帧激励，逐项与拍摄缓存比对。核对主片 AAC 包摘要，并分别检查轻量版及竖版与输入音频的相关性。再用 CPU 独立投影灯位，与解码画面比较空间分布和颜色。横版和轻量版各抽 45 帧，竖版抽 28 帧，每帧 76 个位置。指向误差只用来发现画面与模拟场不一致，不能据此判断硬件精度。

为避免旧缓存误用，单独运行媒体核验也需要同版固件、制造数据、Python 依赖和 C 编译器。本次核验数据与文件摘要见 [release.json](release.json)。更换图形设备、字体、图片库或编码器会改变输出字节。装配清单或光学输入摘要变化时，应先核实其版本和来源。
