# light-ring 固件

ESP32-S3-MINI-1U-N8 固件。默认保留五种离线玩法，可加装 [J12 功放和单扬声器](../hardware/speaker/README.md)。仅按键对话使用 Wi-Fi。

> **尚未上板。** 基础版、音效版、开启语音和全部可选器件的配置都已用 ESP-IDF v6.1.1 编译。电脑端测试覆盖手势、录音取消、音频转换和模拟网关。未使用真实凭据测试云端对话。

## 为什么用 ESP-IDF

需要深睡 ext1 多引脚唤醒、RMT 驱动灯珠、I2S 收音和 ADC 出厂校准。ESP-IDF 直接提供这些接口，比 PlatformIO + Arduino 少一层封装，也不依赖第三方平台跟进芯片 SDK 版本。

## 目录

| 路径 | 内容 |
|---|---|
| `components/core/` | 纯 C 逻辑，不依赖 ESP-IDF：灯圈映射、限流与降额、输入限流判断、按键、姿态、磁力计校准、指南针、音频电平、玩法、状态机 |
| `main/` | 引脚、驱动、深睡唤醒、NVS、10 ms 主循环 |
| `test/` | `core` 的电脑端测试 |

## 测试与编译

```sh
# 电脑端测试（需要 CMake 和支持 ASan/UBSan 的 C 编译器）
cmake -S test -B build-host && cmake --build build-host && ctest --test-dir build-host --output-on-failure

# 固件（先 source ESP-IDF v6.1.1 的 export.sh）
idf.py build
idf.py -p <串口> flash monitor
```

芯片进入深睡后 USB 串口会消失，需要按键唤醒，或按住 BOOT 复位进下载模式。可选器件（FSR、触摸、LTR-303、MAX17048、震动马达）在 `idf.py menuconfig` → *Light ring optional parts* 打开，默认全关；目前只有驱动接口，玩法没有用到。

本机安装 ESP-IDF 时遇到过：Python 3.14 下依赖解析失败，换 3.13 并使用官方 PyPI 后成功；GitHub 下载中断时可设 `IDF_GITHUB_ASSETS=dl.espressif.com/github_assets`。

## 扬声器与按键对话

