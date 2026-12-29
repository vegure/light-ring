# Light Ring v0.6.10 · 封闭整机温升

> **材料适用范围待确认。** [嘉立创 JLC Black 物性表](https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html)脚注要求使用及保存温度在 25 °C 以下、相对湿度在 38% 以下。模型中的电芯目标与树脂允许使用条件分别判断。标称室温和高温工况用来观察控制动作，不能据此放行壳材。详见[打印材料与询价记录](../../enclosure/product/v0.6.10/production/README.md)。

**[在线查看工况与截面](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk)　[本地页面](index.html)　[全部工况结果](results.md)　[装配结构](../../enclosure/product/v0.6.10/README.md)　[六页检查报告](../../enclosure/product/v0.6.10/inspection.pdf)**

本次使用全塑料底座、四段可拆绝缘导热件和四枚低脚垫。电源与控温使用本版 C 代码，主板为 v0.6.10 四层沉金板，采用装配 D，电池按 603450 1000 mAh 参考包。以下是计算值，**未用样机校准**。项目热目标为 25°C 下电芯热点不超过 40°C。

## 普通室内怎么用

满电、25°C、平放木桌、持续活动 1 小时，电芯热点最高 **33.62°C**，外壳最高 32.35°C。前 15 分钟中档，到时降为低档。中档和高亮合计计时，高亮单次最多 60 秒。静置时 5 分钟待机仍可先发生。不能将结果理解为连续中档 1 小时。

