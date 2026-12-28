# v0.6.7 整机热仿真采用的 v0.6.2 固件回放

在本目录执行 `python3 -B control.py` 即可自检。需 Python 3、系统 C11 编译器 `cc` 和同版固件源码。首次创建 `Controller` 时在临时目录编译共享库，同一进程复用。可用 `Controller(firmware="local/firmware")` 指定固件目录。每次连续运行单独创建一个控制器，实例之间不共享设备状态。

```python
from control import Controller

c = Controller()
r = c.step(dt=1, rt1=32, rt2=35, usb="battery", vbat_mv=3900,
           request="high", active=True, audio=False)
assert r["event_at_s"]["boost_started"] == 0.30
assert r["level"] == "high"
r = c.step(1, rt1=32, rt2=43, request="high")
assert r["level"] == "medium" and r["cooldown_s"] > 0
print(r["rgb_ma"], r["outer_ma"], r["middle_ma"], r["inner_ma"])

charger = Controller()
charger.step(2, usb="rilim", request="dark", active=False)
r = charger.step(1, usb="rilim", request="dark", active=False)
assert r["rilim_duty"] == 1 and r["rgb_ma"] == 0
```

## 时间与输入

每步提供完整工况，省略参数使用函数默认值。外层步长 `dt` 单位为秒，推荐 0.5、1 或 2，支持 0.01 至 600 的 10 ms 整数倍。步内输入保持不变。热求解器应把本步功耗算出的新温度反馈给下一步。步长会影响外层热耦合的延迟。

时间零点取冷启动 600 ms 分压稳定及 100 ms 复读结束之后，两次启动样本均取第一步输入。桥接层按 [main.c](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/main/main.c) 的顺序每 10 ms 运行实际 [电源策略](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/components/core/src/power.c) 和 [应用状态机](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/components/core/src/app.c)。每 100 ms 更新电压与板温，供电状态改变时提前采样。灯帧通常每 20 ms 更新，降档当拍切断，下一拍重新限流。假定 NVS 保存成功，进入高亮的首帧仍限中档。未建模 RTOS 抖动、上电清屏、RMT 时延和硬件故障。

| 参数 | 约定 |
|---|---|
| `rt1`、`rt2` | 两个板温通道经校准后固件读到的 °C。测温偏差、ADC 误差及探头热惯性在外层处理。传入 `None` 或非有限值模拟读数无效。电芯上的两只独立探头由充电硬件模型处理。 |
| `vbat_mv` | BAT 端带载读数，四舍五入至整数 mV，按 [sense.c](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/components/core/src/sense.c) 判有效。可用 `None` 模拟失效。 |
| `usb` | `battery` 无线缆，`usb100` 和 `rilim` 分别给 PGOOD 有效、CC1 为 400 和 970 mV 的电源。后者仍需固件许可和 CC 确认。`cc_fault` 模拟外供 CC 读数失败，`pg_fault` 模拟 970 mV 广播下丢失 PGOOD。CC2 取 0，CHG_STAT 取未充电。USB 冷启动时 BAT 有电压也不视为已确认电池。需模拟已确认电池时先跑一段 `battery`。 |
| `request` | 初始 `low`、`medium` 对应保存的低档和中档。`high` 从中档通过真实双击申请一次。切换亮度目标时模拟固件规定的双击循环，正常电池下从中转低会短暂经过高档。若高亮条件不满足，记录 `high_denied` 并保留当前档，避免双击被当成低中切换。 |
| `repeat_high` | 默认关闭。同一 `high` 请求不会自动续期。开启且 `active=True` 时，模拟用户在条件重新满足后反复双击，冷却和热准入仍由固件决定。 |
| `active` | 默认持续活动，输入 60°/s 绕 Z 轴转动。设为 `False` 模拟静置。按键和语音也会影响闲置计时。保护压零时固件忽略运动，除 USB100 冷启下载豁免外仍可能在 300 秒后关机。 |
| `audio` | 默认关闭。`True` 在允许期间持续注入音效播放状态，RGB 同时受 100 mA 上限约束。`"voice"` 注入语音回复播放状态，使用实际指示灯、30 mA 上限并重置静置计时。它们是可选音频版本的压力输入，播放时长、无线负载、扬声器功率及请求占空由外层指定。 |

