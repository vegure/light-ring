# v0.6.10 主板 · 供电与温控核对入口

[当前整机热仿真](../thermal-assembly-v0.6.10/README.md) · [充电与温控逻辑](../../firmware/README.md) · [电源与制造说明](../industrial-design/electronics/README.md) · [测试记录空表](measurements.csv)

本目录的版本号对应四层主板。当前应用使用 **v0.6.10 结构与固件**。整机温升、功耗和保护动作以当前整机模型与代码为准。电池仍为 603450 / 1,000 mAh 的参考包络。

## 试验前先核对

1. 查 [U2 数据表](https://www.ti.com/lit/ds/symlink/bq24074.pdf#page=13)及[参考电池规格书](https://www.fpbattery.com/wp-content/uploads/2024/06/fpbattery-603450-3.7V-1000mAh-Lithium-Polymer-Battery-Specification.pdf#page=2)。前者的稳压上限 4.230 V，后者保护板过充门限 4.275 ± 0.050 V，低端为 4.225 V。5 mV 重叠意味着极端配对可能先触发保护。单看典型值不能保证连续充电。实际电池未定，需取得正式充电参数、保护动作与释放范围、厚度和循环膨胀数据。
2. 按[三只手装 NTC](../../hardware/lceda/release/LightRing-v0.6.10-Manual_NTC.csv)和[接线图](../../hardware/lceda/assembly/charge.md)核对独立回路。RT1 与 RT2 用于板温控制。两只贴电芯的探头独立承担充电温度保护，不能与电池负极共线。J2 接 VBAT，J3 接 BATN，不得将 J3 和 J5 相连。
3. 先用无电绝缘样块和浮地双向电池模拟器核对，完成[主板检查](../industrial-design/electronics/README.md#接真电芯前)后再决定是否进入受控实包测试。确认 U2 热源附近贴合、NTC 开短路故障动作、充电禁用与恢复。切断灯光并不等于停止充电。
4. 与[时程](https://vegure.github.io/light-ring/thermal/v0.6.10/#desk)对齐环境温度、桌面、供电、档位与时间。用校准过的独立测点记录电芯两面、PCB 及外壳，并保留保护动作后的热浸数据。第一轮样块或预期持续接触面达到 40 °C 时中止检查。禁止用真实电池复现高温极限工况。

## 当前模型怎样使用主板数据

- [输入校验值](hardware.json)绑定 Gerber 与贴装坐标。[热源位置](spots.json)按板心坐标给出。
- [铜图解析](copper.py)及[几何计算](arcgeom.py)供热网格与影片读取。foil.npy 是板级 2 mm 铜覆盖校验用阵列。
- [栅格重建](../thermal-assembly-v0.6.10/board_raster.py)从四层生产图形积分到 0.025 mm 栅格。对照 [84 × 84 网格的生成方法](../thermal-assembly-v0.6.10/method.md)复核板边铜、孔壁及接触。
- [空白记录](measurements.csv)只定义记录字段，未填入任何模拟或样机读数。