| 25°C 电池供电 | 电芯峰值 | 外壳峰值 | 首次离开中档或发光情况 |
|---|---:|---:|---|
| [满电普通木桌](index.html#desk) | 33.62°C | 32.35°C | 900 s 定时降档，约亮 60 min |
| [始终低档](index.html#low) | 33.16°C | 31.83°C | 约亮 60 min |
| [静置 30 min](index.html#idle) | 28.67°C | 28.67°C | 第 300 s 待机，电芯峰值在 334 s |
| [先高亮 60 s](index.html#high) | 33.63°C | 32.36°C | 高亮结束回中档，863.1 s 热退低档 |
| [厚包叠加不利偏差](index.html#under) | 36.82°C | 34.22°C | 880.1 s 热退，887 s 电芯达到峰值 |
| [不利厚包反复请求高亮](index.html#repeat_under) | 37.09°C | 34.35°C | 636.1 s 结束本轮中档 |
| [接触与功耗同时不利](index.html#dark) | 37.24°C | 34.86°C | 699.1 s 热退 |
| [不利厚包且明显低读，反复请求高亮](index.html#uncal_repeat) | 38.48°C | 35.56°C | 775.1 s 结束本轮中档 |
| [厚包、底部隔热且部分遮挡](index.html#occluded) | 38.82°C | 37.58°C | 767.1 s 退低，2,316.1 s 首次保护熄灯 |
| [普通桌面连续活动两小时](index.html#long) | 33.76°C | 32.56°C | 900 s 退低档，保持低档 |

- 25 °C 普通桌面持续活动一小时，模拟平均 RGB 电流为 **133.39 mA**，平均整机热功率为 **0.770 W**，电池净放电 203.62 mAh。RGB 电流只计发光部分，整机续航需按真实场景测试。
- 普通工况平均电芯自发热约 4.11 mW，从板侧净传入约 156.6 mW，电芯向后壳净传出约 127.2 mW。其余热量涉及储热、保护板和探头等路径。整机传给桌面约 205 mW。各项边界不同，不能相加当作整机热功率。
- 四段侧桥合计平均传热约 38.75 mW。[侧桥完全失效](index.html#noedge)时，电芯约 33.89°C，820.1 s 已触发热退档。普通装配靠限时降档。两组亮度不同，0.27°C 差异只反映闭环运行结果。低脚底隙在 0.30 / 0.50 / 0.70 mm 时对应约 33.50 / 33.62 / 33.71°C。实际脚垫压缩、桌面材质与遮挡都应记录。

## 高温下还会亮多久

下列场景均模拟 1 小时，初始满电。持续活动会使设备保持工作。熄灯后若保护在关机前解除，固件允许低档恢复。累计时长可以大于首次熄灯时间。各温度的峰值不一定同时发生。

| 环境及装配 | 电芯峰值 | 累计有光 | 动作或代价 |
|---|---:|---:|---|
| [28°C 普通](index.html#t28) | 36.34°C | 60.00 min | 459.1 s 提前退档 |
| [30°C 普通](index.html#t30) | 36.72°C | 50.91 min | 288.1 s 退档。第 1,548.1、2,311.1、3,047.1 s 发生限时熄灯，期间有恢复 |
| [32°C 普通](index.html#t32) | 36.62°C | 18.18 min | 712.1 s 首次熄灯，约 1,674 s 关机 |
| [35°C 普通](index.html#t35) | 37.17°C | 5.03 min | 83.1 s 退低，122.1 s 进入 30 mA，302.1 s 熄灯，约 602 s 关机 |
| [35°C 不利厚包](index.html#t35under) | 38.51°C | 5.57 min | 两路低读 0.5°C，第 334.1 s 熄灯 |
| [35°C 厚包低读](index.html#uncal35) | 39.27°C | 7.10 min | RT1 / RT2 分别低读 1.6 / 2.5°C，第 426.1 s 熄灯 |
| [35°C 同样低读，低档启动](index.html#late35low) | 39.40°C | 9.60 min | 第 576.1 s 熄灯。距 40°C 目标仅约 0.60°C |
| [40°C 高温观察](index.html#t40) | 40.82°C | 约 26 s | 开机时已达到保护门限，外壳最高 41.21°C |

30°C 下三次限时熄灯可能影响连续照明。保护回差解除后会恢复受限低亮，未自动回中档。低档启动也可能因为亮得更久而积热更多。普通木桌 35°C 下电芯峰值在 610 s，已经晚于关机。45°C 的[保护观察](index.html#t45)算 20 分钟，启动即关机。禁止用实包追到模拟极端温度。40°C 是电芯比较目标，同时代码也在 40°C **板温读数**动作，二者是不同指标。低于比较线的模型结果不能代替实物验证。

## USB 输入、灯光与充电分开看

| 工况 | 电芯峰值 | 照明表现 | 一小时内电池净变化 |
|---|---:|---|---:|
| [25°C 冷插 USB-C](index.html#usb) | 26.77°C | 第 21.1 s 锁 USB100，累计亮 20.88 s | 充入约 90.88 mAh |
| [35°C 冷插 USB-C](index.html#usb35) | 36.74°C | 第 4.1 s 锁定，累计亮 3.88 s | 充入约 90.37 mAh |
| [35°C 不利厚包冷插](index.html#usb_hot) | 37.16°C | 4.1 s 触发热锁。CE 约第 1,940 s 首次高温禁充 | 充入约 75.86 mAh |
| [25°C 亮灯后插线](index.html#plug) | 32.66°C | 第 600 s 插线，604.01 s 热锁，1,800 s 拔出 | 全程净放出约 130.77 mAh |

前三项初始电量 25%，USB-C 假设可识别的大电流广播。最后一项初始 60%。未曾在纯电池模式确认电池就插线启动时，热锁后保持熄灯。已确认电池且温度允许时，热锁中至多 15 mA RGB。插线时的整机 LED 上限 100 mA 与 USB100 输入限制分属不同环节。输入限制、灯断电、主控关机和硬件禁充都要独立观察。

[35°C 不利厚包先亮后插](index.html#desk_charge)时，从电量 60% 起步。第 60 s 插线，63.01 s 触发热锁与过热熄灯，第 359 s 由贴包 CE 高温禁充。电芯最高 37.54°C，PCB 最高约 47.01°C，U2 等效节点最高约 47.73°C，需在背面布置独立实测点。

[两次插线](index.html#replug)组在第 60 / 960 s 接入，热锁分别发生在 74.01 / 968.01 s。两次之间健康拔线和冷却重新确认后，允许再次识别大电流。连续单次接线未反复打开大电流。

35°C 不利厚包冷插时，CE 温度窗口模型还在第 2,334 s 恢复、3,459 s 再次禁充。软件的同次插线热锁抑制了回到大电流档的切换，硬件温度窗口仍独立工作。充电芯片名义参数、感温接触与保护板实际容差待确认。请先看[充电兼容性](control_notes.md#充电单独把关)与[限流台架](../../hardware/lceda/assembly/charge.md)。

## 装配 D 与复算输入

[本版装配记录](../../enclosure/product/v0.6.10/assembly-D.json)锁定 CAD、PCB、Gerber 和贴片表。[本版计算输入](inputs/tag.json)包含 19 个固件源文件及头文件、贴片表和热源位置表。程序只接受同一签名的求解器、网格和这些输入。[归档输入摘要](inputs/tag-archive.json)用于核对选料前后的差异，不参与现行求解。

本版从生产 Gerber、钻孔文件和装配模型重建网格。70、84、112 三档网格各含 61 个数组，重建结果与求解输入逐字节相同。已重新求解 60 个主工况和 30 个网格或步长对照。与[装配 D 原始记录](https://github.com/vegure/light-ring/blob/91903d29c935c01b2aaec92f1a8cf1cb72505fe3/docs/thermal-assembly-v0.6.9/reference/audit.json)核对后，361,200 个时间步的 73 个归档字段与 128 张热点截面均一致。本版归档使用新的求解签名。

模型使用 249 kΩ / 100 kΩ 分压对应的 3.49 倍换算。分压支路在 3.7 V 下约耗 10.60 µA，模型没有单独分摊相对早期高阻装配增加的 9.54 µA，也没有模拟 C19 的采样瞬态。样机仍需测待机电流、电压采样、板温响应及电芯热点。

## 如何复核

- [建模与假设](method.md) · [温控和恢复](control_notes.md) · [板温测量误差](probe_error.md) · [固件构建与离线测试](../../firmware/VALIDATION-v0.6.10.md)
- [60 个主工况](reference/summary.csv) · [30 个网格或步长对照](reference/resolution.csv) · [审计结果](reference/audit.json) · [原始序列与热点场](reference/histories.zip)。归档包含 90 份 CSV、16 份 8 层截面 NPZ 和 `reports.json`。场数组为百分之一摄氏度，有符号整数 −32768 表示空白格。
- 完整工程和完整离线包均从本目录运行。需要 Python 3.12、[NumPy / SciPy](requirements.txt)、C11 编译器。CAD 环境与计算环境分开。不要用 `python -O`。预览无需安装 Python 或网络服务。

```sh
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 prepare.py --check
python3 geometry_check.py
python3 control.py
python3 probe_error.py --check
python3 verify.py
python3 report.py --check
python3 results.py --check
```

若要重新求解，可用新的空目录先算一组，再补齐全部。主模型直接从归档内的几何网格开始。`bench.py` 只复用签名与工况完全相同的已完成项，失败时不会把临时目录当成结果。`verify.py` 不带参数复核归档，传新目录则对比重算结果。只在重新生成基准且备份旧基准时使用 `--record`。

```sh
D="$(mktemp -d)"
python3 bench.py "$D/run" --jobs 1 --case desk
python3 verify.py "$D/run" --subset
python3 bench.py "$D/run" --jobs 2 --case all
python3 verify.py "$D/run"
node check_ui.cjs index.html "$D"
```

最后一步是可选的本地 Chrome 与 Playwright 回归。几何输入从源头重建还需完整仓库中的 v0.6.10 铜图和来源文件。[网格程序](build_grid.py)接收结构场景目录和 `--output` 指定的全新目录。侧桥截面可以通过 `python3 section.py "$D/edge.csv"` 独立计算。


### 从已发布的 Gerber 和装配场景重建网格

下列命令在完整仓库的本目录中执行。求解器仅需要已冻结的输入。重建铜图另需 Shapely 2.2.0。装配场景使用就位后的几何，不能用为打印导出的自由态零件替换。命令将重建结果放到临时目录。

```sh
R="$(mktemp -d)"
python3 board_raster.py --output "$R/pcb"
python3 build_grid.py ../../assembly-mesh/scene --artwork "$R/pcb" --output "$R/grid"
```

[板层程序](board_raster.py)读取绑定了摘要的四层 Gerber 和钻带。0.025 mm 板图、孔与焊盘表保存在 [artwork](artwork/) 下。用同一组输入复核时，70、84、112 三档网格的每个数组均需与 [inputs](inputs/) 对应文件相同。历史文件名 hardware/light-ring.kicad_pcb 指向受控的[迁移前 KiCad 归档](https://github.com/vegure/light-ring/blob/main/hardware/lceda/baseline/LightRing-v0.6-KiCad.zip)内成员。四层导热铜图来自嘉立创生产数据。
