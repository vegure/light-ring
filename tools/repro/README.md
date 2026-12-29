# 从 Git 重建 Light Ring v0.6.10

[产品与工程首页](../../README.md) · [生产文件](manufacturing/README.md) · [结构件](cad/README.md) · [热模型](thermal/README.md) · [固件](../../firmware/VALIDATION-v0.6.10.md) · [光学](../../enclosure/product/v0.6.10/optics/README.md) · [算力](../../docs/compute-v0.6.10/README.md) · [原片](../../video/v0.6.10/REPRODUCE.md) · [英语问答版](../../video/v0.6.10-voice/README.md)

本版以 `f5132fb` 为设计基准。原理图、PCB、装配 D、外壳、固件控制逻辑、仿真参数和已发布的参考数据保持原样。所有新产物写在仓库外。运行脚本不需要账号、密钥、嘉立创客户端、私有导出或上一台电脑的目录。脚本不会上传、询价、下单或烧录。

## 先检查，再重建

请克隆完整历史。生产核验需要 `95dd321` 的硬件基准，预算排版需要 `91903d2` 的工作簿，`f5132fb` 用于防止修改设计后仍引用旧结果。GitHub 自动生成的源码 ZIP 和浅克隆缺少这些 Git 对象。已有浅克隆可先在当前克隆执行 `git fetch --unshallow`。

```sh
git clone --branch v0.6.10 --single-branch https://github.com/vegure/light-ring.git
cd light-ring
python3 -B tools/repro/audit.py
```

快速检查使用 Python 3.11 以上版本及 Git，覆盖基准、项目链接、固件记录、生产来源、图板映射、BOM、采购预算、打印报价和本机回环语音测试。成功只表示归档自洽。它没有运行热求解器、IDF 编译器或影片渲染器。

上面的标签命令用于复核原始发布包。下载报告的提交号必须与当前检出版本一致。若要核查后续的[算力回放](compute/METHOD.md)、[语音影片](../../video/v0.6.10-voice/README.md)与 [Agent 联动演示](../../video/v0.6.10-agent/README.md)，请在含这些资料的分支用同一条 `audit.py` 命令。检查保留发布提交 `fd64f76` 与原生 EDA 复核提交 `693f1df` 的历史，以 `2b2dbe1` 为本次展示更新基准，逐项比对 [69 份来源摘要](presentation.json)。清单自身不参与自校验。硬件、结构、固件和原版影片仍按原基准保护。

维护者可在人工审阅展示资料后用 `python3 -B tools/repro/audit.py --print-presentation` 将候选清单输出至仓库外，核实差异后再更新归档。此选项只生成摘要，不执行整套检查。清单无法新增许可路径。新增的 Agent 目录限定 13 份源文件，每个 MP4 须小于 40,000,000 B，`score.wav` 须小于 8,000,000 B，其余单文件须小于 2,000,000 B。分支的全量构建仍重绘原版三部影片，另将经校验的语音影片、Agent 演示与算力页面发布资源复制到站点。各自的深入验证见上方链接。

完整验证参考平台为 Apple Silicon、macOS 27.3.1。先安装下表中的工具。完整编译使用正式的 ESP-IDF 环境，建议在新终端中执行。将环境目录和输出目录都设到仓库之外，预留至少 8 GiB 供依赖下载、解压和重建使用。构建会占用 CPU、显存和数小时计算时间。下面示例中的环境和输出目录必须尚不存在。

```sh
set -eu
WORK="$(mktemp -d)"
python3 -B tools/repro/bootstrap.py --env "$WORK/env"
python3 -B tools/repro/build.py --env "$WORK/env" --out "$WORK/build" --jobs 4 --overlap
python3 -B tools/repro/audit.py --downloads "$WORK/build/downloads"
printf '%s\n' "$WORK/build"
```

