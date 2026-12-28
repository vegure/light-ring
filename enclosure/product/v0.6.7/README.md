# Light Ring v0.6.7 · 嘉立创 SLA 首件装配

[工业设计首页](https://vegure.github.io/light-ring/) · [旋转装配](https://vegure.github.io/light-ring/v0.6.7/) · [爆炸分解](https://vegure.github.io/light-ring/v0.6.7/#explode) · [首件实测表](https://vegure.github.io/light-ring/v0.6.7/measure.html) · [打印清单](print.txt) · [五套价格](production/README.md) · [首件验收顺序](#装配顺序)

**状态为通风版首件候选。** 三种底座的名义实体和指定装拆路径已通过数字核查。树脂件还没有打印、试装或做寿命试验。建议先做一套，按四点实测决定是否需要换下架，再决定是否复制四套。五套正式打印件按嘉立创国内站 120 小时档为 **¥189.30**，加一组共用工装为 **¥196.38**。未含税、运费及非打印件。

![灯面、紧固和压垫三维剖面](preview/overview.png)

## 版本边界

| 部位 | v0.6.7 调整和使用条件 |
|---|---|
| 外壳 | 外径从 80 增至 **84 mm**，壳身高 19.34 mm。外侧新增空间用于弹臂和根缝，USB-C 入口的补强安排在内侧。外部夹具、收纳位按新壳复量。 |
| 上盖 | 3 个独立弹臂，厚 1.50、宽 3.40，内根圆角 R0.70，根最窄 0.60，侧隙 0.70。保留三点定位及拆盖浅口。 |
| 底座 | 底装黄铜 M2 六角螺母，窝对边 4.40，沉口 Ø5.50 深 2.20。四孔托具定位，仍用全牙 M2×12 黄铜半圆头螺钉。内侧 USB-C 口薄壁补至 1.10。 |
| 隔光 | 四耳下架和连续上环分开。壁和筋名义厚 1.00，盖槽宽 2.20。四片 Ø3 的单面背胶软垫**含胶厚 2.00**，合盖名义厚 1.65。下架有标准及四个调整高度，每套只用一件。 |
| 冻结件 | 四层 v0.6.2 PCB、器件布置、76 颗灯及 603450 电池参考包络 53 × 34 × 6 沿用。电池仍待定型，不能仅凭包络判断保护电路、膨胀余量与充电兼容。 |

本版默认用通风底座。封闭和扬声器底座是同版备选，另需热和声学验证。避免混用 Ø80 外壳、v0.6.6 工装、旧隔光架和 1 mm 软垫。所有尺寸均为 mm，坐标从灯面看，USB-C 向下。圆心为原点，右方 0°，逆时针计角。背视时左右镜像。

## 先选文件

| 用途 | 文件 |
|---|---|
| 通风版生产件，每套各一 | [上盖](output/stl/front.stl) · [键帽](output/stl/button.stl) · [下架](output/stl/baffle.stl) · [上环](output/stl/upper.stl) · [通风底座](output/stl/rear-vent.stl) |
| 共用工装 | [四孔托具](output/tools/cradle.stl) 1 件和[塑料楔](output/tools/lift.stl) 3 件。可重复使用 |
| 贴合实测后才换 | [平座降 0.20](output/adjust/baffle-down20.stl) · [降 0.10](output/adjust/baffle-down10.stl) · [升 0.10](output/adjust/baffle-up10.stl) · [升 0.20](output/adjust/baffle-up20.stl) · [短杆](output/tools/button-short10.stl) · [长杆](output/tools/button-long10.stl) |
| 整机 CAD | [通风版](output/step/light-ring-vent.step) · [封闭版](output/step/light-ring-closed.step) · [扬声器版](output/step/light-ring-speaker.step) · [主板参照](output/step/pcb-v0.6.2.step) |
| 备料及记录 | [官网逐件核价](production/quote.csv) · [五金、绝缘件和软料](production/nonprinted.csv) · [首件验收及 CSV 导出](https://vegure.github.io/light-ring/v0.6.7/measure.html) |
| 校核与演示 | [公差和干涉](fit.md) · [局部剖面](preview/sections.png) · [三维操作](viewer/README.md) · [逐灯光场](https://vegure.github.io/light-ring/v0.6.7/optics/bench.html) · [32 秒灯效对比](https://vegure.github.io/light-ring/v0.6.7/optics/light.mp4) · [光学报告](optics/README.md) |

**打印只用指定单件 STL，毫米、1∶1。** 上盖 STL 为自由态，整机 STEP 中弹臂为扣合态，软垫也处于压缩状态。不要从装配模型拆出变形后的零件打印。spacer 是外购 PA66 硬垫的几何量规。试片、备用档、装配 STEP 和 PCB 均不属于五件正式打印清单。

## 先验试片

三种基础试片适合先验材料和锁扣。六种扩展试片用于定位偏差来源。没有合适的平行夹具时，以整套首件为准。[试片核查](output/coupon_check.json)列出实物应对齐的基准以及虚拟接触检查。

1. [螺母窝试条](output/stl/test-nut-fit.stl)边缘 1、2、3 道缺口分别对应对边 4.30、4.40、4.50。中间为正式尺寸。使用计划装配的螺母试坐、止转和退出。若只有两侧窝可用，先排查收缩、支撑残留和实物对边。
2. [单扣上件](output/stl/test-latch-front.stl)配[单扣下件](output/stl/test-latch-rear.stl)。对齐 327°、354° 切面，用外部夹具保持平行开合。钩在 343°，拆口在 334°。试片没有整圈定位唇。先验入扣、起盖和白化，再验整机三个扣同时工作。
3. [四孔框](output/stl/test-four-holes.stl)削平边朝 USB-C，小孔朝左下。平放于完整底座，四根 Ø2 光杆应同时自由入孔。框厚 2.50，仅验孔距和支承面，不能代替厚 1.60 的 PCB 检查锁紧高度。
4. 单孔合盖试验配齐[底座截件](output/stl/test-stack-rear.stl)、[等厚见证片](output/stl/test-stack-witness.stl)、[单耳下架](output/stl/test-stack-baffle.stl)、[上环截件](output/stl/test-stack-upper.stl)、[上盖截件](output/stl/test-stack-front.stl)。对齐 10° 和 63° 切面，以外部平行夹具维持闭合。见证片基部厚 1.60，夹持凸点处总高 3.00。H1 仍加一片厚 0.50 的 PA66 硬垫。
5. 单孔防转与平行度须由外夹具维持。需要时在见证片下临时支两根 Ø4 × 7.00 托柱，中心 (22.50, 9.70) 及 (30.00, 9.70)。在 (26.793, 9.715) 垫轴线上，见证片和下架之间可放 Ø3 × 0.50 临时支片。按实测空隙配平，不能顶高下架。托柱、支片和外夹具由试验台提供，正式机内不安装。

## 装配顺序

先在电脑或手机打开[十六步装配预览](https://vegure.github.io/light-ring/v0.6.7/#assembly)和[实测页](https://vegure.github.io/light-ring/v0.6.7/measure.html)。实测页初始为空，演示数据不能用于放行。刷新或关闭前导出 CSV。

1. **干装。** 断电，先用绝缘样块代替电池。查上盖翘曲、三处根缝、薄环边缘、槽底及 USB-C 入口。软尺或直尺无法分辨 0.10 mm 级偏差，需用适当量程的量规和测力工具。先确认四柱、四孔和四托台能同时无阻落座。
2. **底装螺母。** 底座翻转，四颗螺母从外侧放入六角窝，套上四孔托具。夹住托具和底座一同翻正。托具支承螺母，之后再放样块和 PCB。板孔不得强扩，线束避开螺柱、灯环和夹缝。
3. **锁下架。** 每孔从上向下依次为螺钉头、下架耳、PA66 硬垫、PCB、底座柱和螺母。声孔让位朝左下 250°。四孔可在反向时对上，先检查声路再起牙。使用细直杆，对角逐步贴紧。四孔均确认咬合后撤出托具，查螺尾余量和板弯，再贴防掉膜与脚垫。[查看螺钉剖面](https://vegure.github.io/light-ring/v0.6.7/#screw)。
4. **选压垫。** 上环和键帽按正确方向试合。先测四处无垫空隙。每片压缩率按 1 − 空隙 ÷ 含胶自由厚计算，目标 10%–25%。在实测压后厚度下每片反力须大于 0 且不超过 14.1 mN。先查四处均满足的同一下架高度。软垫只贴上环下表面，压在下架平座，避开螺钉。禁止叠垫或靠拧紧调节。[查看压垫剖面](https://vegure.github.io/light-ring/v0.6.7/#pad)。
5. **合盖。** 导音管 OD3、ID1.5，按实际贴合高度修配，名义 5.84，实测反力不超过 20 mN。确认声孔贯通、软管不折、键帽无预压。定位唇先入槽，三处均匀压入。查接缝、按键回弹、USB 真线插拔和异响。新件首次合盖前先核对三处拆卸口与楔的配合。
6. **开盖。** 三片塑料楔分别对准 91°、233°、334°，轮流小步推进。尖端薄于入口，到挡抬升严格超过实测首峰。限深 0.92，名义抬盖 0.32。扶正后继续沿轴向提起，名义离座 1.30 时释扣。不得用金属片硬撬或只扳一侧。拆主板前先接住键帽，拔出导音管，再取下上环，托稳螺母并检查底贴。[查看拆卸](https://vegure.github.io/light-ring/v0.6.7/#disassembly)。

## 实物验收后再复制

建议室温拆装至少 20 次，并在合盖后 24 小时和 72 小时复查。异常发白、裂纹、松动、卡键、挤压声管或电池、螺纹虚紧、板弯和异常温升均应停止。以上是首轮筛查，无法替代寿命和环境试验。

限流通电前撤出所有试验支撑。逐灯、单圈、全白、实际动画以相同曝光对照。外圈 250° 内缘的模拟亮度偏低，优先核声管位置和白料透光。复查拾音、USB-C、温控、工作温升、磁干扰与电芯余隙。没有实物数据前不承诺绝对亮度、无串光、反复开合次数和电池安全。

## 核对公开文件

本目录的 [SHA-256 清单](manifest.sha256) 适用于当前 GitHub 版，可在目录内运行 `shasum -a 256 -c manifest.sha256`。轻量包内各有独立清单。下载[首件包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-trial.zip)、[五套正式件](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-five.zip)、[全部打印选项](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-print.zip)或[总装和单件 STEP](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-step.zip)。