**USB 灭灯充电。** `request="dark"` 让灯面朝下，立即禁音，约 1 秒后熄灯（再等至下一显示槽）。正常外供仍可处于 RILIM。静置满 5 分钟进入待机，输入回到 USB100。保持运动的长时暗态只适用于确有持续运动的假设。

**关机。** 首步 `request="off"` 表示设备原本已经关机。运行中改为 `off` 时先结束注入音频，再长按并释放，约 1.55 秒后关机。依照 [power_sleep.c](https://github.com/vegure/light-ring/blob/v0.6.6/firmware/main/power_sleep.c)，待机与关机均关闭灯和音频，外供退到 USB100，停止固件采样。休眠后不自动唤醒，插线也不能重启本次回放。此后温控标志和计时为休眠前快照。新建实例表示独立冷启动，不模拟跨启动保存的高亮冷却标志。

## 热模型使用的输出

每步积分区间为左闭右开，先积分上一拍保持的输出，再在新的 10 ms 边界重新决策。步末发生熄灯时，本步仍可能包含先前的亮灯功耗。

| 字段 | 含义 |
|---|---|
| `rgb_ma`、`led_ma` | 步均 RGB PWM 等效 mA。每颗灯按保持帧的 (R+G+B) × 12/255 计算。列表依次对应 D101 至 D176。已计熄灯时长，勿再乘占空。另算 VLED 静耗、转换损耗和光输出。 |
| `outer_ma`、`middle_ma`、`inner_ma` | 分别为 D101–136、D137–160、D161–176 的步均电流合计。三圈之和等于 `rgb_ma`。 |
| `awake_duty`、`led_duty`、`audio_duty`、`mic_duty`、`rilim_duty`、`high_duty` | 本步内系统唤醒、非黑帧、实际注入播放、麦克风开启、RILIM 输入、临时高档各自所占时间比例。默认彩虹和播放场景不录音。 |
| `level`、`cap_ma`、`audio_allowed`、`led_on` | 步末应用档位、供电侧 RGB 上限、可选音频的许可及灯是否仍亮。可能处在中档但供电上限为 0。音频许可不代表默认固件已启用音频。 |
| `input_mode`、`battery_seen`、`download_idle` | 步末供电档 `battery`、`usb100` 或 `rilim`，本次运行是否已确认电池，以及冷启动下载豁免。输入档位仅描述 EN1/EN2 选择。充电电流、硬件禁充与电池补流需单独计算。 |
| `sleep`、`sleep_kind` | 步末已休眠标志及 `none`、`standby` 或 `off`。 |
| `hot`、`overheat`、`sensor_fault`、`rilim_blocked`、`low_voltage`、`critical` | 固件锁存状态。无效温度读数同样会置位两级热保护，只有实际观察到 ≥45 °C 才锁住 RILIM。 |
| `time_s`、`boost_s`、`cooldown_s`、`rilim_cool_s`、`idle_s` | 运行总秒数、高亮剩余、再申请等待剩余、RILIM 热锁中已连续冷却时长、静置时长。 |
| `events`、`event_at_s` | 本步中每类动作只记录首次，按发生顺序列名，并给出从仿真时间零点起的绝对秒数。跨步判定以状态与占空为准。 |

## 自检基准

与 [原帧采样](https://github.com/vegure/light-ring/blob/v0.6.6/docs/power-v0.6.2/frames.csv) 取同一完整显示窗，低、中档取 0.02–180.02 s，高档取 0.30–60.30 s，步均分别约 95.902、245.850、496.996 mA。正常持续请求高亮在 60.30 s 自动回中，冷却 60 秒。USB 高电流广播在 0.01 s 首次采样，0.21 s 才切 RILIM。自检中 RT2 在 1.10 s 第一次读到 45 °C、2.10 s 第一次读到 39 °C 时，模型在 62.10 s 解锁，62.30 s 才恢复 RILIM。自检也比较相同分段恒定输入在 0.5、1、2 秒外步长下的动作时间和 RGB 积分。以上均为软件回放值。
