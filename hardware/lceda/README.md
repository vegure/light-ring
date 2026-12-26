# Light Ring v0.6 · 嘉立创 EDA 专业版

在嘉立创 EDA 专业版中打开 [LightRing-v0.6.eprj3](LightRing-v0.6/LightRing-v0.6.eprj3)。请保留它旁边的 `sch/` 和 `pcb/` 目录。整个 [LightRing-v0.6](LightRing-v0.6/) 文件夹共同组成可编辑工程。已在 macOS 专业版 4.1.140 中重新打开并核验。

**可继续编辑，尚未通过生产检查。** 当前板级 DRC 有 10 项待复核。请使用本目录的工程，避免使用转换器初次生成的同名副本。

## 编辑和保存

- 在 `eda/lceda-v0.6` 分支工作。从 [系统总览](LightRing-v0.6/sch/light-ring/light-ring.esch2) 进入 USB、电源、主控、传感器、音频、LED 驱动及内中外三圈子图。对应板图为 [light-ring.epcb2](LightRing-v0.6/pcb/light-ring.epcb2)。
- 修改原理图后，在 PCB 编辑器中选「设计 → 从原理图导入变更」。先核对器件增删、封装、网络和规则，再应用预期修改。复查 DRC、飞线和铺铜。切分支前保存并关闭工程。
- 保存到仓库内的工作目录。Git 记录本地版本，推送后才更新 GitHub。按下列方式只暂存本工程，提交前查看文件清单。远端为公开仓库。

```sh
# 从仓库根目录执行
git branch --show-current
git status --short -- hardware/lceda
git add -- hardware/lceda/LightRing-v0.6
git diff --cached --stat
git commit --only -m "hardware: update Light Ring EDA design" -- hardware/lceda/LightRing-v0.6
git push origin HEAD:refs/heads/eda/lceda-v0.6
```

## 迁移基线

[原始 KiCad 10 工程](baseline/LightRing-v0.6-KiCad.zip) 保存了导入时的 21 份文件，包含项目配置、十页原理图、板图、本地库和模型。解压到独立目录可回查。此分支从旧提交创建，仓库其他位置的 KiCad 文件可能处于不同版本。以此快照作为 v0.6 迁移依据。专业版后续修改不自动回写 KiCad。

导入时先在临时目录转换为 KiCad 9 兼容语法，使用 KiCad 10.0.9 回读、重铺并对比制板输出，再经专业版「导入 KiCad」生成工程。保留了原有器件、布局和四层结构。在新工程中移除了被误读为全局网名的五个 KiCad 检查标记，恢复器件属性、未装件标志、内层挖空、麦克风声孔与阻焊、钢网开窗及走线锁定。原理图和 PCB 的同一封装副本已对齐。

本地 LED 和 USB-C 封装分别基于 KiCad 10.0.9 库的 `LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm` 和 `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12`。v0.6 调整了丝印和插座短槽，沿用 [KiCad 库许可](https://www.kicad.org/libraries/license/)（[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 及其例外条款）。U15 的封装和模型来自原工程。

| 在专业版工作目录回读的项目 | 结果 |
|---|---|
| 文件及层次 | 10 个图页、10 个配置、1 个 PCB 通过格式检查。12 条跨文件引用信息由载入完整工程复核 |
| [引脚基线](baseline/pins.csv) 与 [网表核对](verification/netlist.json) | 290 个位号、870 个带号引脚，846 个接入 150 条网络，另有 24 个 NC。两端器件关联、逐脚电气和实装属性差异均为 0 |
| 原理图和 PCB | 原理图检查 0 项，PCB 飞线 0 条、网表差异提示 0 条。保留 [10 项 DRC 明细](verification/drc.csv)，坐标采用 KiCad 方向和毫米单位 |
| 物理图形 | 直径 74 mm，640 个过孔、4 个镀槽、7 个非镀孔。8 个铺铜区、3 个禁铺区。实测导出的 316 片铺铜和 855 个锡膏开口已核对 |
| 贴装 | [实装 BOM](baseline/bom-assembly.csv) 与 [原始坐标](baseline/positions.csv) 共 250 件，正面 153、背面 97。31 个裸焊盘或孔位、9 个另行不装的器件不列入实装 |

网表中标记 DNP 的 11 个位号包含已计入裸焊盘的 J6、J7。两者只扣除一次，因此总计排除 40 个位置。

## 继续设计前需知

1. **USB-C 附近的 6 项间距。** D127、D128 的装配包络靠近 J1 的壳脚焊盘与定位孔。原布局最小铜间距约 0.182 mm，D127 本体标称轮廓距壳脚铜边约 0.095 mm。生产前需复核元件公差、贴装偏差与焊锡余量。
2. **4 项禁铺边界。** 导出的铺铜与原版在禁铺边缘相接，原始几何与转换后的差异为纳米量级。保留检查。重新铺铜后需再核四层和内层挖空，当前结论只覆盖保存的填充结果。
3. **网络规则。** Power 9 网与 Rail 1 网的成员已回读。专属布线预设尚未绑定。新布线应核对原线宽与过孔外径/孔径，单位为 mm。Default 为 0.15、0.50/0.30，Power 为 0.40、0.60/0.30，Rail 为 0.30、0.50/0.30。
4. **格式与制造差异。** 导入器略去的 97 条 LED 微短线最长 1.2 µm，全部含线宽落在同网焊盘内。U7.3 用独立阻焊环，环铜弧线离散面积约差 1%。非镀孔位置存在同径铜闪光，需结合钻孔复核。背面丝印字体、字高和三维模型需另查。
5. **坐标导出。** 专业版默认坐标含全部 290 项，J1 与 U7 被标为非 SMD，Mid Y 与基线分别差 1.513 和约 0.327 mm。制作贴片文件时按实装清单过滤，以 Ref 坐标复核定位、面向与旋转。此目录不含可直接下单的生产包。
