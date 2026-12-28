# 从装配几何到瞬态热场

[![点击播放 Light Ring v0.6.7 的整机热仿真影片](https://vegure.github.io/light-ring/thermal/v0.6.7/poster.jpg)](https://vegure.github.io/light-ring/thermal/v0.6.7/#film)

**[在线观看 09:25](https://vegure.github.io/light-ring/thermal/v0.6.7/#film)** · [下载 1080p 影片](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.mp4) · [简体中文字幕](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.zh-CN.srt) · [交互热场](https://vegure.github.io/light-ring/thermal/v0.6.7/#lab) · [计算说明与复算步骤](README.md)

片中剖面、灯位与槽口采用 v0.6.7 装配。热图来自分层热网络，流线表示换气方向。模型按静止空气下的浮升压差和流阻估算流量，没有求解三维空气速度场。所有温度均为计算值。配音使用 Sound 普通话合成，术语及数据以画面字幕为准。

## 章节与实算数据

点击时间进入播放器对应段落。右栏可直接在交互页对照，光标设为该数据的记录时刻，个别时刻旁边的热图取最近的共同快照。

| 影片时间 | 讲解 | 复核入口 |
| --- | --- | --- |
| [00:00](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=1#film) | 两道侧槽，能让电池凉快多少？ | [两款底座的差别](inputs/geometry.json) |
| [00:21](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=2#film) | 从贴片表找到 D161 | [贴片坐标与控制输入](inputs/tag.json) |
| [00:42.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=3#film) | 切开透光面与两层隔光环 | [装配几何与热阻](method.md#真实形状如何进入热网) |
| [01:05](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=4#film) | 每平方毫米，取 36 个样本 | [三档网格对照](reference/sensitivity.csv) |
| [01:28](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=5#film) | 四层铜怎样连在一起 | [铜厚、介质与孔铜](method.md#真实形状如何进入热网) |
| [01:54](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=6#film) | 五个打印件，三种树脂 | [树脂参数和出处](method.md#sla-热物性) |
| [02:13.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=7#film) | 把材料放进热网络 | [热容与热导](network.py) |
| [02:35](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=8#film) | 电池沿厚度分三层 | [参考电芯与保护板](parameters.json) |
| [02:57](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=9#film) | 两个通风口之间相差多高？ | [槽口位置和遮挡](inputs/geometry.json) |
| [03:18](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=10#film) | 空气能带走多少热量 | [浮力和流阻](vent.py) |
| [03:37.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=11#film) | 从一次灯光指令开始 | [固件回放](control_notes.md) |
| [03:58](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=12#film) | 用通道亮度求电功率 | [电功率估算](loadcase.py) |
| [04:20](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=13#film) | 电功率有三种去向 | [出光与吸收](method.md#电流热源和固件闭环) |
| [04:41.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=14#film) | 发热落在哪些位置 | [逐秒热源](run.py) |
| [05:03.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=15#film) | 同时求解整机热网络 | [热网装配](network.py) |
| [05:30.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=16#film) | 逐秒推进，热量怎样穿过整机 | [60 秒的主板](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=medium&pose=flat&layer=pcb&t=60#lab) |
| [05:53](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=17#film) | 相同热源，两种底座 | [同热源逐秒对照](reference/fixed-medium.csv) |
| [06:14.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=18#film) | 单独分离空气流动的贡献 | [换气贡献](https://vegure.github.io/light-ring/thermal/v0.6.7/#air) |
| [06:34](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=19#film) | 休眠之后，电池还会升温 | [熄灯后的电芯](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=idle&pose=flat&layer=cell&t=329&plot=cell_C#lab) |
| [06:57](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=20#film) | 接上 USB 后，热点移到哪里 | [USB 充电损耗](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=usb&pose=flat&layer=L4&t=60&plot=U2_C#lab) |
| [07:22.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=21#film) | RT2 的温度反馈给固件 | [第一次降额](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=usb&pose=flat&layer=L4&t=129&plot=RT2_C#lab) |
| [07:49.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=22#film) | 同一秒的差距，能代表散热吗？ | [主板温差曲线](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=usb&pose=flat&layer=pcb&t=600&curve=delta#lab) |
| [08:13](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=23#film) | 高温、遮挡与电芯余量 | [背面遮挡](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=blocked&pose=flat&layer=cell&t=1800&plot=cell_C#lab) |
| [08:39.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=24#film) | 哪些工况先到达试验停止线 | [两种姿态到线时刻](https://vegure.github.io/light-ring/thermal/v0.6.7/#pairs) |
| [08:58.5](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=25#film) | 核对热量，再用样机校准 | [闭环结果与能量平衡](reference/summary.csv) |

## 三个容易误读的数字

- **热量的分母。** 第 13 章的 10% 指 RGB 动态电功率中随光逸出的份额，另有 7.5% 由前盖重吸收。控制逻辑功耗全部计热。光学模拟的 35.19% 衡量进入光腔后从正面出射的相对份额，不能直接代入电光转换效率。
- **温差的时刻。** 第 22 章比较同一秒两块板的不同温度。取两边各自的全程峰值再相减会得到另一组值。另可对照[两次 U2 峰值](https://vegure.github.io/light-ring/thermal/v0.6.7/?case=corner&pose=flat&layer=L4&t=1736&plot=U2_C#lab)，该链接进入低电量、偏高供电和探头贴合变差的联合工况，不能与普通 USB 混用。
- **40 °C 的含义。** 第 24 章的停止线针对首轮等效电芯和可触面台架。两者有任一达到即停。更高温度的数值只用于风险排查。须另查电芯、保护板、材料与充电器的规格和安全要求。

## 逐章字幕

### [00:00 · 两道侧槽，能让电池凉快多少？](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=1#film)

在后盖上开两道小口，能让电池凉快多少？先用同一套零件，换上两种底座。先把整机切开，看看灯珠和电池之间，隔着什么。然后让温控接手，对比两种底座的工作过程。

### [00:21 · 从贴片表找到 D161](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=2#film)

先让所有零件，共用一个坐标原点。我选主板的圆心，高度取灯珠这一面。从正面看，充电口朝下，右边是正方向。把贴片坐标移到这个原点，D161 就在圆心右边 15 毫米。

### [00:42.5 · 切开透光面与两层隔光环](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=3#film)

外壳文件里的三角形，描述的是零件的表面。我沿着圆心和这颗灯，切出一个竖直的剖面。看这里，软垫把上下两层隔开，旁边还有空气。如果只量最上面到最下面，就会把空气也算成塑料。

### [01:05 · 每平方毫米，取 36 个样本](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=4#film)

我在平面上，先画出边长一毫米的方格。放大隔光架边上这一格，再从上面穿过 36 条线。哪怕一格里面只有一小段弧形的薄壁，也能算进去。把每条线穿过塑料的长度相加，再除以 36，就得到平均厚度。

### [01:28 · 四层铜怎样连在一起](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=5#film)

再看主板。我把四层铜的生产图，逐层对齐。放大灯珠右上方这一格，里面有 1600 个采样点。这一格有七成多的面积，铺了铜。可右边这条边，连到下一格的铜，还不到一半。所以，算传热时还得看铜在哪里相连。

### [01:54 · 五个打印件，三种树脂](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=6#film)

面盖选半透明树脂，隔光环选哑光白。在五个打印件里，黑色底座占了一半多的重量。热学数据不完整，先借用同类树脂的数据。再把这些数值调高、调低，看看结论会不会变。

### [02:13.5 · 把材料放进热网络](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=7#film)

知道了每种材料的体积，就能算这一格的热容。它告诉我们，升高一度，要存下多少热量。两格之间的导热面积越大，路径越短，热就越容易传。比如从第一层铜到第二层铜，就要算中间这层绝缘材料的热阻。

### [02:35 · 电池沿厚度分三层](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=8#film)

电池还没定型，先按 1000 mAh 的候选款建模。右边给保护板单独留出 3 毫米。剩下的电芯，分成朝主板的一面，中心层，和朝后盖的一面。这样就能分别计算，热量沿电芯平面扩散和沿厚度传递的速度。

### [02:57 · 两个通风口之间相差多高？](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=9#film)

再看底座侧面。这里有两个开口，里面还藏着挡片。平放时，两个开口几乎一样高。把灯盘竖起来，一上一下，高度差就拉开了。热空气向上走，还要拐弯，阻力有多大呢？

### [03:18 · 空气能带走多少热量](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=10#film)

能产生多大的压差？再扣掉沿途的摩擦，和进出、转弯带来的损失。两边正好抵消时，就得到了估算的空气流量。这是简化的计算。要知道实际效果，还得做实验。

### [03:37.5 · 从一次灯光指令开始](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=11#film)

几何模型搭好了，接着算每个位置发多少热。让原来的固件跑 1 秒，每 10 毫秒记录各颗灯的颜色。看第一次点亮，整圈灯共用一个电流限额。限流之后，D161 的红色降到 30，绿色降到 46。

### [03:58 · 用通道亮度求电功率](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=12#film)

把这一秒里，一百次记录的颜色分别取平均。每个通道开满按 12 毫安估算，再乘上亮度比例。算上灯里控制电路的电流，合起来约 3.2 毫安。再扣掉供电线路上的压降，用灯端电压乘以电流，得到输入功率。

### [04:20 · 电功率有三种去向](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=13#film)

这大约 12 毫瓦的电功率，最后去了哪里？发光部分，我先假设有一成能量，随光跑出外壳。还有一部分光，被前盖吸收，在那里发热。剩下的加上控制电路的损耗，留在灯珠上的热功率约 10 毫瓦。

### [04:41.5 · 发热落在哪些位置](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=14#film)

76 颗灯按各自的颜色逐颗计算。再把主控和稳压器的损耗，放到对应的器件位置。电芯自身的发热，用放电电流的平方，乘以电芯内阻。中亮的第 1 秒，扣掉逸出的光，整机热功率约 1.1 瓦。

### [05:03.5 · 同时求解整机热网络](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=15#film)

第 1 秒开始前，整机都是 25 °C。对每个节点，先把自身发热和邻居传来的热量加起来。减去传出去的热量，剩下的就用来升温。难点在于，这一秒结束时，旁边那一格的温度，也还不知道。联立 47,422 个方程，一次求出所有节点的温度。

### [05:30.5 · 逐秒推进，热量怎样穿过整机](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=16#film)

把刚算出来的温度，作为下一秒的起点。重新读取灯光和供电状态，更新热源，再解一遍。把每一步的温度，放回原来的位置，热量扩散的过程就出来了。看这条剖面，主板先热起来，电芯和后盖的温度，随后才升高。

### [05:53 · 相同热源，两种底座](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=17#film)

把发出的热量固定下来，看开口到底能降温多少。左边完全封闭，右边开了两道小口。两条曲线几乎重合。看电池，半个小时过去了，两边的温差，还不到零点一度。

### [06:14.5 · 单独分离空气流动的贡献](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=18#film)

那这点差别，真的都是通风带来的吗？我们保持右边的结构不动，只把气流关掉。结果几乎没变。可带走的热量，跟整机发热相比，还是非常少。

### [06:34 · 休眠之后，电池还会升温](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=19#film)

现在从同一个起点，分别算两种使用方式。左边放着不动，五分钟后自动熄灯。右边一直保持中亮。左边的主板开始降温，但主板比电芯热，余热还在往电芯传。熄灯约 29 秒后，电芯局部才开始降温。

### [06:57 · 接上 USB 后，热点移到哪里](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=20#film)

接上充电线，就要重新计算电的去向。以边充边亮的第 60 秒为例，先看输入功率。减掉系统和灯用掉的，再减掉送到电池端的。剩下约 338 毫瓦，计入充电芯片 U2 的发热。看主板背面，热点就出现在这里。

### [07:22.5 · RT2 的温度反馈给固件](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=21#film)

主板上这个探头的温度，还要送回固件。约 2 分 08 秒，RT2 读数超过 45 °C。固件降低输入电流上限，灯也跟着熄灭。切换发生在这一秒之内，前后两段的功率，要按时间加权。温度降下来，等冷却时间到了，固件才会重新点亮。

### [07:49.5 · 同一秒的差距，能代表散热吗？](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=22#film)

看这两条曲线。每次重新点亮，时间都差了一点。一个已经开始降温，另一个可能还在升温。如果只看这一秒，很容易高估通风的效果。把整段时间放在一起看，两个最高点，其实非常接近。

### [08:13 · 高温、遮挡与电芯余量](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=23#film)

对比三组高亮 60 秒后转中亮的工况。第一组环境 25 °C，第二组升到 35 °C。第三组保持高温，再减少后盖和侧边的散热。三组用同一把色标，运行半小时，比较电芯最热的位置。真正需要留意的，是周围的温度，还有后盖有没有被挡住。

### [08:39.5 · 哪些工况先到达试验停止线](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=24#film)

后面的曲线，只在电脑里继续。怎么判断一毫米的网格，够不够细？改变参数，检查结论是否改变。所以，触发时间只能看作估算。

### [08:58.5 · 核对热量，再用样机校准](https://vegure.github.io/light-ring/thermal/v0.6.7/?chapter=25#film)

最后，把这半小时里，整机产生的热量，加在一起。一部分留在机内，另一部分，从前盖、后盖和侧面散掉。两边能对上，说明模型里的热量收支是平衡的。要知道实物到底有多热，还要在样机上，同步测主板、电芯和外壳。再用实测曲线，校准这个模型。

## 下载校验

H.264，1920 × 1080，24 fps，13,560 帧。双声道 AAC，48 kHz。25 章均有独立定位关键帧。字幕共 106 条，画面内已叠印。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| [LightRing-v0.6.7-thermal.mp4](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.mp4) | 60053959 | `99aec219e788825896e098a7af7c1b3e16fe166ddefb337b606517595d1b4aeb` |
| [LightRing-v0.6.7-thermal.zh-CN.srt](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-thermal.zh-CN.srt) | 10138 | `491f50536762813b1fd1da7ca98611a61c5260c4af306bd1a22769eb1bb0696c` |
| [thermal.zh-CN.vtt](https://vegure.github.io/light-ring/thermal/v0.6.7/thermal.zh-CN.vtt) | 10143 | `89ade961a32e8ca6bbd36724620fd4a28f6b16ece4027867a06baf2f8a03ffbd` |
| [segments.json](https://vegure.github.io/light-ring/thermal/v0.6.7/segments.json) | 19205 | `669cb36e3d4458abf4dcad5755372aa9b263476007c0cb0a6317cefe4deed237` |
