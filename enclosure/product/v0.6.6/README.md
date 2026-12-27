# Light Ring · 结构 v0.6.6

[结构整包](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-kit.zip) · [离线 3D](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-3D.zip) · [播放装配影片](film/README.md) · [首件手册](manual.html) · [公差与干涉](fit.md) · [实测选配](measure.html) · [五套采购](procurement/README.md) · [发光试验台](optics/bench.html)

**按原长安装市售 M2×12 黄铜半圆头内六角全牙螺钉。** 四颗螺钉从灯面穿过隔光架小耳、绝缘垫圈和主板，拧入底座的普通六角螺母。上盖仍用三只暗扣。上环的四个压垫支承在下架独立平座上，避开弧形头及其内六角孔。

当前状态为 **可以试打首件，尚未完成实物验证**。先试配五金与局部试片，再印一套整圈，确认夹紧、合盖、按键、声道及光效后再印其余四套。未做电商下单或询价。

![整机分层与两种真实径向剖面](preview/overview.png)

## 选对版本

| 项目 | 本版用法 |
|---|---|
| 可复用 | v0.6.2 主板、76 颗灯坐标、603450 参考电池含保护板包络和安装位置保持。v0.6.5 前盖与标准键帽的 STEP 和 STL 可直接沿用 |
| 必须配套更换 | v0.6.6 底座、四耳下架、连续上环、2.5 × 5 × 0.50 PA66 平垫和四孔托具。旧版短螺钉、薄硬垫和低头压垫方案不混装 |
| 外形 | 外径 80，壳厚由 17.94 增至 19.34，含键帽 20.34，含未压脚垫 22.84。底座高 12.00，底板向外增加 1.40，内部电池托面仍为 Z −8.60。尺寸均为 mm |
| 参照系 | 灯面朝人，USB-C 向下，原点为板中心灯面。+Z 朝前盖，角度从右侧逆时针计。顶部为 90°，导音管在左下 250° |

## 准备文件

