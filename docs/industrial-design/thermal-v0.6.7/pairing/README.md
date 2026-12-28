# v0.6.7 热场同秒对照

闭环热模型会在 PCB、电芯、可触面达峰时额外保存网格。由于两款底座的保护时刻有差别，原来的两套快照并非总能逐项对应。此工具为每个工况和姿态求出两边已有时刻的并集，只在缺快照的一侧按原输入从 0 秒完整复算。在 `run.simulate` 中仅改用 `custom_times` 指定存帧，不做时间插值，也不共用另一种底座的热源。

## 重建

先按复算包说明准备本地依赖和标签文件，并在求解器目录用 `python3 suite.py ensemble --jobs 2` 生成 64 组完整结果。需要 `run.json`、`params.json`、`history.csv`、`grid.npz`、`maps.npz`、`sources.npz`。若只下载了逐秒曲线，缺少的场图需要先用求解器生成。

以下命令从含有 `run.py` 的求解器目录执行，当前工具放在其子目录 `pairing/`。补算目录和页面数据目录需为新路径。使用求解器相同的 Python 和数值库，并保留 Python 断言。最后一步需要本地 Node.js 22 或更高版本。

```sh
python3 -B pairing/union.py . ensemble supplement --jobs 2
python3 -B pairing/union.py . ensemble supplement --verify-only
python3 -B pairing/union_fields.py . ensemble supplement web-data --report paired-summary.json
```

- `union.py` 按原始周围温度、姿态、供电、控制与热网复算，时间步仍为 1 秒。补算只写 `supplement/`。命令对照原始运行输出，逐字节核对逐秒 CSV、参数 JSON、全部逐秒热源矩阵和位置掩码，逐值比较运行摘要与每一个原有时刻的整机平面、灯珠、螺钉、USB 温度。多存的平面按原模型四舍五入到 0.01 °C。
- `union_fields.py` 从原目录和补算目录分别取数，逐项校核后生成新的 `web-data/fields/{flat,standing}/工况.bin` 以及 `web-data/field.js`。每张新增平面的 14 层最大温度还会对照原逐秒 CSV。若有补算前的网页目录，可指定 `--reference 旧目录` 严格比较未改动包的压缩字节。压缩库版本不同时可不指定该参数。
- 打包工具先按位还原有效格掩码和每层的温度整数，再校验逐秒数据与原始记录。Node 用本地文件模拟 fetch，调用网页同一个解码器，逐个比较还原后的完整网格和全部 38 列轨迹的摘要，并对损坏文件、请求失败、越界索引、错误工况进行反向测试。测试过程不访问网络。
- 若某台机器的浮点计算结果使保护动作时间变化，以本机重建的完整 `ensemble/` 为基准重新配对。不要跳过数值检查或把其他机器的补算输出并入本机基准。同一工况的两份热场时间轴必须完全相同。

## 页面调用

把 `web-data/` 中的两个条目与页面置于同一目录。需要支持 DecompressionStream 的浏览器，文件扩展名保留 `.bin`，内含一层 gzip。服务器按普通二进制文件提供，不要把文件内部的 gzip 再声明为 HTTP 内容编码。

```html
<script src="field.js"></script>
<script>
async function linkedMaps() {
  const {vent, closed, common} = await LRField.load("corner", "flat")
  const i = common.indexOf(1736)
  if (i < 0) throw Error("该次求解未在此刻保存快照")
  return [closed, vent].map(row => ({
    U2: row.trace.U2_C[common[i]],
    L4: row.at("L4", i)
  }))
}
</script>
```

每次按姿态和工况读取一对。第 3 个参数可选，类型为 AbortSignal。两端 `.times` 和返回的 `.common` 均为相同的秒数列表，快照索引从 0 开始。每层 `.at(层名, 快照索引)` 返回独立的 84 × 84 Float32Array，温度为 °C，空格 NaN。行 0 在底边，列 0 在左边，USB-C 朝下。比较两种底座时使用相同色标。`.trace` 的温度、电流、功率等字段沿用 `history.csv` 名称和单位，每秒原值可用秒数直接索引。0 秒是补入的初始状态，温度取环境温度，SOC 取工况初值，其他列置零。

本版归档的 32 对里有 8 对需补快照，涉及 14 条闭环记录，新增 25 张完整场图。例如平放低电量充电时，封闭壳的 U2 峰值在 1,735 秒，通风壳在 1,736 秒。对照时应在同一秒分别读取两壳的数据。U2 是封装热节点，L4 是 PCB 铜层，含义不同。时间轴补全不会改变模型精度或使仿真变为实测。