- `bootstrap.py` 使用 uv 和 npm 校验依赖散列，禁用 npm 安装脚本。仅首次安装需访问软件包仓库。已有缓存和解释器可用 `--offline`。已有环境用 `--check` 只读核对版本。
- `build.py` 只接受干净的 Git 工作树，拒绝在已有输出目录上续写。去掉 `--overlap` 可依次执行各步骤。内存紧张时将 `--jobs` 设为 1 或 2。勿用 Python 的 `-O` 或 `-OO`。
- 每个步骤有单独日志。若失败，先查看 `build/logs/` 和对应的子目录，再使用新输出路径重试。日志、编译器缓存、中间结果和原生导出应留在本地。
- 发布前只取通过全部校验的 `build/downloads/`。该目录包含 13 项交付件、与本次提交绑定的重建报告及 `SHA256SUMS`。可在该目录执行 `shasum -a 256 -c SHA256SUMS`。SHA-256 用来比对文件内容，未提供独立数字签名。

## 环境与依赖

| 用途 | 验证环境和入口 |
| --- | --- |
| Python | uv 0.6.14，CPython 3.12.10。三份独立锁分别用于 [CAD](env/cad.lock)、[数值计算与生产](env/science.lock)、[影片与 PCB 绘图](env/media.lock)，保留三个 NumPy 版本。 |
| 原生程序 | Apple Clang 21、C++17、CMake、CTest、pkg-config、Cairo 1.18.6。主机测试启用 ASan 和 UBSan。 |
| 固件 | ESP-IDF v6.1.1、ESP32-S3、Python 3.13.11、Xtensa 15.2、CMake 4.0.3、Ninja 1.12.1。参考 [SDK 及 Python 工具清单](env/esp-idf.json)。 |
| 浏览器 | Node.js 24.13.0、[Playwright 1.62.1](env/package-lock.json) 与系统正式版 Google Chrome 159。离线页运行桌面、触控、剖面与软件绘制测试。 |
| 报表 | LibreOffice 26.2.4.2 正式版、Arial、Arial Unicode MS、Carlito。可用 `SOFFICE` 指向正式版可执行文件。PDF 使用单独用户配置生成，需具备原来的中文字形。 |
| 影片与图表 | Metal、FFmpeg/ffprobe 8.0.1、libx264、苹方、黑体、冬青黑体、Avenir Next 和 Helvetica Neue。音源为随工程发布的原配乐。无需音频服务。 |

ESP-IDF 使用官方 v6.1.1 标签和配套子模块。在独立目录安装对应 SDK 及 esp32s3 工具链。脚本接受已激活的 `IDF_PATH`、`IDF_TOOLS_PATH`、`IDF_PYTHON_ENV_PATH` 和 `ESP_ROM_ELF_DIR`，默认使用标准安装目录。若从源码安装 SDK，可在 SDK 仓库中选择 Python 3.13 后运行 `./install.sh esp32s3` 并加载 `export.sh`。核心工具包版本和 SDK 版本会在构建阶段核对。清单列明参考环境，脚本不会改动现有 SDK。

## 每一步怎样验收

