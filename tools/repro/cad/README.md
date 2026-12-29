# Light Ring v0.6.10 封闭底座 CAD 复现

`build.py` 从参数生成装配、打印件、试片和工装。它同时对照仓库中的正式发布件，复核装配运动、壁厚、PCB 对位及侧壁导热结构。所有新文件放在指定的外部输出目录，原始工程、发布件与校验清单保持不动。

## 运行

使用 Python 3.12、C++17 编译器及标准库。命令行需要能找到 `c++`。可以用项目统一的锁定环境。单独验证结构时，在独立 Python 环境里按本目录的直接依赖版本安装即可。

```sh
python -m pip install -r tools/repro/cad/requirements.txt
python -B tools/repro/cad/test_cad.py -v
python tools/repro/cad/build.py --out "$HOME/LightRing-v0.6.10-cad"
```

请指定仓库外、尚不存在的绝对路径。不要启用 `-O` 或 `PYTHONOPTIMIZE`，原项目的 DXF 和发布检查用到了 Python 断言。脚本仅在运行时生成 C++ 检查程序，完成后移除本轮构建的临时文件。构建过程中无需联网、桌面 CAD、打印服务或旧项目目录。

成功时 `result.json` 记录 `status=PASS`、相对路径和指标。输入或比对失败时进程返回非零。已创建输出目录时，可在其中查看 `failure.log`。重试需要新目录。使用墙厚扫描器时，部分编译器会对它引用的光学源文件内未调用的旧入口给出返回值警告，编译诊断保存在 `verification/compiler.log`。

## 产物及验收

| 输出路径 | 生成、核对内容 |
| --- | --- |
| `scene/`、`fixtures/` | PCB 基准的 47 个 STL、`scene.json` 及 4 个工装或临时操作包络。逐文件核对原版字节，供热学、光学与交互预览使用。 |
| `output/step/`、`output/stl/` | 5 个自由态打印件、834 实体的 PCB 参考 STEP、47 组共 879 实体的整机 STEP。上盖打印态与卡扣就位态分开建模。 |
| `output/coupons/`、`output/adjust/`、`output/tools/` | 9 个试片、4 个下框调节规格、2 个按钮调节规格及 3 个工具，每个规格均有 STEP 和 STL。 |
| `output/reference/`、`output/drawings/` | 6 个外购或装配参考 STEP，以及胶片、顶面绝缘片、脚垫的 3 份毫米制 DXF。重新读取闭合轮廓、圆、圆弧、图层和单位。 |
| `output/checks.json` | 本轮 31 个 STEP、23 个 STL 的真实 SHA-256，含板级输入锁、装配和场景数据。 |
| `verification/equivalence.json` | 原版与重建哈希、42 个继承件的原始路径和比对、历史差异、4 个工装及场景的哈希。 |
| `output/fit.json`、`motion.json`、`walls.csv` | 945 对静态装配关系，含操作包络共 1,007 对，185 项布尔求交。1,453 对轴向运动检查、32 个卡扣状态。5 个正式打印件与 3 个工具共 4,839,243 条壁厚采样射线。 |
| `output/edge-check.json` 及同目录图表 | 根据本轮装配网格、Gerber 和贴片位置复算 4 段侧壁导热结构、装配通道和点胶量。 |
| `verification/` | 试片、调节规格、对位、工装、19 步拆卸、弹臂 5 档网格、预压及工具公差结果。这里的 `spacer.stl` 是外购垫片检具。`checks.json` 和 `motion.json` 仅含上部公差计算所需的本轮参数。 |

## 数据来源

- 产品几何调用 [v0.6.10 结构定义](../../../enclosure/product/v0.6.10/design.py)、线束和导热结构函数，共享 `enclosure/product/` 下的参数库、v0.6.3 板级装配与 `rt2/*-reduced.csv`、v0.6.4 轴向扫描器及 v0.6.7 上盖、隔光架、工装和公差库。v0.6.6 及 v0.6.7 的发布清单提供原资格条件与继承件的对照数据。
- 板级几何基准来自 [pcb_reference.py](../../../enclosure/product/pcb_reference.py) 指定的 `hardware/lceda/baseline/LightRing-v0.6-KiCad.zip` 中的 `light-ring.kicad_pcb`。历史清单里的 `hardware/light-ring.kicad_pcb` 只用作哈希键。另按 [assembly-D.json](../../../enclosure/product/v0.6.10/assembly-D.json) 校验 v0.6.10 的 ePCB、Gerber 包和 `verification/placements.csv`。装配核对 250 个贴片位号和面别，采用当前 CPL 坐标及转角，含 D127、D128 的既有修正。
- `registration.py` 调用 `docs/power-v0.6.10/copper.py` 解析实际阻焊和钻孔，核对 479 个顶面开窗、4 个安装孔、声孔、76 颗 LED 及其 76 颗电容与隔光架的投影关系。
- 验证起始时调用 [release.inputs](../../../enclosure/product/v0.6.10/release.py) 检查原发布基准，依赖仓库中的 `assembly-mesh/`、正式 CAD、结构 BOM 和验收表，并读取原热学输入清单和 42 项固件源文件清单。随后独立生成所有 CAD。原 STEP、STL、DXF 只用于比对与原版资格复核。未把旧几何复制成新文件。
- 结合原结构库重做试装片。历史 `test-stack-rear` 局部试片含 v0.6.7 的通风槽段，按原参数生成这个扇区。当前整机、实际打印底座、孔距支承验证和热学场景全部使用 v0.6.10 的封闭底座。

### 补回的五项工程依据

| 早期工程相对路径 | 原文件 SHA-256 前 12 位 | 采用范围 |
| --- | --- | --- |
| `v0.6.4/generate.py` | `8c6dc124a79c` | `manufacture.board_reference` 恢复独立 PCB STEP 输出调用，使用本版本的 PCB 实体、颜色和标记。 |
| `v0.6.7/adjust.py` | `0c68981ac368` | `adjust.py` 生成并回读四种调节下框，验证仅四个软垫落座区变化。 |
| `v0.6.7/registration.py` | `45866016c5cd` | `registration.py` 使用新 STL、v0.6.10 Gerber 和 CPL。 |
| `v0.6.7/coupon_check.py` | `9dd6dac2ed8a` | `coupon_check.py` 核对试片、三种六角窝、四孔托具、封闭底座和拆卸工具。 |
| `v0.6.8/output/checks.json` | `773d1d63251d` | `history.json` 仅保留公开比对所需的场景哈希、旧输入锁、位姿修正、LED 数量和线束摘要。旧路径不作为输入打开。 |

## 判定边界

每个正式 STL 都按字节比较。STEP 导出日期、OCCT 产品序号和 XCAF 显示顺序可随进程不同。检查器分离这些元数据，将着色追溯到对应几何实体，再比较所有几何记录、拓扑、标记和变换。数值误差上限为 `1e-8`，文件声明的长度不确定度字段另允许 `1.01e-7 mm` 的差异。输出清单始终记录本次真实哈希。整机额外回读 879 个实体，复核包围盒、质心、体积及 47 组归属。历史比对要求移除五个铜片相关文件，原场景只允许底座网格和场景元数据发生变化。

这些检查验证参数、几何和数值复现。PCB 和电子件是已锁定基准与器件装配包络。壁厚采样不能覆盖每一个连续点。弹臂采用 2D 小应变线弹性近似。胶层贴合、电芯实际膨胀、SLA 批次收缩、卡扣疲劳、拆装手感、温升与最终发光仍需实物验收。
