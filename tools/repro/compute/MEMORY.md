# Light Ring v0.6.10 固件资源核验

**四份干净构建均能装入各自的应用分区。语音版的内存余量最紧，仍需在真机上测联网和播放的峰值。** 这里的数字来自链接结果、程序镜像和驱动配置。尚无 CPU 利用率、峰值堆、任务栈水位或音频丢帧的实机记录。

## 从发布构建读到的数据

硬件为 [U6 ESP32-S3-MINI-1U-N8](../../../hardware/lceda/verification/placements.csv)。四套配置均使用 ESP-IDF v6.1.1、双核、默认 160 MHz、FreeRTOS 1,000 Hz、8 MiB Flash、DIO 80 MHz，未启用 PSRAM。以下数字均为字节。

| 配置 | 应用镜像 | 应用分区 | 分区剩余 | DRAM .data | DRAM .bss | 占用共享区的指令 | DIRAM 已用 | DIRAM 静态剩余 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| stock 基础 | 327,296 | 1,048,576 | 721,280 | 13,624 | 11,016 | 44,971 | 69,611 | 272,149 |
| led-test 逐灯 | 327,504 | 1,048,576 | 721,072 | 13,624 | 11,016 | 44,971 | 69,611 | 272,149 |
| speaker 提示音 | 345,504 | 1,048,576 | 703,072 | 13,624 | 11,032 | 44,971 | 69,627 | 272,133 |
| voice 语音 | 1,133,760 | 1,536,000 | 402,240 | 21,536 | 91,024 | 73,179 | 185,739 | 156,021 |

- **Flash** 采用 [builds.txt](../../../firmware/validation-v0.6.10/builds.txt) 中的最终镜像大小，含头、填充及尾部。四份分区表均为单应用，起点 `0x10000`。语音镜像超过基础分区 85,184 B，切换时需匹配其分区表及引导程序。芯片标称容量不能直接当作应用或 OTA 余量。
- **内部 RAM** 按本版链接映射及 `esp-idf-size 2.4.0` 的口径，单独的 16,384 B 指令区已占用。可供指令和数据共用的 DIRAM 总长 341,760 B。表内指令列取 ELF 中 `.iram0.vectors + .iram0.text` 减去独立指令区。四份 `.iram0.data`、`.iram0.bss` 和 `.noinit` 均为零。`.dram0.dummy` 是地址映射占位，重复计入会高估占用。RTC FAST 和 RTC SLOW 另用 148 B 与 52 B。
- **剩余口径** 为链接器视角。运行时还有系统任务、任务控制块、队列、DMA 描述符、内存对齐、Wi-Fi、TCP/IP、TLS 和碎片等影响。表内剩余量不能用来承诺一次可分配的连续内存。

## 任务、数据流与扩展空间

| 应用任务 | 启用配置 | 优先级 | 创建时的核心 | 栈请求 |
| --- | --- | ---: | --- | ---: |
| main | 全部 | 1 | 0 | 8,704 B |
| mic | 全部 | 5 | 未指定 | 3,072 B |
| speaker | speaker、voice | 4 | 未指定 | 4,096 B 或 10,240 B |

[主任务配置](../../../firmware/sdkconfig.defaults) 是 8,192 B。本版使用 Picolibc，ESP-IDF 的 `components/esp_system/include/esp_task.h` 另加 512 B。四份原 ELF 中 `esp_startup_start_app` 传给 `xTaskCreatePinnedToCore` 的栈请求均为 `0x2200`。Wi-Fi 任务配置在核 0，仅联网时涉及。Xtensa 端口可在首次使用浮点协处理器时将未绑核任务固定在当前核，不能预设两核平均分担。依据见 IDF 的 `components/freertos/FreeRTOS-Kernel/portable/xtensa/portasm.S` 中协处理器异常处理。

- [麦克风](../../../firmware/main/mic.c) 用 I²S0，32 kHz、单声道、每槽 32 位。IDF 的 `I2S_CHANNEL_DEFAULT_CONFIG` 给出 6 个描述符，每个 240 帧。DMA 数据区 5,760 B，名义覆盖 45 ms。512 帧读取块为 16 ms，静态 2,048 B 已含在 BSS。
- [扬声器](../../../firmware/main/speaker.c) 用 I²S1，48 kHz、双声道、16 位，4 组各 240 帧。DMA 数据区 3,840 B，名义覆盖 20 ms。实际容忍的调度延迟还取决于事件到达时的缓冲占用。
- [灯链](../../../firmware/main/leds.c) 的 GRB 数组为 228 B，已计入 BSS。RMT TX 开启 DMA，分配 1,024 个 4 B 符号，合计 4,096 B，队列深度 1。驱动依据为 IDF 的 `esp_driver_rmt/src/rmt_tx.c`，音频依据为 `esp_driver_i2s/include/driver/i2s_common.h`、`i2s_std.c` 和 `i2s_common.c`。