| 阶段 | 输出与验证要点 |
| --- | --- |
| [生产](manufacturing/README.md) | 以 3 张逐位脱敏表、两次 CAM 记录的白名单差异、原生工程和历史基准复算。对 22 个受控文件做摘要比对，发布入口要求含生产六件套在内全部字节一致。独立检查 150 个网络、四层铜、钻孔、锡膏、46 种机贴物料及 250 个装配位置。 |
| [结构](cad/README.md) | 重做 31 份 STEP、23 份 STL、3 份 DXF、整机与工装网格。检查 STEP 实体与放置关系、壁厚、调节件、固定和运动干涉、卡扣与拆装。保留历史试片的局部特征，正式底座使用封闭版。 |
| [固件](firmware/build.py) | 隔离复制 42 项应用输入、3 个可选配置。运行主机核心、温控边界及 3,206 个电压输入状态测试，离线编译四种配置。逐一验证新镜像、ELF 关联、引导程序、分区和闪存空间。另按旧记录的日期、时间、ELF 标识和校验尾部计算对照摘要，其他字节须与原镜像一致。只打包本次编译的基础版。 |
| [热学](thermal/README.md) | 从新 Gerber、坐标与新装配网格重建热源、铜图和 70、84、112 三档网格。重新求解 60 个工况和 30 个对照，逐项比对 361,200 步 × 73 列。另对 16 个详细算例回放峰值温度场，核对 128 张切片。 |
| [光学](optics/build.py) | 新场景结合固件灯帧与已锁定坐标，重算两组随机种子及 30 个偏差工况，累计 131,328,000 条光路。逐项比较 70 个数组、每颗灯的收支和全部表格，4 张图需像素一致。达到追迹上限的光路数单列。 |
| [交互预览](viewer/build.py) | 从新场景、工装网格和热报告重建离线 HTML、4 张静帧、剖面总图及 6 页装配报告。使用临时适配层把共享 STL 加载器接到产品的 47 组材质表。完整验收要求 HTML 字节一致，5 张图像素一致，并通过离线浏览器操作测试。 |
| [影片](media/build.py) | 验证原片，从新场景重绘 3 版影片及 2 张 4K 静帧。Gerber 纹理、固件激励和光场均有来源锁。输入光场与灯帧须与新光学计算一致。全解码新视频 5,000 帧，核验时长、章节、字幕、音轨和灯位。 |
| [交付](release/build.py) | 重建物料表、板面图、热图、预算及站点。核对 625 个工作簿公式、12 页预算 PDF 和交付件。原标签站点有 89 项。算力页、3 个完整版视频、1 个独立问答和 6 份字幕使站点增至 100 项。Agent 演示新增 2 个视频、1 张海报和 2 份字幕，共 105 项，另有 1 份校验清单。离线套件重新解压后再跑结构与热报告检查。 |
| [发布检查](audit.py) | 对下载目录使用文件白名单和 SHA-256 校验，检查嵌套 ZIP、XLSX 和 NPZ 成员、敏感字符串、符号链接及越界路径。规则扫描有局限，发布前仍需人工复核新增文件与可见页面。 |

结构模块移植了早期独立 PCB STEP、调节件、对位、试片检查和历史几何摘要 5 项资料。热模块移植了工况组合回归与温度场回放 2 项资料。早期脚本只用于恢复生成方法，当前计算使用本版设计。具体来源见两个模块的说明。

## 分项运行

适合开发时快速定位。以下示例沿用上面的环境，在仓库之外的新路径运行。各项结果供单独核对，不能生成完整验收报告。

```sh
P="$WORK/env/science/bin/python"
C="$WORK/env/cad/bin/python"
export NODE_PATH="$WORK/env/browser/node_modules"
"$P" -B tools/repro/manufacturing/build.py --out "$WORK/pcb"
"$C" -B tools/repro/cad/build.py --out "$WORK/cad"
"$P" -B tools/repro/firmware/build.py --host-only --out "$WORK/host"
"$P" -B tools/repro/thermal/build.py --jobs 4 --out "$WORK/thermal" \
  --scene "$WORK/cad/scene" --placements "$WORK/pcb/verification/placements.csv" \
  --gerber "$WORK/pcb/release/LightRing-v0.6.10-Gerber.zip"
"$P" -B tools/repro/optics/build.py --scene "$WORK/cad/scene" --out "$WORK/optics"
```

## 归档、重算与实物的边界

- **已发布基准。** 打包时保留已核验的原生 EDA、原理图 PDF、正式 CAD、图表、既有影片和工艺报价快照。重新生成的可比较文件留在各自的输出目录。STEP 和 DXF 的内部编号、时间戳、压缩方式、PDF 元数据、固件编译标识、视频编码可随环境改变。不同格式的验收尺度详见各模块。
- **原生 EDA 操作。** 仓库可独立重放导出后的制造处理与两次铜图对照。没有在编辑器内重新铺铜或重跑原生 ERC、DRC、飞针导出、原理图 PDF 导出。改板后须按[原生导出说明](manufacturing/README.md)重新生成并审核。五份未经筛选的原件仅供持有人本地交叉验证。
- **试制条件。** 材料、热接触和光学参数是仿真假设。树脂收缩、装配疲劳、温升、充电保护、实际发光和射频性能仍待样机实测。历史备料表中 R3 按客供处理。预算、库存和 SLA 工艺数据均为原版快照，采购前需重新核实。
