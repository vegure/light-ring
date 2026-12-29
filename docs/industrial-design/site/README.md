# 工业设计主页与数据来源

[查看在线主页](https://vegure.github.io/light-ring/) · [返回工程索引](../README.md)

站点由静态 HTML、CSS、原生 JavaScript 和项目文件生成。`main` 存放 v0.6.10 的工程和发布脚本，`gh-pages` 存放生成文件。标签页内的位号、价格和温度都在本地处理。没有用户账号、分析脚本或外部字体依赖。

## 在仓库根目录构建

要求 Python 3.12、NumPy 和结构包校验所需的[热模型依赖](../../thermal-assembly-v0.6.10/requirements.txt)。下面的命令只写入新临时目录，不会自动发布。运行前保留源树内已归档的检查文件和装配网格。

```sh
set -e
T="$(mktemp -d)"
M=enclosure/product/v0.6.10
H=docs/industrial-design
python3 hardware/lceda/check_v0610.py
python3 "$H/electronics/build_bom.py" hardware/lceda --check
python3 "$H/electronics/pricing/calculate.py" --check
python3 "$M/production/verify.py"
python3 "$M/release.py" --target "$T/kits"
python3 "$H/site/build.py" "$T/pages" "$T/kits"
python3 "$H/check_release.py" --pages "$T/pages"
cd "$T/pages"
shasum -a 256 -c checksums-v0.6.10.txt
python3 -m http.server 8000 --bind 127.0.0.1
```

[本地查看](http://127.0.0.1:8000/)。部署时把相同输出放到 gh-pages 发布目录，保留已有历史文件。脚本读取结构套件的 SHA256SUMS，只选择 STEP、SLA、Fitting 和检查报告。站点另从本版硬件核验清单提取 22 个原生工程文件和 6 个生产文件，分别打包为 EDA 和 production 两个 ZIP。完整离线套件可在本地生成，另含装配用网格和原始热时程，超过 Git 单文件大小限制。

## 内容来源

- [页面](index.html) · [交互逻辑](ring610.js) · [样式](ring610.css) · [生成程序](build.py)。HTML 需在生成目录运行。媒体路径相对站点，不依赖网站根路径。
- [主板示意图](../images/pcb.png)由[绘图程序](../electronics/board_views.py)读取本版 Gerber、钻孔与贴片坐标生成。按 `video/v0.6.10/board_maps.py` 安装依赖，运行 `python3 docs/industrial-design/electronics/board_views.py --out "$T/views"`。可用 `--font` 指定本机中文字体。图中的孔位按钻带显示，过孔是否开窗以阻焊层为准。
- [含英语问答的影片与字幕](../../../video/v0.6.10-voice/)是默认视频。横版和 [720p 轻量横版](https://vegure.github.io/light-ring/media/lite-v0.6.10-voice.mp4) 各 58 秒，竖版 38 秒。横版两种清晰度共用一套时间轴。这三版均配有简中、英文两种 WebVTT，由对应 SRT 转换。沿用原海报与分解图封面。[原版](../../../video/v0.6.10/README.md)的 48 秒与 28 秒影片和字幕仍按原地址发布，可在文件区展开。
- 带宽有限时，可打开播放器下方的[英语问答短片 · 10 秒](https://vegure.github.io/light-ring/media/voice-v0.6.10.mp4)，无需先加载整部影片。构建脚本原样复制[独立短片](../../../video/v0.6.10-voice/Light-Ring-v0.6.10-voice-excerpt.mp4)，当前为 363,378 字节。发布校验要求小于 800,000 字节。画面自带中英双语文字，无需单独的 WebVTT。
- [Agent 状态同步](https://vegure.github.io/light-ring/#agent)是独立的 40 秒概念动画。英文回复模拟电脑端播报，未接入实机固件，未读取真实账号。外圈 75% 和中圈 50% 分别举例显示本时段和本周的剩余额度。站点从[影片目录](../../../video/v0.6.10-agent/)复制 540p 轻量片、1080p 原片与封面，把简中和英文 SRT 转成顶部 WebVTT。轻量片使用原生播放控件，默认关闭字幕。打开链接只显示封面，点击播放或选择片段才开始。
- [物料](../electronics/bom.csv)、[坐标](../electronics/placements.csv)、[逐行用量与价格](../electronics/pricing/five.csv)和[打印件报价记录](../../../enclosure/product/v0.6.10/production/quotes.json)生成检索表与交期选项。更改原件时先核对型号、位号和库存时间。
- [温度曲线](../../thermal-assembly-v0.6.10/reference/summary.csv)源于 7 个工况的整段逐秒历史，按百分之一摄氏度存入站点。时刻 0 采用均匀环境初始条件。其余工况可在完整热分析页查看。[首页温度图](../images/thermal-v0.6.10.svg)用 `python3 docs/industrial-design/site/figure.py` 从同一归档重建。
- [光学台](../../../enclosure/product/v0.6.10/optics/README.md)按 31 个可选工况与一次独立复算发布。网页会链接到固定曝光的光场、工程参数和逐项收支。三维预览、光学台与温度页可各自单独打开。
- [算力仿真](https://vegure.github.io/light-ring/compute/v0.6.10/)使用 [独立交互页](../../compute-v0.6.10/index.html)。脚本原样复制该文件，并从 [模型结果](../../../tools/repro/compute/results/model.json) 抽取五种玩法和三个语音阶段的平均源运算数与中等开销下的峰值拍。首页图条将 10 ms 分成硬件串行时间、计算与后台预留、剩余预算。详细假设可在交互页切换。

## 发布复核

构建前准备完整的影片、字幕、交互页和模型结果。构建工具读取这些现有文件，不在打包时生成影片或重跑仿真。发布校验同时检查新片的 MP4 时长、新旧字幕转换、交互页摘要和首页时间预算。要验证解码与交互，还需在浏览器中检查以下路径。

1. 在宽屏及手机打开 [影片](https://vegure.github.io/light-ring/#product)，切换横竖版与中英文字幕，确认旧章节仍指向原有内容。检查单独播放、轻量版与文件区的原片。
2. 打开 [英语示例](https://vegure.github.io/light-ring/#voice)。横版从 44 秒、竖版从 25.4 秒开始演示，时长均为 10 秒。浏览器拦截有声自动播放时，点击“播放英语示例”继续。另点播放器下方的短片链接，确认从头播放，中英文字清晰可见。录音、等待、播放使用真实固件逻辑模拟的灯效，英语对白由语音合成，等待时间已压缩。联网体验需另配天线、扬声器和网关。
3. 在 [算力概览](https://vegure.github.io/light-ring/#compute) 切换 8 段回放，检查图条和明细链接跟随选择，核对 [高开销录音](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=record&load=stress) 是否打开对应情景。键盘应能操作章节、字幕和模式选择，窄屏不应出现页面横向滚动。
4. 在手机和桌面点击首屏「Agent 状态同步」，也直接打开 [#agent](https://vegure.github.io/light-ring/#agent)。确认新封面与原生控件可见，单击即可播放。试着直接跳到 11 秒等待回复、24.5 秒查询额度、31 秒显示额度，再反复切换字幕，检查文字位于画面上方。交替播放宣传片与概念片，确认另一部会暂停，字幕选择各自保留。单独打开 1080p 影片，核对内容和片长。

### 复核宣传片意外暂停

启动影片或跳到章节时，如果首次定位尚未完成，或播放只前进了 0.25 秒以内就意外暂停，播放器会提供「继续播放」并保留原生控件。定位中断时按钮显示原目标，已经开始播放时保留实际暂停点。页面不会自动重试。

1. 在本地测试页暂停视频。在浏览器控制台执行 `document.getElementById("film").addEventListener("playing", e => e.target.pause(), {once:true})`，然后点击「音乐」。确认 `#play` 显示「继续播放」及约 00:24，等一秒仍暂停。点击该按钮，确认从暂停点继续并实际前进至少半秒。
2. 再次暂停，把上面的一次性监听事件改成 `seeking`，跳到另一章节，确认点击「继续播放」可到达所选时间。横竖切换后分别验证英语问答的 00:44 和 00:25.4。
3. 正常播放时用原生控件或键盘主动暂停，确认不弹恢复提示。切换画幅时应清除旧提示。片尾可从头重播。对禁止自动播放的浏览器，直接打开 `#voice` 仍应显示「播放英语示例」。
4. 在恢复入口可见时把进度条拖到 00:12。确认提示随之更新，点击按钮从新位置继续，手机上按钮与原生控制栏互不遮挡。