先看[接线表](../hardware/speaker/README.md#焊线)和[后盖安装图](../enclosure/product/speaker.md)。基础版不会驱动 J12。以下命令在 `firmware/` 下运行，构建目录各自保存配置，保留原有 `sdkconfig`。

**离线音效**只需接好功放和扬声器。切换玩法、亮度时各有一种提示音，播放期间暂停音乐律动的麦克风采集。

```sh
idf.py -B build-speaker -D SDKCONFIG="$PWD/build-speaker/sdkconfig" \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.speaker' build
```

**AI 对话**还需要装好 2.4 GHz 天线，部署[单设备 HTTPS 网关](../voice-gateway/README.md)。下面的配置同时启用音效、证书有效期检查和较大的应用分区。切换分区方案后要连同分区表一起烧录，避免只刷应用。

```sh
idf.py -B build-voice -D SDKCONFIG="$PWD/build-voice/sdkconfig" \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.voice' menuconfig
idf.py -B build-voice build
# 将 PORT 换成实际串口，音效版将 build-voice 换成 build-speaker
idf.py -B build-voice -p PORT flash monitor
```

在 *Light Ring speaker and voice* 填入 `LR_WIFI_SSID`、`LR_WIFI_PASSWORD`（WPA2/WPA3）、`LR_VOICE_URL`（如 `https://voice.example.com/v1/talk`）和 `LR_DEVICE_TOKEN`。设备令牌须匹配网关的 `LIGHT_RING_TOKEN`。模型 API 密钥只放在网关。设备令牌和 Wi-Fi 密码会写入本地构建文件和固件，请勿分享。缺少配置时只保留音效。

1. 在氛围、音乐律动、水平仪或旋转玩法中，点一下中心键，300 ms 内再次按住。约 0.5 秒后内圈亮青色，稍停约 0.1 秒再说话。
2. 在 8 秒内松开即发送。有效录音不足 0.25 秒或按满 8 秒会丢弃。**录音时将灯面朝下即可取消**。普通单次长按仍可关机。
3. 琥珀色表示正在联网或等回复，蓝色表示播放，短暂红色表示失败。等待或播放时按一次可取消，恢复后再长按关机。已发送的录音无法撤回。再次使用同一手势可以追问，网关最多保留最近两轮，闲置 120 秒清空。

只有松开并得到有效录音后才启动 Wi-Fi。首次联网需能访问 `pool.ntp.org` 校时，HTTPS 使用 ESP-IDF 的受信任 CA 集合。完成或失败后关停 Wi-Fi。网关会把录音交给模型服务，可能产生费用。使用前请告知在场人员。详见[网关的数据处理说明](../voice-gateway/README.md#录音上下文和费用)。

### 信号与保护

- I2S0 读左声道，32 kHz，32 位槽。按键录音低通并降至 8 kHz，使用 [G.711 µ-law](https://www.rfc-editor.org/rfc/rfc2046#section-4.3) 暂存在 64,000 字节 RAM 中。音乐律动仅在本机计算电平。
- [提示音](main/sounds/)由 Sound 生成，裁出两个独立短音并转为 24 kHz、单声道、16 位小端裸 PCM。网关回复使用同一格式，最长 20 秒，按 960 字节分块处理。固件插值到 48 kHz，幅度缩至 1/4，再从 I2S1 输出两个相同的声道。音效和对话由独立任务处理。
- 灯面朝下、校准、指南针、电源降额、传感器电压或温度读数异常、休眠时关闭功放。音效期灯光限 100 mA，对话指示灯限 30 mA。首板需测 Wi-Fi/TLS 运行时最小剩余堆和任务栈、音量、供电压降、温升及磁力计偏差。

## 操作

| 操作 | 作用 |
|---|---|
| 单击 | 切换玩法：氛围 → 音乐律动 → 水平仪 → 旋转 → 指南针 |
| 双击 | 切换亮度档：LED 预算 100 / 250（默认）/ 500 mA |
| 长按 1.5 s 后松开 | 关机（只有按键能唤醒） |
| 关机时按住 1.5 s | 开机 |
| 长按 5 s | 指南针玩法：磁力计校准（需拔掉 USB）；水平仪玩法：加速度计六面校准；其他玩法：关机 |
| 摇晃 | 氛围玩法切换样式 |
| 正面朝下 1 s | 熄灯静音 |
| 无操作 5 分钟 | 待机（按键或拿起唤醒）。由运动唤醒时先以低亮度显示，5 s 内按键或摇晃才继续 |

**磁力计校准：** 让整机朝各个方向转动，中圈按方向覆盖情况显示绿/红；拟合成功后放下静置，三圈会逐圈点亮以测量灯电流干扰。单击取消，120 s 超时。

**加速度计校准：** 依次让六个面朝下静置，内圈每完成一面变绿两颗。

## 限流与保护

- 每帧按每通道 255 = 12 mA 估算，超预算整体等比缩小，任何情况下不超过 500 mA。估算不含灯珠静态电流。
- VBAT < 3.5 V：≤100 mA（高于 3.6 V 持续 5 s 恢复）。
- VBAT < 3.4 V 持续 2 s 且无 USB，或开机首次采样即低于 3.4 V：保存设置并关机。欠压复位后直接关机。
- NTC > 50 °C：≤100 mA（< 45 °C 恢复）；> 60 °C：熄灯（< 55 °C 恢复）。NTC 或电压读数无效时 ≤100 mA。
- 指南针 ≤100 mA；接 USB 时停用。
- 充电芯片输入默认 USB500；CC 检测到 ≥1.5 A 电源并稳定 200 ms 后切到 RILIM。深睡时 GPIO33/34 悬空，靠外部电阻回到 USB500，因此关机或待机充电也按 USB500。
- 灯电源默认关闭，只在画面非全黑时打开。

回差值、60 °C 二级阈值、各种超时都是固件假设，需实测调整。

## 需要和 PCB 对齐的假设

| 项目 | 固件当前假设 | 位置 |
|---|---|---|
| 灯链顺序与走向 | 外圈 36 → 中圈 24 → 内圈 16，均逆时针；外圈首颗 5°，中、内圈首颗 0° | `components/core/src/ring.c` |
| NTC 接法 | 3V3 — 10 kΩ — ADC — NTC — GND | `components/core/src/sense.c` |
| 麦克风 L/R | 接地（左声道） | `main/mic.c` |
| PGOOD、CHG_STAT | 开漏，低有效 | `main/board.c` |
| GPIO33/34 | 外部 EN1 上拉、EN2 下拉 | `main/board.c` |
| GPIO35（马达） | 外部下拉（深睡时不保持） | `main/power_sleep.c` |
| IMU、磁力计坐标 | 按方案 7.3 | `components/core/src/motion.c` |

## 首板必须验证

- 灯珠：RMT 时序、颜色顺序、上电瞬间是否闪烁、实际电流与估算的偏差。
- 电源：ADC 读数、CC 阈值与切换、降额与欠压关机。
- 睡眠：两种唤醒、误唤醒、IMU 唤醒阈值（现为 125 mg）、待机电流。
- 传感器：IMU 与磁力计通信和轴向、麦克风声道与电平、按键手感与时间参数。
- 校准：磁力计拟合与灯电流补偿（目前每圈只测一档电流，按线性推算，方案 7.10 建议分档）。
- 可选器件驱动：触摸阈值；LTR-303、MAX17048 的寄存器用法尚未对照手册核对。
