# v0.6.9 固件核验记录

适用于 v0.6.2 四层一体式主板、ESP32-S3-MINI-1U-N8 和双板温探头。此次在电脑上运行了控制代码，完整构建并检查了默认应用镜像。**没有连接设备、烧录、测温或验证电池与充电安全。** 本页不附可直接烧录的文件。阈值、操作与接线见[固件说明](README.md)。

## 装配 D 复验 · 2026 年 12 月 29 日

**当前 42 个应用输入的 SHA-256 为 `bebfb1dc3519f64be69a58ac54239d15306c1677f7ceea4b2db62f5174cf4533`。** 使用下方输入树脚本复算。与[原始清单](validation-v0.6.9/second/manifest-original-final.sha256)对照，39 个文件逐字节相同。`main/main.c`、`components/core/src/sense.c` 和 `components/core/src/power.c` 各只改了一处同行注释。用同一路径和默认构建的 Xtensa GCC 选项分别编译两版，这三个目标文件逐字节一致。R24 / R25 在装配 D 为 249 kΩ / 100 kΩ，倍率仍为 3.49，启动等待、复读和恢复计时仍为 600、100 和 500 ms。

原装配与 D 的独立副本均通过主机 CTest 1/1（ASan、UBSan）和[附加边界测试](validation-v0.6.9/second/check-extra-v2.c)。另对 −1 至 1,601 mV 的整数输入、外供有无共 3,206 种组合核对电压换算和电源状态。ADC 读数达到 1,018、1,046、1,075 mV 时，换算值首次分别满足 ≥3,550、≥3,650、>3,750 mV。仍须[实测负载脉冲、反灌和深睡电流](../hardware/lceda/assembly/charge.md)。

在独立空目录用本机 ESP-IDF v6.1.1、Xtensa GCC 15.2.0、CMake 4.0.3 和 Ninja 1.12.1 离线构建默认版，使用本地依赖，关闭组件管理和子模块检查。工具提示 SDK 内部私有头文件引用及部分 Kconfig 写法将弃用，编译和链接完成。配置摘要与原装配一致，应用仍为 327,296 字节。esptool v5.7.0 验证应用校验和 `0x61` 与内嵌哈希有效，镜像内的 ELF 摘要与实际 ELF 一致。

| 装配 D 本轮产物 | SHA-256 |
| --- | --- |
| 应用文件 | `6bb74d10f8a8b3353da819ff7be18c2a3f0d44220d3b5b342450f4af8f599ea8` |
| 镜像内嵌验证值 | `124437f842407e3a5018d1b0b17d3d4857c49d56f157d3d8705c146530e00c6f` |
| 应用 ELF | `94f0708b9f09f92016443cb93d1c394bb97b0305c0a7f979485228deedcb887b` |

## 原装配历史记录

下文保留 v0.6.9 首次构建与第二轮复验的原始摘要。按当前分支复算输入树时，请使用上方装配 D 的摘要。

[第二轮独立复验](validation-v0.6.9/independent.md)在全新默认构建中复核了下列 42 个输入和应用大小，另有各门限相邻浮点值、延时熄灯及 USB 拔插边界的附加测试。

## 输入与镜像

| 核验项 | 结果 |
|---|---|
| 构建工具 | ESP-IDF v6.1.1，目标 `esp32s3`，esptool v5.7.0 |
| 默认配置 | `sdkconfig.defaults`，8 MB Flash，DIO 80 MHz。逐灯、音效和语音均关闭 |
| 应用头 | `light_ring`，`v0.6.9`，芯片 ID 9，即 ESP32-S3，7 段 |
| 应用文件 | `stock/light_ring.bin`，327,296 字节，最小应用分区 1,048,576 字节 |
| 镜像完整性 | `Checksum 0x2f` 和内嵌验证哈希均通过 |
| 整个应用文件 SHA-256 | `2075729974a644eda9b115f906b9353eabfea3c4e6a12714ec3df2085d2cd93a` |
| 镜像内嵌验证哈希 | `cfcc579165d4cf8bff7c79f92784cd6eaa01e6986376a6c1a81ac6920b6740ce` |
| 镜像记录的 ELF SHA-256 | `7ed232816525c23c80150ee78136c1d0447fc64feef793a50689932834cff8da` |
| 生成的 `stock/sdkconfig` SHA-256 | `90c8030a567a2df6c2a149a17c473c5ea203086c748a372bc8b2c005404fc08a` |
| 构建输入树 SHA-256 | `53e6715bb97352c9a0d5bf8639ebd0c720032e043d2a9b1ff11671a512e7b8c3`，共 42 个文件 |

本次在独立临时目录构建。最终一版复用同一 SDK 构建目录，刷新源码和配置，重新编译并链接应用。镜像记录的 ELF 摘要已与实际 ELF 文件比对，构建副本与工作树输入逐文件相同。重新配置时 ESP-IDF 提示 esp_wifi 与 wpa_supplicant 之间使用私有头文件目录，未阻止构建。镜像含编译时间，工具链、路径和环境也可能改变二进制摘要，表中哈希只识别本次构建。镜像校验不能验证硬件接线、温升或固件签名。

在 `firmware/` 下核对输入树。按相对路径排序，每条记录写入文件 SHA-256、两个空格、相对路径和换行，最终对记录整体求 SHA-256。文档和主机测试不计入应用构建输入。

