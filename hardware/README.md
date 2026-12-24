# Light Ring 硬件

用 KiCad 10 打开 [light-ring.kicad_pro](light-ring.kicad_pro)。[原理图](light-ring.kicad_sch)、[四层 PCB](light-ring.kicad_pcb)、项目库表和 [本地符号与封装](lib/) 已随工程保存，无需先运行生成脚本。

板径 74 mm，三圈灯的半径从外到内为 34、24、15 mm。按正面视角，外圈起点为 5°，中圈和内圈起点为 0°，各圈沿逆时针串联。尺寸、电源和传感器朝向见[整机方案 v0.4](../docs/system-design.md)。

## 检查结果与打样注意事项

2026-12-24 用 KiCad 10.0.9 按原有规则检查并比对原理图。[DRC 报告](reports/drc.rpt)显示 **0 项错误、0 个未连接焊盘、50 项警告**。打样前需检查 39 处悬空走线，并确认 J2–J12 是否列入物料清单。这 11 个封装与对应符号的排除设置不一致。

VLED 的 160 个焊盘已全部连通。供电路径包含局部短线和 3 个新增过孔（外径 0.50 mm、孔径 0.30 mm），C157 与 D157 在正面直连。BATN 走线、R17 的 2 脚接地过孔以及 LED_D41、LED_D56、CHG_STAT 已局部调整。In2.Cu 低优先级地铜在中心留出半径 13 mm 的圆形缺口，与中心地铜分开后，覆铜重填已收敛。

[原理图 ERC 报告](reports/erc.rpt) 有 0 项错误、2 项警告，涉及 U8 的 1、2 脚与电源输出的连接。原理图网表与脚本定义的 778 个引脚连接全部一致。两份报告仅记录本次检查，修改设计后请重新运行。

## 核对原理图和布线

在 `hardware/` 目录运行以下命令。报告和网表写到临时目录，`KICAD_CLI` 可指定其他安装路径。

```sh
K=${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
out=$(mktemp -d)
echo "$out"
"$K" sch erc --severity-all -o "$out/erc.rpt" light-ring.kicad_sch
"$K" pcb drc --severity-all --schematic-parity --refill-zones -o "$out/drc.rpt" light-ring.kicad_pcb
python3 scripts/drc_summary.py "$out/drc.rpt"
"$K" sch export netlist -o "$out/light-ring.net" light-ring.kicad_sch
python3 scripts/check_netlist.py "$out/light-ring.net"
```

检查两份报告中的错误、警告、未接通网络和原理图差异。网表脚本逐引脚比对原理图与 [design.py](scripts/design.py) 中的连接定义。工程规则忽略部分丝印和封装库检查，打样前需人工复核。磁力计周围 5 mm 禁布区有灯珠焊盘和供电过孔伸入，首板需验证磁干扰，详见整机方案第 7.3 节。

## 重新生成与导出

**以已保存的 [PCB](light-ring.kicad_pcb) 为准。** 重新运行 Freerouting 无法复现手工布线，生成脚本会覆盖工程文件。请在副本中操作。脚本默认使用 macOS 的 KiCad 库路径。

- [design.py](scripts/design.py) 定义器件、网络和坐标。[gen_sch.py](scripts/gen_sch.py) 据此重建原理图、工程设置与本地库。
- [gen_pcb.py](scripts/gen_pcb.py) 的 `place` 步骤生成布局和 DSN，`finish` 步骤导入 Freerouting 输出的 SES。[route_rest.py](scripts/route_rest.py) 尝试补齐剩余连接。两者均依赖 KiCad 自带的 Python 和 `pcbnew`。
- `sh export.sh` **先删除整个 `hardware/fab/` 目录**，再导出检查报告、原理图 PDF、BOM、Gerber、钻孔、贴片坐标、STEP 和渲染图。如需保留旧版，请先另存。下单前请单独复核检查报告和制造文件。
