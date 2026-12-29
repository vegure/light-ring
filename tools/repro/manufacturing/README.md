# Light Ring v0.6.10 生产文件离线复核

**仅供复核，未经工厂放行。** 这个入口从嘉立创 EDA 工程和两次真实导出记录重建本版六件套，复核图板网络及铜箔。全程离线，不开编辑器。不要把 `review-only/` 内的表或临时恢复出的原始图层交给工厂。原始锡膏含 33 个必须去除的空贴开口。

## 在新克隆中运行

从仓库根目录运行，使用 CPython 3.12 和 [固定依赖](requirements.txt)。推荐 3.12.10。安装依赖需要包源或本地轮子，实际重建不访问网络。输出用尚未创建的绝对路径。

```sh
python -m pip install -r tools/repro/manufacturing/requirements.txt
python -B tools/repro/manufacturing/test_manufacturing.py
WORK="$(mktemp -d)"
OUT="$WORK/production"
python -B tools/repro/manufacturing/build.py --out "$OUT"
```

完整克隆从本地 Git 读取提交 `95dd321e9ebe09c1aea18859100b8ad3ade1e78a` 的 33 个对照文件。浅克隆或无 Git 的源码副本可另加 `--base /absolute/path/to/reference`，指向该提交的独立检出根目录或其中的 `hardware/lceda`。程序会在加载历史解析器之前确认摘要，缺文件或版本不符会失败。不要将旧工程覆盖进新版。

完成后查看 `$OUT/result.json`。若有输入、几何、网表或输出内容不一致，程序返回非零，保留已有输出目录不动。成功才会出现新目录及 `SHA256SUMS`。

| 文件 | 核验内容 |
|---|---|
| `release/` | 6 个文件，含 BOM、CPL、Gerber、独立钢网、手装 NTC 和工艺确认单 |
| `verification/sourcing.csv`、`placements.csv` | 46 组，250 位，正面 153、背面 97。五套净装 1,250 件，计划备料 1,895 件 |
| `verification/audit46.json`、`via-clearance.csv` | 32 处料号差异、贴装坐标、锡膏处理及过孔到开窗的距离 |
| `verification/netlist.json`、`independent-d/pins.csv` | 图板逐引脚比对。原理图 872 脚，PCB 870 脚，883 个编号焊盘。RT2 另行手装到 J6/J7 |
| `verification/independent-d/result.json` 及 `repour/` | 首次及独立复铺各 13 个有效图层，检查 150 个网络、开短路、四层铜差异及钻孔。复铺缺层不能通过 |

[锁定清单](lock.json)保存已公开成品与核验表的摘要。程序在重建后比较 22 个文件，不读取本版现有的六件套或核验结果来生成它们。正常情况下 `byte_identical_files` 为 22，`release_byte_identical` 为 true。压缩库差异可能改变 ZIP 或 XLSX 容器字节。仅当成员名、数量和每个解压成员的 SHA-256 全部一致时允许容器不同，并在 `archives_with_identical_payload_only` 逐项列出。此时 `release_byte_identical` 为 false。几何相近或工作簿显示相同均不足以通过内容核对。

## 输入从哪里来

1. [本版工程](../../../hardware/lceda/LightRing-v0.6.10/)提供 PCB、10 页原理图、实例属性及封装，另有基准针脚表和[有日期的价格库存快照](../../../docs/industrial-design/electronics/pricing/smt-prices.json)。[check_v0610.py](../../../hardware/lceda/check_v0610.py)先检查工程绑定、属性和电气网络。
2. [公开复核输入](review-only/)包括三张仅留检查字段的逐件表，以及首次导出和独立复铺的 CAM 行差异。以历史 Gerber 为基准，依次恢复两次导出的 13 个有效文件，并从 PTH 的第一把刀恢复单独的 Via 钻带。两次均核对这 14 个原生成员的完整字节摘要，再在临时目录打包。两次 CAM 都来自专业版 4.1.140 当时的实际导出。在此没有运行专业版的铺铜算法。
3. 历史工程提供变更前的 48 料板、逐位坐标、规范封装名、TDK 目录号、BOM/CPL 样式、手装项目、批准过的图形和独立解析器。对照表由逐件 BOM 分组并校验价格快照的料号、位号、型号及数量。允许的唯一底丝印变更由两段固定笔画摘要限定，另由独立检查器交叉复核。工程确认单中的板厚、叠层、工序和首件要求保留在已审核的[文字模板](review-only/process.txt.in)，数量取重建结果。
4. [process46.py](../../../hardware/lceda/process46.py)使用真实核验分支，从本版工程重算 BOM、坐标、实装锡膏及生产图。原生 855 个开口按位号去掉 33 个，保留正面 460、背面 362。过孔钻带的 643 孔与 PTH 对照后去重，保留 4 个镀槽和非镀孔。[via_audit.py](../../../hardware/lceda/via_audit.py)复算过孔距离。[check_d.py](../../../hardware/lceda/verification/check_d.py)从独立历史基准复查两次图形，四层铜每层对称差须小于 0.00001 mm²。

