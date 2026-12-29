# Light Ring v0.6.10 封闭整机热模型复现

本入口从 PCB 铜层、孔、坐标、装配 STL 和固件核心重新计算 60 个工况及 30 个网格或时间步对照。所有文件写入新的工作目录。程序不调用 Git、网络、EDA 或 ESP-IDF。

## 运行

使用 [统一环境准备程序](../bootstrap.py) 创建的 science 环境，或在 Python 3.12 环境安装 [锁定的三个科学计算包](requirements.txt)。还需要支持 C11 的本机编译器。示例中的 `WORK` 是工作区之外的绝对路径，示例从仓库根目录运行。

```sh
python -B -m unittest discover -s tools/repro/thermal
python -B tools/repro/thermal/build.py --out "$WORK/thermal" --jobs 4
```

`--jobs` 默认为 2，支持 1 至 4。每个进程使用单线程数值库。完整计算宜预留数百 MB 磁盘及一小时以上机时，具体耗时取决于处理器和并行负载。不要启用 Python 的 `-O` 或 `-OO` 选项。

默认输入为 `assembly-mesh/scene`、`hardware/lceda/release/LightRing-v0.6.10-Gerber.zip` 和 `hardware/lceda/verification/placements.csv`。也可指定生产与结构流程刚生成的三个输入。

```sh
python -B tools/repro/thermal/build.py \
  --scene "$SCENE" --gerber "$GERBER" --placements "$PLACEMENTS" \
  --out "$WORK/thermal-fresh" --jobs 4
```

所有路径参数均用绝对路径。`--out` 必须不存在。输入错误或校验失败返回非零退出码。成功条件为退出码 0 且 `result.json` 的 `status` 为 `PASS`。若失败，保留原工作目录用于排查，再次运行请换新目录。内部脚本的局部试算不能产生整套通过标记。

## 数据与校验

| 阶段 | 从头计算 | 通过条件 |
| --- | --- | --- |
| 热源位置与粗网格 | 250 个贴片坐标提供 92 个热模型定位点，另 13 个孔位、接口和测试点取自 [独立器件表](../../../hardware/lceda/verification/independent-d/components.csv)。用 0.1 mm 步长积分为 2 mm 铜占比 | 105 个定位点、76 颗 LED 的装配位置和四层共 6,400 个铜占比逐项核对 |
| 铜图与边缘热桥 | 从四层 Gerber 和 PTH、NPTH 钻孔重建 25 µm 栅格。对四段共 42° 的边缘重新取样并解 30 个径向截面条件 | 逐点检查基材与铜位图、镀孔中心、环宽连接标志、铜覆盖曲线、边缘热导及探头误差表 |
| 三维离散 | 用 24 个装配网件生成 70、84、112 三档平面网格，每格 6 × 6 子采样 | 三档共 183 个数组的字段、维度、数据类型、掩膜及数值与发布基准一致。保留原固件与 CAD 输入签名检查 |
| 闭环求解 | 在新网格上运行原版有限体积求解器和 C 控制核心。另取 desk、noedge、under 各 30 秒组合与隔离运行 | 组合与独立进程的时程字节一致，三种响应可区分。执行原版几何、功率、热平衡、保护动作与离散误差检查 |
| 回放和报告 | 16 个详细工况保存逐步功率向量，另建网格从初温推进到电芯峰值。生成时程 ZIP、审计表、Markdown 和 HTML | 每组 14 层有效节点、掩膜、峰值与现场快照一致。逐行逐列核对 361,200 × 73 个归档字段及 128 张 84 × 84 峰值切片 |

校验基准来自 [已发布热模型](../../../docs/thermal-assembly-v0.6.10/) 和 [电源几何资料](../../../docs/power-v0.6.10/)。计算不读取旧的时程、切片或温度作为输入。原始生产文件副本和直接从上游场景计算的几何保存在 `raw/`。锁定版本的求解器、重新生成的网格和报表位于 `model/docs/thermal-assembly-v0.6.10/`。

- Gerber 仅核验热模型消耗的四个铜层和两张钻孔表。ZIP 元数据可改变。坐标表允许换行、行序和等值数字格式变化，核对全部列。若封装后的文件字节不同，独立热图与坐标比对通过后，原版 CAD 来源检查仍核对发布文件的哈希。
- STL 哈希不同时要求同序同拓扑，顶点坐标最大差值不超过 0.000005 mm，包围盒、装配参数相同，体积相对差值不超过 10⁻⁸，且三档物理数组仍须完全一致。仅在这些条件满足后允许将模型清单中的 STL 标识与体积绑定到发布值，原始清单保留在 `raw/grid/geometry.json`。`result.json` 的 `geometry.metadata_rebound` 会记录是否发生此操作。
- 模型签名、状态、事件、时刻和整数温度切片严格相等。连续数值的绝对容差为 10⁻⁷，相对容差为 10⁻¹⁰。时程 ZIP 的生成时间会变，程序核验所有 107 个成员的内容。结果记录原样匹配的 CSV 数、最大数值差以及各产物相对路径和 SHA-256。
- 组合回归和热源回放分别沿用 v0.6.8 的 `check_cli.py` 与 `fields.py` 方法。现版从工况参数读取环境温度、步长、持续时间和热源通道顺序。所有热物性、装配尺寸和功率策略均由 v0.6.10 受控源码决定。

## 查看温度场

直接打开输出中的 `model/docs/thermal-assembly-v0.6.10/index.html`。在同目录的 `results.md` 和 `reference/audit.json` 可查看表格及数值校验。每个详细工况的 `runs/<工况>/replay.json` 记录源通道数、回放步数及残差。

在同一 checkout 内，以下命令可重放任一详细工况的指定时刻。省略 `--seconds` 默认取电芯峰值时刻。只使用自己生成且信任的工作目录。

```sh
python -B tools/repro/thermal/fields.py \
  --study "$WORK/thermal" --case desk --seconds 900 --out "$WORK/desk-900.npz"
```

新 NPZ 包含 `time_s` 和 14 个摄氏温度矩阵，未覆盖位置为 NaN。第 0 行朝负 Y 方向。回放使用已计算的逐步热源功率，独立检查空间求解与热平衡。电芯内阻、界面接触和 SLA 热物性仍需样机标定，复现通过仅证明数值与发布基准一致。
