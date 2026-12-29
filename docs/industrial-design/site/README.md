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
- [正式影片与字幕](../../../video/v0.6.10/README.md)在发布时复制，SRT 时间码自动转为 WebVTT。主播放器保留 1080p 横版和竖版。网络较慢时可从播放区或文件区打开 [720p 轻量横版](https://vegure.github.io/light-ring/media/lite-v0.6.10.mp4)，它直接使用同版 inline 文件，时长 48 秒，约 9.11 MB。横版与分解图封面分别取自对应 4K 静帧，竖版海报取自第 1.1 秒。
- [物料](../electronics/bom.csv)、[坐标](../electronics/placements.csv)、[逐行用量与价格](../electronics/pricing/five.csv)和[打印件报价记录](../../../enclosure/product/v0.6.10/production/quotes.json)生成检索表与交期选项。更改原件时先核对型号、位号和库存时间。
- [温度曲线](../../thermal-assembly-v0.6.10/reference/summary.csv)源于 7 个工况的整段逐秒历史，按百分之一摄氏度存入站点。时刻 0 采用均匀环境初始条件。其余工况可在完整热分析页查看。[首页温度图](../images/thermal-v0.6.10.svg)用 `python3 docs/industrial-design/site/figure.py` 从同一归档重建。
- [光学台](../../../enclosure/product/v0.6.10/optics/README.md)按 31 个可选工况与一次独立复算发布。网页会链接到固定曝光的光场、工程参数和逐项收支。三维预览、光学台与温度页可各自单独打开。