## 用保全原件交叉验证

仅限本机已有当时原件的情形。另用新的输出目录，传入 `--originals /absolute/path/to/eda-inputs`。该目录下应有 `raw/pcb-bom.xlsx`、`raw/sch-bom.xlsx`、`raw/all-cpl.xlsx`、`raw/all-gerber.zip`、`reflow/repoured.zip`。程序检查五份完整原件摘要、三张表的字段投影及两批 CAM 成员，然后把原件直接传给核验脚本。私有与公开模式的输入摘要、列名、附加报告清单及关联检查记录会不同，受控的 22 份输出按同一标准核对。不要提交原始工作簿、飞针数据、完整全层包、编辑器缓存或账号记录。

## 重新从嘉立创 EDA 导出时

参见 [2026-12-29 原生复核记录](native-audit-v0.6.10/README.md)。记录分别列出重铺后立即导出与保存复开后的结果。新导出的摘要仅供比对，固定版本重建仍使用原有的 `lock.json` 和 `review-only/`。

重新导出的时间戳和项目记录可能改变。上面的固定版本入口会拒绝新原件。需要复审新导出时，保持历史清单不变，走下面的单独流程。

1. 在工程的独立副本中用嘉立创 EDA 专业版打开 `LightRing-v0.6.10.eprj3`，保存同版原理图和 PCB。人工重跑原生 ERC、完整 DRC，复查原生网表与 IPC-D-356A。原理图 PDF 和预览图也要在编辑器里重新生成。离线的 `netlist.json` 只收录当次脚本核对的事实，不回填历史 ERC/DRC。
2. 依[原生导出说明](../../../hardware/lceda/process46.md)导出 PCB 250 行、原理图 251 行的逐件 BOM，全量坐标 290 行和全层 Gerber。BOM 按 Designator 分行，保留 RT2 原理图标志。坐标为 mm、负 Y、底面不镜像，保留 J1、U7 及非 SMD 行。完整重新铺铜并复查 DRC，另存第二份全层 Gerber。用上节相同的文件名放到新的私有目录，勿覆盖保全原件。
3. 在本地通过下列命令接入原有检查器。将 `EDA` 设为新导出目录，其下保留同批 `LightRing-v0.6.10/` 工程副本。将 `REF` 设为上述历史检出根目录。`OUT` 指向先前已通过的固定版本重建。原有脚本会对照仓库中同版的已批准成品，以下流程只用于复核。

```sh
CAND="$EDA/checked-D"
python -B hardware/lceda/process46.py --project "$EDA/LightRing-v0.6.10" \
  --pcb-bom "$EDA/raw/pcb-bom.xlsx" --sch-bom "$EDA/raw/sch-bom.xlsx" \
  --cpl "$EDA/raw/all-cpl.xlsx" --raw-gerber "$EDA/raw/all-gerber.zip" --out "$CAND" &&
cp -R "$EDA/LightRing-v0.6.10" "$CAND/" &&
cp "$OUT/release/LightRing-v0.6.10-Manual_NTC.csv" "$CAND/release/" &&
python -B hardware/lceda/verification/check_d.py --base "$REF/hardware/lceda" \
  --target "$CAND" --out "$EDA/independent-new" \
  --raw "$EDA/raw/all-gerber.zip" --repour "$EDA/reflow/repoured.zip"
```

离线 PASS 只说明复现和软件检查通过。[独立复核说明](../../../hardware/lceda/verification/CHECK_D.md)列出了工厂和实物环节。R3 沿用 2026-12-29 的库存快照，计划数比贴片公库库存多 49 颗，仍需确认客供料带。U9 钢网、C26/C27 卷标、过孔塞油、贴片吸取点和首件电测也需要另行核实。