```sh
python3 - <<'PY'
from hashlib import sha256
from pathlib import Path
files = [Path("CMakeLists.txt"), Path("sdkconfig.defaults")]
for root in ("components", "main"):
    files.extend(f for f in Path(root).rglob("*") if f.is_file())
rows = "".join(f"{sha256(f.read_bytes()).hexdigest()}  {f.as_posix()}\n" for f in sorted(files))
print(len(files), sha256(rows.encode()).hexdigest())
PY
```

## 复跑

从 `firmware/` 开始。电脑端使用 macOS arm64、Apple Clang 21.0.0、CMake 4.2.3。独立 Debug 构建，CTest 的 `core` 通过 1/1，已启用 AddressSanitizer、UndefinedBehaviorSanitizer 和编译警告转错误。

```sh
set -e
D="$(mktemp -d)"
cmake -S test -B "$D/host-clean" -DCMAKE_BUILD_TYPE=Debug
cmake --build "$D/host-clean" -j2
ctest --test-dir "$D/host-clean" --output-on-failure
```

在同一终端激活 ESP-IDF v6.1.1 的 `export.sh` 后，运行以下命令检查默认版。SDK 配置单独生成，不使用工程内任何旧 `sdkconfig`。

```sh
export IDF_COMPONENT_MANAGER=0 CCACHE_DISABLE=1 CMAKE_BUILD_PARALLEL_LEVEL=2
mkdir -p "$D/src"
cp -R CMakeLists.txt components main sdkconfig.defaults "$D/src/"
(
  cd "$D/src"
  idf.py --version
  idf.py -B "$D/stock" -D "SDKCONFIG=$D/stock/sdkconfig" \
    -D SDKCONFIG_DEFAULTS=sdkconfig.defaults reconfigure
  ninja -C "$D/stock" -j2
  esptool --chip esp32s3 image-info "$D/stock/light_ring.bin"
  shasum -a 256 "$D/stock/light_ring.bin" "$D/stock/sdkconfig"
)
```

另用相同 IDF 版本已有的四份构建配置，以 Xtensa GCC 的 `-fsyntax-only` 检查当前应用与控制源码。默认、逐灯、音效、语音分别通过 20、20、21、22 个编译单元。后三种配置只检查了源码与头文件兼容性，未为本次版本重新链接完整镜像。启用可选功能前应依照[各配置构建说明](README.md#测试与编译)重新生成独立构建目录。

## 主要覆盖

- [主机回归](test/test_core.c)直接编译 `components/core/src`。持续活动下按 10 ms 步进至 900 秒，验证最后一次双击撞上退档、反复高亮、临时手动低档、模式切换、USB 切换、压零和语音等待，检查降档帧已限流。高亮 60 秒和静置 5 分钟继续独立计时。
- 两个板温通道分别测试升温、等于回差边界、坏样、采样间断和双通道连续冷却。测试 40.5 °C 触发的 180 秒超时、故障熄灯暂停、重新上电时的双采样、RTC 状态序列化及恢复、USB 热锁和 CC 重新确认。检查功放、逐灯、USB100 下载待机及原欠压保护。
- `test_usb_session_lock` 在有、无预先确认的电池两种条件下，以 100 ms 间隔模拟一小时插线，29.1 秒注入 40 °C 过热，此后反复升降温。两次测试中 RILIM 各自仅启动一次。热锁后，未确认电池保持黑屏，已确认电池在温度允许时至多 15 mA。另测假拔线、弱电回升和跨深睡锁定。这是脚本输入，不预测真实过热时间。
- 另用临时内存替身运行 `main/storage.c`，检查无记录、旧校准迁移、重启、提交失败、不兼容记录、初始化及读取失败。相同设置连续调用保存 90,000 次没有新增写入。替身仅验证分支和去重，不模拟真实掉电或 Flash 寿命。
- 在 `test_board_temperature_codes` 中核验每个门限的相邻两码，并通过[探头复算](../docs/thermal-assembly-v0.6.9/probe_error.md)逐毫伏核对固件[温控表](README.md#分级温控)。**40 °C 对应两路中较热的板温探头触发软件限亮，不能作为电芯温度测量或充电许可。**ADC、上拉电阻、基准电压与探头误差尚未用实物标定。

## 实物复核顺序

1. 按[限流台架与上电规则](../hardware/lceda/assembly/charge.md)先确认电池模拟器、独立硬件充电窗口与双路板温探头，默认版不接扬声器。用示波器同时看 LED_EN、DATA、VLED、EN2、SD_MODE 以及输入电流，记录电源事件到实际卸载的延迟。
2. 控制每个板温探头分别跨过 39、39.5、40、40.5、41、45 °C，核对其余一路断线、USB 已插和冷启动复读。回程核对两路严格低于 39、38.5、38 °C 各连续 60 秒。若已有 USB 会话热锁，须确认拔线并稳定使用健康电池满 500 ms，同时满足最后一级冷却，重新插线后再确认 CC 200 ms。让 30 mA 热锁保持到 180 秒，检查全黑后不会反复点亮。过温关机时只允许按键唤醒。
3. 保持真实活动，核对 900 秒与 60 秒截止帧和重新选择条件。分别测试休眠、重启、掉电及 NVS 异常。计时按应用墙钟，执行中的 I²C、RMT、无线驱动及存储操作仍可能拖后实际关灯，须量测而非推断。
4. 最后在合盖状态分别做 25 °C 和 35 °C 温升试验。记录两处板温、独立电芯热点、外壳温度与退档后余热，覆盖预期最不利的贴合与散热条件。39～41 °C 之间相邻 0.5 °C 门限在名义 ADC 上仅约 5～7 mV，可能小于实际测量误差。需先校准偏差及温度响应滞后，再判断可持续时间和安全裕量。禁止用软件板温代替独立的电芯保护。
