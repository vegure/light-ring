# Light Ring

**三圈光，五种玩法。** ESP32-S3 驱动 76 颗 RGB 灯珠，掌中的灯盘可以随音乐律动，也可以用来找水平、指方向或玩转盘。这里记录它怎样从灯效、四层电路板和可拆外壳，走到打样前的最后几项验证。

**[打开工业设计主页](https://vegure.github.io/light-ring/)**　·　[在线拆解 v0.6.7](https://vegure.github.io/light-ring/v0.6.7/#explode)　·　[看两款底座的温差](https://vegure.github.io/light-ring/thermal/v0.6.7/#lab)　·　[按位号查物料](https://vegure.github.io/light-ring/#bom)　·　[下载生产文件](#生产文件)　·　[首件验证](#首件验证)

## 宣传片 · 84 秒

https://github.com/user-attachments/assets/5058c70e-ccfa-478f-9f6d-0b7baf6f38e0

**[播放 v0.6.7 宣传片](https://vegure.github.io/light-ring/#product)**　·　[竖屏 30 秒](https://vegure.github.io/light-ring/media/short-v0.6.7.mp4)　·　[下载横版 1080p](https://vegure.github.io/light-ring/media/promo-v0.6.7.mp4)　·　[中文字幕](video/v0.6.7/Light-Ring-v0.6.7.zh-CN.srt)　·　[看热仿真影片 · 09:25](https://vegure.github.io/light-ring/thermal/v0.6.7/#film)

**00:09** 整机分解　·　**00:16** 主板正反面　·　**00:28** 氛围灯、音乐律动、水平仪、转盘和指南针　·　**00:52** 选装语音

影片按 Ø84 mm 结构、固件输出和逐灯光场渲染。[分镜与 4K 图](video/v0.6.7/README.md)列出了每一段的依据。语音对话使用预设音轨，实机另需扬声器、语音固件、Wi-Fi 和[自建网关](https://github.com/vegure/light-ring/tree/v0.6.6/voice-gateway)。

> **首件试制前。** 宣传片、三维装配、光学、整机热仿真和打印清单均已更新到 **v0.6.7**。主板和固件沿用 **v0.6.2**。热仿真对比通风和封闭底座，未计选装扬声器负载。树脂热物性、光场、装配和电池保护仍需实测。

[结构设计](#结构设计)　/　[光学仿真](#光学仿真)　/　[热仿真](#热仿真)　/　[四层主板](#四层主板)　/　[树脂打印](#树脂打印)　/　[物料与费用](#物料与费用)

## 结构设计

**拆掉上盖，主板仍锁在底座上。** 四颗黄铜螺钉固定 PCB 和隔光下架的小耳。上环从螺钉上方连续跨过，主亮带不必给贯穿灯面的螺柱让位。上盖靠三处暗扣独立固定。点击爆炸图可以旋转、合拢和逐步拆装。

[![v0.6.7 通风版爆炸图，标注上盖、键帽、导音管、上下隔光件、四层主板、电池参考包络、底座和紧固件。](https://vegure.github.io/light-ring/media/exploded.png)](https://vegure.github.io/light-ring/v0.6.7/#explode)

[看整机](https://vegure.github.io/light-ring/v0.6.7/#shell) · [16 步装拆](https://vegure.github.io/light-ring/v0.6.7/#assembly) · [三楔拆盖](https://vegure.github.io/light-ring/v0.6.7/#disassembly) · [弹臂根部](https://vegure.github.io/light-ring/v0.6.7/#root) · [螺钉剖面](https://vegure.github.io/light-ring/v0.6.7/#screw) · [软垫剖面](https://vegure.github.io/light-ring/v0.6.7/#pad) · [键帽行程](https://vegure.github.io/light-ring/v0.6.7/#button)

1. **用托具装螺母。** 四颗 M2 六角螺母从背面放入，用四孔托具托住后翻正。从灯面装 M2×12 全牙黄铜半圆头内六角螺钉，穿过下架小耳、绝缘硬垫和主板。对角分次锁紧，撤托具后再贴防掉膜。
2. **用软垫托上环。** 四片 Ø3 mm 软垫含胶厚 2.00 mm，合盖后名义厚 1.65 mm，压缩 17.5%。四处都要实测。导音管朝向灯面左下 250°，对准背面麦克风的声孔。
3. **单独拆上盖。** 三片塑料楔从 91°、233°、334° 的开口轮流推进，均匀抬升后沿轴向提盖。保留底座和主板的夹紧力。

[三种底座的数字检查](enclosure/product/v0.6.7/fit.md)覆盖 2,527 对静态组合，其中 453 对精确求交。1,734 对指定装拆路径未见阻挡。柔性引线、焊点和弹性接触有简化，首件要复查线束、暗扣寿命及松动异响。[装配说明与尺寸](enclosure/product/v0.6.7/README.md)

## 光学仿真

**中圈串光减少，外圈内缘仍有暗区。** 逐颗 LED 追踪折射、散射、反射与吸收，再用固件输出的 RGB 码值合成同曝光图。两版都放在 84 mm 画幅内，保证新版边缘也计入统计。

[![同一曝光下两代面盖的出光对比。上排 v0.6.6，下排 v0.6.7。按列分别为彩虹、三色分圈、中圈白光和单灯绿光。](https://vegure.github.io/light-ring/media/compare.png)](https://vegure.github.io/light-ring/v0.6.7/optics/bench.html)

| 同一材料假设下的模拟量 | v0.6.6 | v0.6.7 |
| --- | ---: | ---: |
| 76 颗灯等量发光，正面出光占发射量 | 35.45% | 35.19% |
| 单独亮中圈，正面出光进入相邻两圈的份额 | 8.12% | 7.76% |
| 外圈主亮带沿圆周的变异系数，越小越均匀 | 2.94% | 2.90% |

导音管所在的 250° 区域，外圈主带亮度约为该带平均的 **96.5%**，内缘只有 **72.7%**。如果白色隔光件有 5% 透射概率，新版中圈串光会升到 **9.47%**。首件优先验证白料透光和声管偏位。模拟未标定材料和实际配光，不能换算绝对照度。

[逐灯试验台](https://vegure.github.io/light-ring/v0.6.7/optics/bench.html) · [32 秒双版本对照](https://vegure.github.io/light-ring/v0.6.7/optics/light.mp4) · [导音管附近的亮度图](enclosure/product/v0.6.7/optics/images/outer.png) · [35 组模拟与复算方法](enclosure/product/v0.6.7/optics/README.md) · [光场复核包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-optics.zip) · [原始光场](enclosure/product/v0.6.7/optics/data/)

## 热仿真

**两道侧槽在静止空气里能降多少温？** 在 25 °C 环境中平放架空，持续中亮半小时，通风版比封闭版的主板峰值低约 **0.045 °C**，电芯低约 **0.026 °C**。这点差异远小于树脂热物性和电池装配间隙带来的不确定性。两版都要保留限流、定时降亮和温度保护。

[![封闭和通风底座在相同时刻的四层主板热图。左为中亮半小时，中为接 USB 第 600 秒，右为高温且后盖受阻。](https://vegure.github.io/light-ring/media/sla-map.png)](https://vegure.github.io/light-ring/thermal/v0.6.7/#lab)

**[播放 25 章热仿真影片](https://vegure.github.io/light-ring/thermal/v0.6.7/#film)**　·　[01:05 网格剖分](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=4#film)　·　[03:37 灯珠与热源](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=11#film)　·　[05:03 瞬态求解](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=15#film)　·　[05:53 固定热源对照](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=17#film)　·　[08:13 高温与遮挡](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=23#film)

上图取**同一时刻**，下表取两款底座**各自全程的峰值**。平放时灯面向上，背面架空。主板取四层铜的最高温，电芯取两侧表层和中心层的局部最高温，单独统计保护板和器件封装。表内数字按 **封闭 / 通风** 排列，单位 °C。

| 环境与操作 | 主板 | 电芯 | 可触面 |
| --- | ---: | ---: | ---: |
| [25 °C · 低亮 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=low&t=1800#lab) | 36.94 / 36.91 | 32.47 / 32.45 | 30.40 / 30.39 |
| [25 °C · 中亮后静置 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=idle&t=300#lab) | 35.64 / 35.62 | 29.29 / 29.28 | 28.48 / 28.48 |
| [25 °C · 中亮 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=medium&t=1800#lab) | 44.23 / 44.19 | 38.54 / 38.52 | 34.52 / 34.51 |
| [25 °C · 高亮转中亮 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=boost&t=1800#lab) | 44.34 / 44.29 | 38.66 / 38.64 | 34.62 / 34.60 |
| [25 °C · 中亮 60 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=long&t=3600#lab) | 45.88 / 45.83 | 40.47 / 40.44 | 36.12 / 36.10 |
| [25 °C · 边充边亮 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=usb&t=600#lab) | 45.99 / 45.99 | 30.93 / 30.92 | 29.51 / 29.50 |
| [35 °C · 高亮转中亮 30 分钟](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=warm&t=1800#lab) | 47.27 / 47.24 | 42.85 / 42.84 | 40.66 / 40.65 |
| [35 °C · 同上且背面散热受阻，堵住侧槽](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=blocked&t=1800#lab) | 48.47 / 48.44 | 44.38 / 44.36 | 43.10 / 43.09 |

- **先固定热源。** 两款底座还相差两处挡片与局部气隙。让 162 路热源按秒完全相同，在同一个通风底座上仅开关换气。中亮半小时，气流带走约 0.047 J（平放）或 0.687 J（竖放），整机产热约 2,027 J。换气单独带来的 PCB 降幅约 0.0004 / 0.006 °C。[对照计算](https://vegure.github.io/light-ring/thermal/v0.6.7/#air)
- **再看温控。** 边充边亮时，两版各降额 20 次，恢复时间错开。[第 600 秒](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=usb&pose=flat&t=600&plot=pcb_C&curve=delta#lab)的板温相差 3.79 °C，但各自峰值相差不到 0.01 °C。低电量、5.25 V 和 RT2 贴合偏差叠加时，通风版 [U2 封装节点](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=corner&pose=flat&layer=L4&t=1736&plot=U2_C#lab)达 55.2 °C，结温还需另测。
- **首轮台架到线即停。** 等效电芯或可触面达到 **40 °C** 即停止试验。25 °C 持续中亮，封闭、通风版的电芯约在 45 分 32 秒和 46 分 07 秒到线。35 °C 高亮转中亮约在 6 分 07 秒到线。此后的温度仅用于风险推演。
- **复算与误差。** 5 个打印件按嘉立创 8001、9600 和 JLC Black 建模，1 mm 网格、47,422 个热节点，固件每 10 ms 更新，热网每秒求解。比热、导热率及部分密度取同类树脂的代理值。只将电芯中心向主板或底座各偏 0.25 mm，两种假设下的电芯峰值就相差约 1.93 °C。优先实测电池位置、接触和背面遮挡。[物性依据](docs/industrial-design/thermal-v0.6.7/method.md#sla-热物性)

[25 章文字与数据索引](docs/industrial-design/thermal-v0.6.7/film.md) · [16 种工况与 64 组结果](https://vegure.github.io/light-ring/thermal/v0.6.7/#pairs) · [交互热场](https://vegure.github.io/light-ring/thermal/v0.6.7/#lab) · [复算说明](docs/industrial-design/thermal-v0.6.7/README.md) · [模型与脚本](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-solver.zip) · [逐秒 CSV](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-timeseries.zip) · [下载热仿真 MP4](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.mp4) · [中文字幕](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.zh-CN.srt)

## 四层主板

**Ø74 × 1.6 mm，FR-4 四层，外铜 1 oz、内铜 0.5 oz，绿油白字、沉金、过孔双面盖油。** 外、中、内圈分别布置 36、24、16 颗灯。主板正面有 153 个贴装位，背面有 97 个。

[![PCB v0.6.2 双面装配示意。正面为灯环和按键，背面为 ESP32-S3、惯性传感器、磁力计、功放和底进音麦克风。](https://vegure.github.io/light-ring/media/pcb.png)](docs/industrial-design/electronics/README.md)

| 嘉立创工序 | 设计数据 | 投产前要确认 |
| --- | --- | --- |
| 四层板与 USB 差分 | JLC04161H-3313，目标 90 Ω ±10%。线宽 / 铜边间距在 L4 为 0.16 / 0.24 mm，L3 为 0.14 / 0.26 mm | 索取两种截面的实做叠层和阻抗计算，首板双向插拔、枚举和传输 |
| U9 四球 WLP | 球距 0.40 mm，阻焊桥名义宽 0.09 mm，4 个 Ø0.24 mm 锡膏开口 | 局部钢网建议 0.08 mm，确认减薄边界、脱模与 X 光检测 |
| C26、C27 软端头 | [C49296929](https://item.szlcsc.com/51750887.html)，TDK 0402、1 nF、50 V、X7R。锡膏窗已缩至 0.42 × 0.52 mm | 卷盘与软端头目录号须能追溯，制网避免二次缩孔 |
| 双面 SMT | 290 个板上位置扣除 31 个裸盘或孔位及 9 个空贴位，实装 250 件 | 工艺边、Mark 点、坐标和钢网同版。复核 J1、U7 吸取点及 LED 极性，保持 Ø0.50 mm 声孔畅通 |

[嘉立创 EDA 工程](https://github.com/vegure/light-ring/tree/v0.6.6/hardware/lceda) · [灯面](https://vegure.github.io/light-ring/v0.6.7/#face) · [背面](https://vegure.github.io/light-ring/v0.6.7/#reverse) · [Gerber 图、料号和工艺依据](docs/industrial-design/electronics/README.md) · [固件与测试](https://github.com/vegure/light-ring/tree/v0.6.6/firmware)

## 树脂打印

**通风版首件按嘉立创 SLA 评估。** [JLC Black 的材料说明](https://www.jlc-3dp.cn/technicalColumnsDetails/47786.html)列出低于 25 °C 和相对湿度低于 38% 的条件，需向厂商核实对后固化件的适用范围。热变形温度不能代替长期使用温限。 [官方工艺参数](https://www.jlc-3dp.cn/processParam)给出的百毫米内树脂件一般尺寸精度参考 ±0.20 mm，孔径参考 ±0.30 mm。局部间隙和四处预压还受收缩、翘曲和支撑残留影响，需要用同一批次材料试配。

[![上盖卡扣、根部有限元应变、底装螺母和隔光架压垫的尺寸剖面。](https://vegure.github.io/light-ring/media/sections.png)](enclosure/product/v0.6.7/fit.md)

| 打印件 | 嘉立创树脂 | 关键验收点 | 五套件数 | 120 小时试算 |
| --- | --- | --- | ---: | ---: |
| 上盖 | [8001 半透明][8001] | 弹臂厚 1.50 mm，根缝 0.60 mm，R0.70。清除支撑，检查槽底 0.80 mm 薄壁 | 5 | ¥58.75 |
| 键帽 | [8001 半透明][8001] | 确认无预压、能回弹 | 5 | ¥8.85 |
| 四耳隔光下架 | [9600 哑光白][9600] | 壁厚 1.00 mm，查四耳共面和导音管方向 | 5 | ¥8.85 |
| 连续隔光上环 | [9600 哑光白][9600] | 四点压缩 10%–25%，每点反力大于零且不超过 14.1 mN | 5 | ¥8.85 |
| 通风底座 | [JLC Black][black] | 4.40 mm 六角窝配 4.00 mm 螺母，查止转、清缝及 USB-C 入口 | 5 | ¥104.00 |
| **正式件合计** | **5 款** | **每套 ¥37.86** | **25** | **¥189.30** |

[8001]: https://www.jlc-3dp.cn/materialDetail/834f581a7e074c66a07fce174e1f9503.html
[9600]: https://www.jlc-3dp.cn/materialDetail/042b67386b1645a58c241d01a729d450.html
[black]: https://www.jlc-3dp.cn/materialDetail/282e5458e1724a469e7c802bb7fab2c8.html

四孔托具 1 件、拆盖楔 3 件共用一组，选 [9000HE 白色](https://www.jlc-3dp.cn/materialDetail/eb15acd2d5ff494dbdb993433a215d7e.html)。四处软垫需匹配同一个下架高度。单臂压入时根部峰值应变估算为 0.802%，尚无疲劳寿命数据。[打印要求](enclosure/product/v0.6.7/print.txt) · [试片与装配顺序](enclosure/product/v0.6.7/README.md) · [填写首件记录并导出 CSV](https://vegure.github.io/light-ring/v0.6.7/measure.html)

## 物料与费用

**[查整机物料、立创编号与贴装位置](https://vegure.github.io/light-ring/#bom)**　输入 U9、D127 或 C49296929，查看对应型号、封装、立创商城与嘉立创 SMT 链接。可在一套和五套之间切换。

| 分项 | 单套净量 | 五套净量 | 清单与计价范围 |
| --- | --- | --- | --- |
| 裸 PCB | 1 块 | 5 块 | [板厂工艺单](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-process.txt)，按叠层、表面处理与拼板要求核价 |
| 元器件 | 48 种贴片共 250 件 | 1,250 件 | [立创料号全表](docs/industrial-design/electronics/bom.md) · [电子备料 CSV](docs/industrial-design/electronics/bom.csv)，另核库存、起订量及损耗 |
| SMT | 双面，153 正 + 97 背 | 765 正 + 485 背 | [逐位号与坐标](docs/industrial-design/electronics/placements.csv)，按钢网、工艺边、双面贴装与检测单独核价 |
| 后焊探头 | 104NT 两只、103AT 一只 | 10 + 5 只 | [探头清单](https://vegure.github.io/light-ring/electronics/release/Manual_NTC.csv)，不计入贴片 |
| 五金与软料 | 螺钉、螺母、硬垫、软垫、防掉贴和脚垫各 4，导音管 1 | 各 20，导音管 5 | [规格与到料验收](enclosure/product/v0.6.7/production/nonprinted.csv)，电池和线材另计 |
| SLA 打印 | 5 款各 1 件 | 25 件 | [官方试算截图](enclosure/product/v0.6.7/production/evidence/five.png) · [逐件明细](enclosure/product/v0.6.7/production/quote.csv) |

**打印报价仅覆盖树脂件。** 2026 年 12 月 28 日嘉立创国内站未税试算，不含运费。120 小时档首件含工装和三种试片为 **¥55.71**，五套正式件含一组工装为 **¥196.38**。裸板、电子料、SMT 及另购件尚需按当日条件核价。[切换 7 种组合和 3 档交期](https://vegure.github.io/light-ring/#quote) · [全部截图与材料依据](enclosure/product/v0.6.7/production/README.md)

## 生产文件

| 工序 | 可直接取用的文件 |
| --- | --- |
| 首件试配 | [10 款 12 件 STL 包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-trial.zip) · [数量和材料 CSV](enclosure/product/v0.6.7/production/trial.csv) |
| 五套通风版 | [5 款 25 件 STL 包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-five.zip) · [五套用量 CSV](enclosure/product/v0.6.7/production/five.csv) |
| CAD 与备选件 | [总装和单件 STEP](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-step.zip) · [全部 24 个打印选项](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-print.zip) · [逐件查看](enclosure/product/v0.6.7/output/) |
| 制板与制网 | [Gerber](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-Gerber.zip) · [钢网](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-Stencil.zip) · [工艺单](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-process.txt) |
| 双面 SMT | [实装 BOM](https://vegure.github.io/light-ring/electronics/release/Main_BOM.xlsx) · [贴片坐标 CPL](https://vegure.github.io/light-ring/electronics/release/Main_CPL.xlsx) · [原始生产目录](https://github.com/vegure/light-ring/tree/v0.6.6/hardware/lceda/release) |
| 版本与校验 | [工程资料索引](docs/industrial-design/README.md) · [在线文件 SHA-256](https://vegure.github.io/light-ring/files/SHA256SUMS.txt) · [结构目录 SHA-256](enclosure/product/v0.6.7/manifest.sha256) |

打印时只取单件 STL，按毫米 1∶1。**装配 STEP 中卡扣和软垫已变形，不能直接拆出来打印。** 备选底座、调高件与试片按需选用。贴片请使用上表专用 BOM 和 CPL，整机采购总表包含后装和选装件。

## 首件验证

- [ ] **断电干装。** 先用绝缘样块量净空。查四孔、三扣、软垫反力、按键、声路、USB 插拔和电池余隙。室温拆装至少 20 次，24 / 72 小时复查异响、白化与变形。
- [ ] **核对电池保护。** 603450、1 Ah 为参考款，整包暂按 53 × 34 × 6 mm 预留。充电上限 4.230 V 与参考保护板过充下限 4.225 V 重叠 5 mV。先按[接线与台架验收](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md)使用浮地双向电池模拟器，**禁止短接 J3 和 J5**。保护参数、温度窗口和膨胀空间核准前不接真电芯。
- [ ] **限流验证整机。** 检查 U2 顶面的 [RT2 探头](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md)和两只独立电芯探头。验证高亮最多 60 秒、外供 RGB 预算最多 100 mA。用等效热试件对比通风与封闭底座，等效电芯或可触面达到项目 40 °C 停止线即停。固定曝光测串光，再测拾音、磁干扰和选装扬声器。

---

**版本索引**　[当前结构 v0.6.7](enclosure/product/v0.6.7/README.md) · [配套主板与固件快照](https://github.com/vegure/light-ring/tree/v0.6.6) · [后续电子开发分支](https://github.com/vegure/light-ring/tree/eda/lceda-v0.6) · [旧版 v0.6.6 装配影片](enclosure/product/v0.6.6/film/README.md) · [旧版三维](https://vegure.github.io/light-ring/v0.6.6/) · [v0.6.6 发布页](https://github.com/vegure/light-ring/releases/tag/v0.6.6) · [旧版 PETG 热模型](docs/industrial-design/thermal/README.md) · [历史演示](video/history/README.md)

本仓库主分支的早期 KiCad 和固件目录保留作历史参考。复现当前电路请取上方配套快照中的嘉立创 EDA 工程。旧版 Ø80 mm 壳体、工装和 1 mm 软垫不可与 v0.6.7 混用。
