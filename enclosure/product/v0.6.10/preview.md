# Light Ring v0.6.10 三维装配

[打开离线三维预览](preview/assembly.html) · [整机](preview/assembled.png) · [外底](preview/base.png) · [电池入仓位置](preview/inside.png) · [爆炸图](preview/exploded.png) · [底座与低脚垫剖面](preview/overview.png)

单独保存 `preview/assembly.html`，用 Chrome、Edge、Firefox 或 Safari 打开。模型、程序和剖面均内嵌，无需联网。若系统文件预览器只显示空白页，请改用浏览器打开本地文件。浏览器优先使用 WebGL 2，若无法初始化则在 CPU 上绘制，拖动时会降低渲染分辨率。

## 查看结构

拖动旋转，滚轮缩放，按住 Shift 或右键拖动平移，双击复位。触屏支持单指旋转和双指缩放、平移。选中画布后，方向键旋转，`+`、`-` 缩放，`R` 复位。用「半透」查看遮挡层，或拖动「透视」分界线对照内外。分解图和区分色用于识别层次，不能据此判断实物颜色或拆卸顺序。

| 查看目标 | 建议入口 | 核查要点 |
|---|---|---|
| 全封闭树脂底壳 | [外底](preview/assembly.html#base) · [内底](preview/assembly.html#inside) · [底板剖面](preview/assembly.html#floor) | 电池下方为连续树脂，无铜片、散热孔或贯穿的金属座。USB、声孔和紧固开口仍保留，未经防水验证。 |
| 低脚垫 | [分离](preview/assembly.html#feet) · [脚座剖面](preview/assembly.html#foot) | 分别选择四个方向，核对嵌深和名义离桌高度，实际受压高度需测量。 |
| 603450 电池 | [胶层](preview/assembly.html#bond) · [剖面](preview/assembly.html#section) · [膨胀余量](preview/assembly.html#clearance) · [六线](preview/assembly.html#wires) | 按实测仓高、包厚、底胶厚度、上膜厚度及单侧增厚量复算。输入值只影响读数。点击 J2–J5、J13、J14 逐一高亮。 |
| 绝缘导热件 | [四段全貌](preview/assembly.html#bridge) · [第 1 段](preview/assembly.html#edge1) | 任选编号查看截面。板背条先定位，锁紧后再补侧缝。胶泥不得闭合为整圈。 |
| PCB v0.6.10 | [灯面](preview/assembly.html#face) · [背面](preview/assembly.html#reverse) · [板温探头](preview/assembly.html#rt) | 两面均保持 USB 向下。器件使用三维简化外形，铜线、丝印和实际焊锡形态请另按电路工程及实物核对。 |
| 隔光与扣合 | [四耳螺钉](preview/assembly.html#screw) · [软垫](preview/assembly.html#pad) · [弹臂根部](preview/assembly.html#root) · [按键](preview/assembly.html#button) | 选择安装点或切换三个暗扣，移动滑杆检查锁紧、软垫压缩、起盖和按键行程。 |

## 三轮独立试验

**均用无电绝缘样块。** 在「装配步骤」中选 A、B 或 C。每路从独立初态开始，切换路线会复位。严禁用 PCB、螺钉、临时薄片或引线对软包加压。

| 路线 | 要验证的动作 | 停止位置 |
|---|---|---|
| [A 带线试合，8 步](preview/assembly.html#assembly-a) | 灯面向下，等径假线、无粘代用片、两叠临时薄片和双面托具保持就位。只合底，不翻正。 | [原路提壳](preview/assembly.html#step-remove)，板和假包仍受支承。不锁下架、不补侧缝、不合盖。 |
| [B 整机干装，20 步](preview/assembly.html#assembly-b) | 无引线、无粘接、无临时薄片。独立放稳假包，再单独装板、锁下架、补四段侧桥、合盖并拆检。 | 先解除侧桥，确认无复粘，再退螺钉、取下架及硬垫，[单独提板](preview/assembly.html#step-boardlift)，假包留在底座。 |
| [C 粘接样件，23 步](preview/assembly.html#assembly-c) | 带假线的可牺牲样件试粘候选胶。待固定后，[双面承托翻正](preview/assembly.html#step-turn)，撤接件托，[抽片并清点](preview/assembly.html#step-extract)，才能锁紧、补侧缝和合盖。 | [上盖拆解](preview/assembly.html#disassembly)止于取盖、键帽、导音管和上环。已粘电池禁止松板、提线或撬包。 |

紫色为四孔螺母托具，蓝色为接板治具。橙色临时薄片只显示支承通道包络，片尾高出合盖空间。薄片须在下架装入前全部取出。实际还需独立架高的支承台和夹持工具，按[倒装与取片](mechanical.md#倒装与取片)与[侧桥工艺](edge-fit.md)执行。

## 验证范围

预览逐顶点对照本版装配场景的 47 组网格、667,068 个三角面。另核对五处工装放置及临时支承包络，后者不属于成品和打印件。程序读取实际场景剖线，校核底板、脚座、电池层叠、四段导热件、引线、紧固和暗扣位置。

滑杆演示名义几何及简化位移，未计算卡扣受力、黏附、抽片阻力、胶泥复粘、接触热阻或线材疲劳。计算余量及可视剖面均不能替代实物检查。图中未模拟发光效果。

## 从装配场景重新生成

在本版结构目录运行。令 `SCENE` 和 `FIXTURES` 分别指向 CAD 导出的装配场景及工装目录，`BIN` 指向可写的临时目录。工装目录应含 `cradle.stl`、`receiver.stl`、`lift.stl` 和 `packing.stl`。浏览器测试和剖面总图使用本机 Playwright 与 Chrome，静帧使用 C++17 和 Cairo。

```sh
python3 -B viewer/build_viewer.py "$SCENE" preview/assembly.html --fixtures "$FIXTURES" --plain
python3 -B viewer/check_preview.py "$SCENE" preview/assembly.html --fixtures "$FIXTURES"
node viewer/check_ui.cjs preview/assembly.html
node viewer/overview.cjs preview/assembly.html preview/overview.png

c++ -O3 -std=c++17 studio.cpp $(pkg-config --cflags --libs cairo) -pthread -o "$BIN/studio"
"$BIN/studio" "$SCENE" assembled 1440 20 preview/assembled.png
"$BIN/studio" "$SCENE" base 1440 20 preview/base.png
"$BIN/studio" "$SCENE" inside 1440 20 preview/inside.png
"$BIN/studio" "$SCENE" stack 1440 20 preview/exploded.png
```

如需分组执行浏览器回归，设置 `LR_PREVIEW_GROUP` 为 `desktop`、`mobile` 或 `fallback`。三组分别覆盖桌面交互与装配路线、模拟触控和八档宽度、关闭 WebGL 2 后的软件绘制。
