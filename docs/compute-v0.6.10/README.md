# Light Ring v0.6.10 · 算力仿真

**[打开交互页](https://vegure.github.io/light-ring/compute/v0.6.10/) · [高开销下录音](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=record&load=stress) · [播放错开一拍](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=play&load=stress&phase=10) · [试玩截住流光](https://vegure.github.io/light-ring/compute/v0.6.10/#ideas)**

五种本地玩法中，**音乐律动的高开销余量最小**。[每拍同步追加 0.50 ms](https://vegure.github.io/light-ring/compute/v0.6.10/?mode=sound&load=stress&us=500)，高开销下 200 拍中有 11 拍超过 10 ms，低、中两档均为 0 拍。更合适的第一步是复用按键或已算好的倾角、音量值，把低频任务分散到不同的拍。

[![双核 160 MHz，八个窗口的峰值和 10 毫秒界线](budget.svg)](https://vegure.github.io/light-ring/compute/v0.6.10/)

## 如何读图

1. 选一个玩法。灯图取自真实 C 逻辑在合成输入下输出的 76 颗限流 RGB，每 100 ms 取一次样，循环播放两秒。中心标记的 50 Hz 是灯帧发送频率。页面对灯点做了增亮，外观预测请用[光学仿真](https://vegure.github.io/light-ring/v0.6.10/optics/bench.html)。
2. 切换低、中、高三档开销。上方拆解显示同一拍的名义硬件时间、加权源运算、未重叠音频与其余预留。时间最长的一拍会随负载改变。再拖动滑杆试算每拍同步追加 0–5 ms 的影响。它不改变回放灯效。
3. 时间轴上用拖动或方向键查看单拍，也可定位峰值。灯帧每 10 拍取样，图中的光标可以逐拍移动。下方比较表同时更新，按未取整值独立判定越限。积压模型则把未完成的工作带入下一拍。
4. 在语音播放页切换「错开 10 ms」。原模型把每批 20 ms 音频的 4 次转换集中在刷新灯带的拍上。移相对照只改变这部分任务的时间位置，保持总运算量与均值相同。此处没有更改固件调度。

## 八个窗口的基准结果

每个窗口 200 拍，每拍 10 ms，均未追加新任务。时间单位为毫秒。源运算列为主任务加音频任务的平均 C 事件数，不能直接当作指令数或 CPU 周期。

| 场景 | 源运算 / 拍 | 中档均值 | 中档峰值 | 最小余量（中档） | 高档峰值 | 高档越限拍 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 氛围灯 | 5,458 | 4.361 | 5.872 | 4.128 | 8.112 | 0 |
| 音乐律动 | 4,483 | 4.341 | 6.060 | 3.940 | 9.542 | 0 |
| 水平仪 | 2,215 | 4.057 | 5.588 | 4.412 | 7.271 | 0 |
| 转盘 | 5,610 | 4.405 | 5.919 | 4.081 | 8.260 | 0 |
| 指南针 | 2,384 | 4.291 | 5.957 | 4.043 | 7.659 | 0 |
| 语音录音 | 21,055 | 4.776 | 6.513 | 3.487 | 12.925 | 125 |
| 等待回复 | 1,857 | 5.414 | 6.926 | 3.074 | 10.286 | 20 |
| 语音播放 | 4,739 | 5.477 | 7.051 | 2.949 | 11.004 | 100 |

**高档是压力假设。** 例如等待回复只跑了少量灯效计算，但模型在这时预留了无线和后台开销。播放任务错开一拍后，高档峰值降至 10.283 ms，仍有 20 拍越限。越限计数不代表实机丢帧率。稳态窗口也不包含灯链首次使能、总线超时等事件，见[独立边界条件](../../tools/repro/compute/METHOD.md)。

## 可以优先尝试的扩展

| 先后 | 玩法 | 设备已有的能力 | 试制重点 |
| --- | --- | --- | --- |
| 1 | [截住流光](https://vegure.github.io/light-ring/compute/v0.6.10/#ideas) | 外圈 36 格、中心键 | 60 ms 一格，目标宽 3 格，允许 180 ms 命中窗口。和单击切换玩法区分，测按键去抖与端到端延迟。 |
| 2 | 专注计时、呼吸引导 | 单调时钟、三圈亮度、现有限流 | 秒级进度更新和逐帧亮度查表。保留降亮、热保护和休眠策略。 |
| 3 | 重力追光 | 水平仪低侧方向和倾角 | 三个倾角区间加滞回，连续命中 30 拍即 300 ms 得分。先确认零偏和手抖。 |
| 4 | 节拍配色、记忆游戏 | 每 16 ms 一次音量计算 | 先用包络检测，按节奏复现光序。若再做 512 点 FFT，应独立测量窗函数、工作缓冲和峰值周期。 |
| 5 | 语音猜谜 | 按键录音、网关和流式播放原型 | 模型推理由网关接入的服务承担。先确认天线、扬声器、弱网超时、按键取消与欠载。 |

追光是网页试玩，其他项目为扩展建议。它们均未计入现有固件基准。滑杆输入为预留时间，未给尚未开发的算法虚构实测耗时。

## 依据与上板验证

[回放与敏感性方法](../../tools/repro/compute/METHOD.md) · [逐拍记录](../../tools/repro/compute/results/ticks.csv) · [时间与内存数据](../../tools/repro/compute/results/model.json) · [灯帧](../../tools/repro/compute/results/leds.json) · [固件编译结果](../../tools/repro/compute/MEMORY.md)

- 取用工程实际配置的两核 160 MHz，主任务和 Wi-Fi 都在核 0。一个主任务周期为 160 万个单核周期。按协议估算的忙等和外设等待占据时间窗口，不能相加当成 CPU 占用。双精度软件运算与中断、缓存和驱动的成本仍需样机校准。
- 语音版构建未填联网配置，默认无法发起在线对话。录音的 64,000 B 静态缓冲已计入 ELF，播放按 960 B 分块。静态 DIRAM 剩 156,021 B，再扣已知应用栈和 DMA 载荷约剩 120,309 B，仍需容纳运行时系统资源。实际联网固件的代码尺寸和动态堆要重新测量。
- [官方性能测量指南](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/api-guides/performance/speed.html)介绍了周期计数和任务统计。建议用固定核短片段测算法周期，逐拍同时测经过时间、音频欠载和按键到发光延迟。按[官方内存指南](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/api-guides/performance/ram-usage.html)区分静态段、分配峰值、最大连续块和栈水位。
- [英语语音演示](../../video/v0.6.10-voice/README.md)与算力回放分别使用独立的按键轨迹和模拟回复。影片从录音到等待再到播放的间隔只为展示交互。

## 从仓库重建

在完整仓库根目录执行。推荐 Python 3.12、C11 编译器和系统数学库。

```sh
python3 -B tools/repro/compute/model.py --check
python3 -B -m unittest discover -s tools/repro/compute -v
python3 -B docs/compute-v0.6.10/build.py
```

最后一条默认只校验。若已审阅并更新模型数据，用 `python3 -B docs/compute-v0.6.10/build.py --write` 从 [HTML 模板](lab.html.in)、[样式](lab.css)、[交互](lab.js)和模型产物生成 [index.html](index.html) 与 [budget.svg](budget.svg)。浏览器直接打开本地 HTML 即可使用，无需安装依赖或联网。网站同一页可用 `?mode=play&load=stress&phase=10&us=500` 传入场景、开销、移相和每拍追加微秒数。

[回到项目首页](../../README.md) · [热仿真](https://vegure.github.io/light-ring/thermal/v0.6.10/) · [工业设计](../industrial-design/README.md)