[下载 STEP](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-step.zip) · [下载 STL 和工装](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-print.zip) · [4K 爆炸图](https://github.com/vegure/light-ring/releases/download/v0.6.6/Light-Ring-v0.6.6-exploded-4K.png) · [下载装配视频](https://github.com/vegure/light-ring/releases/download/v0.6.6/LightRing-ME-v0.6.6-assembly.mp4)

在 GitHub 上查看三维模型时，请先下载离线 3D 包，解压后用浏览器打开 HTML。分步影片、选配工具、首件手册和光学演示请完整解压结构整包，从 [index.html](index.html) 进入。

复现时请使用 [v0.6.6 完整工程](https://github.com/vegure/light-ring/tree/v0.6.6)，其中包含生成脚本、电子工程和基准数据。 装配记录里的 `hardware/light-ring.kicad_pcb` 是历史标识。建模时从 `hardware/lceda/baseline/LightRing-v0.6-KiCad.zip` 读取经过 SHA-256 校验的板文件，另用 v0.6.2 生产资料核对。无需替换工作区的 PCB。

普通通风版是默认首件。所有 STL 已按打印方向导出，使用 mm 和 100% 比例。单件 STEP 用于加工与量测，三份总装 STEP 都含元件包络、LED、PCB、导音管、电池及装配五金。按键帽为未按下状态，暗扣处于合拢位置，软垫按压缩厚度显示。PCB 是装配校核模型，电子生产仍以嘉立创工程及生产文件为准。

| 装配选择 | 总装 STEP | 底座打印件 |
|---|---|---|
| 普通通风版 · 推荐 | [整机](output/step/light-ring-vent.step) | [rear-vent.stl](output/stl/rear-vent.stl) |
| 取消侧面通风槽 | [整机](output/step/light-ring-closed.step) | [rear-closed.stl](output/stl/rear-closed.stl) |
| 选装扬声器 | [整机](output/step/light-ring-speaker.step) | [rear-speaker.stl](output/stl/rear-speaker.stl) · 另备扬声器与线束 |

| 各版共用，一台各一件 | 打印 STL | 单件 STEP |
|---|---|---|
| 前盖 | [front](output/stl/front.stl) | [自由状态](output/step/front.step) |
| 默认键帽 | [button](output/stl/button.stl) | [键帽](output/step/button.step) |
| 下架 | [baffle](output/stl/baffle.stl) | [四耳下架](output/step/baffle.step) |
| 上环 | [upper](output/stl/upper.stl) | [连续上环](output/step/upper.step) |

另有 [PCB 参考 STEP](output/step/pcb-v0.6.2.step)、[试打卡](print.txt)、[四孔托具](output/tools/cradle.stl)和[塑料起盖片](output/tools/lift.stl)。托具印一只，起盖片印三片，一批共用。spacer 模型只作尺寸样片，五套实装采用外购硬质绝缘件。

## 首次装配

[在线播放装配与拆盖](film/README.md) · [离线分步播放](film/index.html) · [本地 MP4](film/assembly.mp4) · [中文字幕](film/assembly.zh-CN.srt)。4 分 23 秒，分 8 章。可打开「逐镜暂停」，每做完一步再继续。整包请完整解压后打开网页。独立三维预览只要 [assembly.html](preview/assembly.html) 一个文件。

1. **先试片**。建议 0.40 mm 喷嘴，底座及其对应试片首层 0.24，其他件首层 0.20，后续统一 0.10。按各自正式件的材料、打印方向和切片参数打印螺母窝、卡扣对、四孔样框和带压垫座的叠层截段。实测窝、孔、上下环高度、桥接和首层外扩。按试打卡检查 0.45 厚的托圈薄边是否有连续路径，不得有缺线或裂缝。
2. **先托住螺母**。底座外底向上，放入四枚黄铜螺母。将托具四个中空六角凸台朝向螺母，缺口对 USB-C。平放到底，握住两件一起翻正。先不贴封贴或脚垫。
3. **先用惰性样块**。检查保护板、引线、探头和绝缘的空间。PCB 灯面向上，沿 USB-C 缺口垂直落板。四孔各放一片白色 PA66 硬垫。下架声管座对准左下的 Ø0.50 板孔。下架反转半圈也能上螺钉，须目视对光确认，不能把针探入声孔。
4. **从灯面拧入四颗 M2×12**。先取下上环。试配平头直杆内六角，伸入下架的杆身外径 ≤4。四颗全部手动起牙后，按右上、左下、左上、右下对角交替收紧到贴合。头下圆角或凸肩须能进入耳孔，头底平整贴实。若未贴合就顶住，退出查同心、毛刺、螺纹和托具，禁止硬拧。标记螺头位置，检查耳面压痕及板弯。
5. **撤托再封底**。实测尾端穿出及膜距，核对[四孔计算](measure.html)。穿出宜至少一牙距 0.40，低于 0.20 拒用，0.20–0.40 单独复核全牙与倒角。扣除膜内凹后距膜 ≥0.25。螺尾到平贴内面名义 1.30。通过后把四片 Ø8 防掉贴直接居中贴在外底，覆盖六角窝，再贴四个平底脚垫，检查不摇晃。
6. **干装并量压垫**。不贴软垫，托住上环使其入盖槽贴到底，测四对平座的实际闭合空隙。标准 0.84 配含胶 1.00 的软垫，名义压缩 16%。用[实测选配页](measure.html)检查四处，目标 10%–25%。再将四片 Ø3 单面背胶软垫贴在上环底面对应位置，居中贴平，胶面朝上环。
7. **导音与按键**。装好上环，将外径 3、内径 1.5 的柔软黑色管对准左下声道。按实测密封面净高配管，名义 5.84。推荐分层时约 5.80，实际以合盖测量为准。将键帽从盖内放入，支住帽顶，USB-C 舌边对正。沿轴向轻压三点，确认同时扣合，检查全周接缝、按键常开与回弹。软垫、导音管的反力和实际遮光、声学表现仍需测量。

![锁紧顺序与右下孔实剖](preview/mount.png)

## 装配偏差怎么处理

- 压垫过紧时降低四个平座，试 [down10](output/adjust/baffle-down10.stl) 或 [down20](output/adjust/baffle-down20.stl)。过松时升高，试 [up10](output/adjust/baffle-up10.stl) 或 [up20](output/adjust/baffle-up20.stl)。10、20 分别代表 0.10、0.20 mm。每台只用一件下架，先看实测选配建议，换件后再测。不要靠垫螺钉头、强压上盖或叠胶补差。
- 若压杆过长，按测得的空程改用 [短 0.10 键帽](output/tools/button-minus-10.stl) 或 [短 0.20 键帽](output/tools/button-minus-20.stl)。不要同时加厚法兰。检查常开、到底、回弹和晃动。
- **拆盖**时断电、拔线，3 片起盖片由 91°、233°、334° 的浅口进入。斜面向上，分小步交替推至止挡，沿轴向取盖。取下键帽、软管和上环后可接触螺钉。拆卸螺钉前先托住底面，留意螺母掉落与旧贴失粘，重装时恢复托具，重新检查膜距。不要从 USB-C、通风槽或声孔撬动。
- 暗扣、预压和六角窝止转都不能证明长时间无松动。按[首件记录表](trial.csv)记录初装、10 次和 30 次拆装、静置 24 小时、正常工作温升及冷却后的变化。出现螺头移位、层裂、掉粉、板弯、接缝翘起、声道堵塞、电池压痕或异常温升时先停用。

![试装工装与三片起盖过程](preview/tools.png)

## 其余核查

[设计界限与检查数据](fit.md) · [五套清单 PDF](procurement/LightRing-v0.6.6-purchase.pdf) · [可编辑采购表](procurement/LightRing-v0.6.6-purchase.xlsx) · [光学核查](optics/README.md) · [发光视频](optics/light.mp4) · [三维操作](viewer/README.md)

电池按工程参考最大包络处理，尚未用已购电芯标定。首件电气测试沿用[电芯接线与验收](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md)和 [RT2 安装要求](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md)。机械版号与主板版号分别管理。加厚后的散热性能需要重新验证。