| 配置 | 应用栈请求合计 | I²S 和 RMT 数据区 | 从 DIRAM 静态剩余扣除这两项后的算术余额 |
| --- | ---: | ---: | ---: |
| stock、led-test | 11,776 | 9,856 | 250,517 |
| speaker | 15,872 | 13,696 | 242,565 |
| voice | 22,016 | 13,696 | 120,309 |

**语音路径的关键限制。** [录音上限](../../../firmware/components/core/include/lr/audio.h) 为 8 秒、8 kHz μ-law。ELF 中的 `recording` 为 64,000 B，已含在 BSS，不能再从表中扣一次。[语音客户端](../../../firmware/main/voice_client.c) 最多接收 20 秒、24 kHz 的单声道 16 位 PCM，共 960,000 B。客户端每块 480 个样本，边读边播。960 B 接收块和 960 B 立体声转换块属于工作线程的局部数组。编译器实际栈布局和调用链深度需用水位核对。

- 8 秒录音改存 8 kHz、16 位 PCM 需额外 64,000 B，语音配置的算术余额降至 56,309 B。联网并发时能否承受需实测。
- 8 秒录音改存 16 kHz、16 位 PCM 共需 256,000 B，比现状多 192,000 B，已超出语音版静态剩余。保持现有板和其他功能时应采用短帧流式处理，保留录音长度则需其他存储方案。
- 公开 voice 构建未填联网参数，原 ELF 的 `voice_configured` 直接返回 false。它能验证编译、链接和缓冲规模，不能验证实际对话。启用联网或增加本地识别模型后，应重新测量该构建的镜像大小、工作区和最坏并发负载。

## 如何复核

仅需 Python 标准库。克隆后可以检查源文件清单、发布记录、快照完整性及表内算术。

```sh
python -B tools/repro/compute/memory.py
python -B tools/repro/compute/test_memory.py -v
```

如持有四套**空白配置**构建目录，可从原始输入重新提取。给 `BUILD_ROOT` 指定包含 `stock`、`led-test`、`speaker` 和 `voice` 四个子目录的父目录。每个子目录需有 `sdkconfig`、`light_ring.elf`、`light_ring.map`、`light_ring.bin` 和 `partition_table/partition-table.bin`。

```sh
python -B tools/repro/compute/memory.py --build-root "$BUILD_ROOT"
python -B tools/repro/compute/memory.py --build-root "$BUILD_ROOT" --profile voice
python -B tools/repro/compute/memory.py --build-root "$BUILD_ROOT" --emit
```

前两条分别核验整套和单个构建。第三条仅向标准输出写允许公开的 JSON 摘要。固件构建器默认清理中间文件，单配置命令可在对应目录清理前调用。发布的 stock 刷写包缺少 ELF 和链接映射，无法单独重建 BSS 数据。

脚本先核对发布记录和配置哈希，仅解析与公开干净配置完全一致的输入。它对照应用描述符与 ELF 摘要，核对分区、ELF32 节、缓冲符号和链接映射。新构建允许既有固件校验器认可的时间戳、ELF 摘要及镜像尾部变化。CPU、任务与 DMA 常量来自上文配置及驱动源码。原版四份链接映射还逐份用 `python -m esp_idf_size --format json2 light_ring.map` 交叉核对。公开文件不包含原始配置、链接映射、ELF、录音或个人网络参数。

## 可选实机验证

本次未接开发板，未修改固件。现有 5 秒诊断日志不记录堆或任务栈水位，公开配置也未启用运行时统计。建议把诊断代码限制在单独的测试构建中，并保留相同场景下的未插桩对照。

1. 在启动完成、音乐律动、提示音、录音结束、Wi-Fi 连接、TLS 握手、回复播放、取消和断开后分别采样。用 `heap_caps_get_free_size`、`heap_caps_get_minimum_free_size` 和 `heap_caps_get_largest_free_block` 记录当前、低水位和最大连续空间。分别查询内部 8 位可访问内存和 DMA 可用内存，这两类可重叠，不能相加。
2. 在 main、mic 和 speaker 各自线程中采集 `uxTaskGetStackHighWaterMark(NULL)`，本版 IDF 单位为字节。对网络与音频高峰增加前后采样，记录分配失败、I²S 溢出和欠载次数。
3. 独立诊断版启用 FreeRTOS 任务跟踪和运行时统计。记录两核各自空闲时间、实际任务亲和性、主循环起点间隔与执行时间。以 10 ms 主循环、正常 20 ms 刷新和 16 ms 音频块核对 P95、P99、最大延误及连续漏期。阻塞等待时间与 CPU 执行时间分开统计。
4. 覆盖冷启动、持续灯效、满长度录音与流式回复、断网重连、播放中断和多轮循环。比较断开后内存是否恢复，确认最大连续块足够容纳下一次实际请求。实机记录只保留汇总计数和时间，不公开原始网络日志、私有配置或录音。
