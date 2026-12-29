# Light Ring 整机结构

**[v0.6.10 全封闭机身](v0.6.10/README.md)** · [三维装配](https://vegure.github.io/light-ring/v0.6.10/#explode) · [机械与公差](v0.6.10/mechanical.md) · [打印材料与五套报价](v0.6.10/production/README.md) · [光学仿真](v0.6.10/optics/README.md)

当前外径 84 mm，含键帽与脚垫总高 20.84 mm。三点暗扣固定透光上盖，M2 × 12 螺钉把四耳下架与主板固定在底座上。底面为无通风孔的塑料整板，四段绝缘导热件从主板边缘接到侧壁。先以无电假包验证。粘接后只拆上部。

[STEP](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-STEP.zip) · [正式打印件](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-SLA.zip) · [工装与选配件](https://vegure.github.io/light-ring/files/LightRing-v0.6.10-Fitting.zip) · [装配验收](v0.6.10/acceptance.csv)

## 历史结构 · v0.6.9

[原装配和数字模型](https://github.com/vegure/light-ring/tree/95dd321e9ebe09c1aea18859100b8ad3ade1e78a/enclosure/product/v0.6.9)与[当时的线上装配](https://vegure.github.io/light-ring/v0.6.9/)留作追溯。v0.6.10 的打印件沿用这些几何，下载时请整套取用当前版的结构件和主板生产资料。

## 历史结构 · v0.6.7

[通风版](v0.6.7/README.md)与[在线装配](https://vegure.github.io/light-ring/v0.6.7/#explode)仅供查阅。不同版本不能按文件名混用零件。

## 历史结构 · v0.6.6

**[v0.6.6 结构、首件试打与装配](v0.6.6/README.md)** · [4K 爆炸图](../../video/v0.6.6/Light-Ring-v0.6.6-exploded-4K.png) · [在线装配影片](v0.6.6/film/README.md) · [离线 3D](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-3D.zip) · [STEP](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-step.zip) · [STL](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-print.zip)

本版配 v0.6.2 主板和 603450 参考电池。底座高 12.00 mm，使用底装六角螺母和四颗原长 M2×12 黄铜半圆头内六角螺钉。可复用 v0.6.5 上盖和标准按键帽。请从 `v0.6.6/` 取配套的底座、上下隔光件、四孔托具和试片。根目录的 `output/` 与 `preview/` 保留早期模型，切勿混装。

[首件公差检查](v0.6.6/fit.md) · [五套采购清单](v0.6.6/procurement/README.md) · [光学仿真](v0.6.6/optics/README.md) · [完整工程与基准数据](https://github.com/vegure/light-ring/tree/v0.6.6)

## 历史结构 · v0.4

外壳 **Ø80 × 17.94 mm**，含中心按键总高 **18.94 mm**。这是依据[整机方案 v0.4](../../docs/system-design.md) 和[早期 PCB](../../hardware/light-ring.kicad_pcb) 制作的首版试装模型。默认尺寸已通过数字装配检查，尚未实物试装。

[整机 STEP](output/step/light-ring.step) · [爆炸装配图](preview/exploded.png) · [前后盖内侧](preview/inside.png) · [背面视图](preview/back.png) · [几何检查记录](output/checks.json)

**选装扬声器**时，用[扬声器后盖 STL](output/stl/rear-speaker.stl)替换下表的普通后盖。前盖、按键帽、隔光架和紧固件保持不变。另见[带扬声器的整机 STEP](output/step/light-ring-speaker.step)和[安装图、接线空间与检查记录](speaker.md)。本页预览仍为原版。

![整机正面与 USB-C 开口](preview/assembled.png)

图中灯效仅示意外观。实际亮度、均匀度和串光需用打印件实测。

## 打印清单

每件打印一份，单位 mm。单件 STEP 沿用装配坐标，STL 已按下表朝向放到 Z=0。切片时保持 100% 比例。

| 零件 | 文件 | 默认尺寸 | 打印建议 |
|---|---|---|---|
| 前盖 | [STEP](output/step/front.step) · [STL](output/stl/front.stl) | Ø80 × 8.67，含 USB 定位唇 | 磨砂透光 PETG，外表面朝下。扩散面用实心层，检查螺母槽桥接 |
| 后盖 | [STEP](output/step/rear.step) · [STL](output/stl/rear.stl) | Ø80 × 10.6 | 不透光材料，外底朝下。检查四个螺丝沉孔及接口边缘 |
| 按键帽 | [STEP](output/step/button.step) · [STL](output/stl/button.stl) | 帽面 Ø18，法兰 Ø21，总长 6.84 | 透光材料，帽顶朝下。法兰悬空处按需加支撑，清理限位面 |
| 隔光架 | [STEP](output/step/baffle.step) · [STL](output/stl/baffle.stl) | 57.8 × 62.78 × 5.69 | 白色不透光材料，连筋朝下。检查切片中 0.8 厚的环壁是否连续 |

先用[扩散样片和按键试配件](../README.md)选材料和间隙。FDM 首次试打可从 0.4 mm 喷嘴、0.1 mm 层高开始。换材料、工艺或打印机时重新测量。光固化打印需另行安排倾角和支撑，避免在扩散面和按键配合面留下支点。

## 装配用料

| 用料 | 数量 | 模型采用的规格 |
|---|---|---|
| 已贴装 PCB | 1 | Ø74 × 1.6，正面 76 颗 LED 和中心开关，USB-C 在背面 |
| 带保护板的 603450 电池 | 1 | 含保护板 52 × 34 × 6，保护板朝正面视角的右侧 |
| 黄铜低头螺丝 | 4 | M2 × 12，头径 4、头高 1.1，沉孔深 1.2 |
| 黄铜六角螺母 | 4 | M2，对边 4、厚 1.6，侧向装入 |
| 麦克风硅胶导音管 | 1 | 外径 3、内径 1.5，名义长 5.84，实际长度按压缩量试配 |
| FPC 天线、引线、绝缘及固定材料 | 按实物 | 后盖左上方预留天线贴装空间，线材与胶层未建模 |

## 试装顺序

![左侧为前盖内侧，可见螺母槽和按键导向环。右侧为后盖内侧，可见电池限位条、螺柱和 USB-C 开口。](preview/inside.png)

方向以灯面朝上、USB-C 在 6 点钟为准。正面看，+X 向右、+Y 向上，PCB 灯面为 Z=0。翻面操作时按接口和音孔定位。

1. 先用空壳和等尺寸电池样块试配。将前盖外面朝下，从四个螺母座的外侧沿半径向圆心推入螺母，确认孔位对正。
2. 从内侧放入按键帽，让法兰落入导向环。将硅胶管插入音孔座。隔光架的四条低连筋朝 PCB，外圈的绕行位置对准螺母座和音管。
3. 将 PCB 灯面朝前盖，核对四孔、麦克风孔和开关。按键应能回弹，隔光架不应压住灯珠或电容。
4. 核对电池仓和引线出口。电池保护板端朝 +X，引线从右下方留口引出。天线贴在 10–11 点钟侧壁，走线避开 9 点钟方向的磁力计。检查绝缘、胶层和出线占用的空间。
5. 将后盖 U 形槽对准 USB-C，沿板面法向合盖。前盖定位唇应落入槽口。由后盖穿入四颗螺丝，交叉均匀紧固。若接缝无法自然贴合，先检查卡点，不用螺丝强拉。
6. 复测按键中心与边缘的触发和回弹，确认常用 USB-C 插头能插到底，检查导音管是否偏移。首板还需实测扩散、串光、收音和磁力计干扰。

![整机爆炸装配图，标注前后盖、螺母、按键、隔光架、导音套、主电路板、电池和螺丝](preview/exploded.png)

## 调参和重新生成

[parts.py](parts.py) 中的 `Params` 定义尺寸和约束。[board.py](board.py) 从 KiCad 板文件提取板框、孔位、器件坐标及朝向。[build.py](build.py) 构建装配、检查并导出成品。保留仓库目录结构，在仓库根目录用 uv 运行，依赖由脚本声明。

```sh
uv run enclosure/product/build.py --check-only
uv run enclosure/product/build.py
```

默认构建会更新 `enclosure/product/output/` 中的同名 STEP、STL 和检查记录。试配时可将下面的内容保存为 `trial.json`，仅填写要覆盖的参数。

```json
{
  "gap": 4.0,
  "skin": 2.0,
  "clearance": 0.2,
  "cap_delta": -0.2,
  "battery_l": 51.5
}
```

```sh
uv run enclosure/product/build.py --config trial.json --out /tmp/light-ring-trial
```

| 参数 | 默认值 | 调整时的影响 |
|---|---|---|
| `gap` / `skin` | 5 / 1.5 | 灯顶气隙 4–6、扩散面厚 1–2。前盖装配高度 = 0.84 + 气隙 + 面厚。按键帽、导音管与隔光架随之变化 |
| `clearance` | 0.30 | 单边间隙 0.15–0.40，同时影响按键导向、PCB 定位、定位唇和隔光架绕行 |
| `cap_delta` | 0 | 压杆长度偏移 −0.4 至 +0.2。负值增加空行程，正值预压开关。剩余按压距离 = 0.25 − 偏移 |
| `battery_l` / `battery_w` / `battery_h` / `battery_gap` | 52 / 34 / 6 / 0.5 | 长、宽和侧隙决定限位条位置。厚度改变电池包络，后腔保持 7 高。实物超出范围时需复核整机叠层 |
| `rib` / `baffle_gap` | 0.8 / 0.15 | 隔光筋厚度和轴向余量。隔光架高 = 0.84 + 气隙 − 余量。加厚后需核对外圈焊盘 |
| `usb_w` / `usb_h` / `plug_w` / `plug_h` / `plug_seat` | 9.4 / 3.8 / 13 / 7 / 38.7 | 插座开口宽高、插头胶壳沉台宽高和沉台底到圆心的距离 |

## 相对 v0.4 的结构细化

- 螺母座由 Ø6 调至 Ø6.6，六角槽尖端余壁约 0.82。隔光架绕开螺母座、导音管和选装光传感器位置，两道环壁用四条低筋连为一件。连筋位于 19.93°、109.93°、199.93° 和 289.93°，两侧到相邻焊盘各约 0.325 mm。首件重点检查 D138、D144、D150、D156 附近的焊点。
- 前盖装配高度 7.34，短定位唇跨过接缝向后延伸 1.33，故单件高 8.67。后盖采用向上敞开的 U 形口，插座可随 PCB 垂直装入。
- 三圈灯半径为 34、24、15，四个 Ø2.2 安装孔位于半径 28.5 处。声道对准 U7 的实际 Ø0.5 板孔。后盖用分段台阶承托 PCB，给天线留出连续侧壁。

## 检查范围

[默认检查记录](output/checks.json)包含 133 对几何检查，其中 59 对进行了实体求交，未发现超出阈值的体积干涉。检查覆盖 0.25 mm 按键行程、USB-C 垂直装入、12.6 × 6.6 插头胶壳、8.4 × 2.6 金属段和 Ø0.45 声道。四个 STL 均为单一闭合实体，四个零件及整机 STEP 均已回读检查。

本次清理悬空走线后，板框、261 个封装的位置、焊盘和过孔均未移动。上一轮 VLED 修复涉及的 5 个过孔，其焊环外缘到隔光架的最小名义间隙约 0.61 mm。C157 附近的 LED_D56 走线从连筋下方通过。假设板面局部凸起使隔光架整体抬高 0.04 mm，复算后仍无干涉，轴向余量由 0.15 mm 减至 0.11 mm。试装时检查隔光架能否平放。电池极耳朝 J12 所在侧，与新版背面箭头一致。打样条件见[首板评审](../../hardware/reports/prototype-review.md)。

STEP 内的电池、紧固件和贴片器件采用简化外形，未覆盖焊锡、走线、过孔、线材、胶层和未贴装器件。默认电池上下名义余量各 0.5 mm，需根据实物复核。

另用 KiCad 10.0.9 导出的板卡与可用库模型交叉检查，四个结构件均未发现实体干涉。对库中缺少的 LED、J1、U2、U6、SW1 和 U9，另以尺寸包络复核。将 J1 按宽 8.94、高 3.26 的方角包络计算，开口圆角处余量约 0.125 mm。这个位置比直边更紧，首件请用实际插座试配，并检查打印圆角和毛刺。

## 从装配坐标重新渲染

[渲染程序](render.cpp) 直接读取各件的装配网格。它与 CAD 导出分开运行，单独生成 STEP 和 STL 无需 C++ 或 Cairo。以下命令在项目根目录运行，使用 C++17、pkg-config、Cairo、苹方和 Avenir Next。爆炸图标注对应 v0.4 默认件，更换电池或紧固件后请同步修改图注。

```sh
work=$(mktemp -d)
product=enclosure/product
uv run "$product/build.py" --meshes "$work/scene" --check-only
c++ -std=c++17 -O3 "$product/render.cpp" $(pkg-config --cflags --libs cairo) -o "$work/render"
mkdir -p "$product/preview"
"$work/render" "$work/scene" front    1920 24 "$product/preview/assembled.png"
"$work/render" "$work/scene" exploded 1800 20 "$product/preview/exploded.png"
"$work/render" "$work/scene" inside   2160 24 "$product/preview/inside.png"
"$work/render" "$work/scene" back     1600 16 "$product/preview/back.png"
```
