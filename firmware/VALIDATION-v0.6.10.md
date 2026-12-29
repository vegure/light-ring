# Light Ring v0.6.10 固件核验

[配置与引脚](README.md) · [独立核验方法](validation-v0.6.10/independent.md) · [四版镜像摘要](validation-v0.6.10/builds.txt) · [主机测试记录](validation-v0.6.10/host-checks.txt)

**2026 年 12 月 29 日，四个配置均已离线编译、链接并复核镜像。** 每个应用描述符都读为 `light_ring`、`v0.6.10`、`ESP32-S3`。本轮未连接或烧录样机，温度、充电保护、待机漏电、亮度和 USB 传输均待台架测量。

## 构建结果

| 配置 | 控制与应用编译单元 | 应用字节 | 应用分区字节 | 剩余字节 | 镜像复验 |
| --- | ---: | ---: | ---: | ---: | --- |
| 基础版 | 20 | 327,296 | 1,048,576 | 721,280 | [应用](validation-v0.6.10/stock-image-info.txt) · [引导](validation-v0.6.10/stock-bootloader-info.txt) |
| 逐灯版 | 20 | 327,504 | 1,048,576 | 721,072 | [应用](validation-v0.6.10/led-test-image-info.txt) · [引导](validation-v0.6.10/led-test-bootloader-info.txt) |
| 音效版 | 21 | 345,504 | 1,048,576 | 703,072 | [应用](validation-v0.6.10/speaker-image-info.txt) · [引导](validation-v0.6.10/speaker-bootloader-info.txt) |
| 语音版 | 22 | 1,133,760 | 1,536,000 | 402,240 | [应用](validation-v0.6.10/voice-image-info.txt) · [引导](validation-v0.6.10/voice-bootloader-info.txt) |

四版采用 8 MB Flash、DIO 80 MHz。基础版默认关闭逐灯、扬声器和语音，适配 v0.6.10 主板及装配 D。语音版使用较大的应用分区，未填 Wi-Fi 和网关信息，未测试真实对话。切换配置须使用对应分区表和引导程序，尤其不能向基础版的 1 MiB 应用分区写入语音版。

- **输入。** [默认配置 42 项](validation-v0.6.10/assembly-D-inputs.sha256)的清单摘要为 `ac0c68a500357a7ac6266f27e2ee200f8fd07fc9431071d2594e5d3770ecd2bf`。[额外配置文件](validation-v0.6.10/profiles.sha256)单独核对。
- **输出。** 基础版完整应用 SHA-256 为 `f04fe99c70a51882b9bffa0ecb4ea158f82b3eadc8fec90cc03b34e307342638`。对照[前一轮装配 D](https://github.com/vegure/light-ring/blob/91903d29c935c01b2aaec92f1a8cf1cb72505fe3/firmware/VALIDATION-v0.6.9.md)，本轮默认配置和分区表逐字节相同。两份基础版应用仅版本、编译时间、应用 ELF 摘要和镜像尾部校验有变化。编译时间和环境会影响每次生成的文件摘要。
- **环境。** macOS arm64，ESP-IDF v6.1.1，Xtensa GCC 15.2.0，CMake 4.0.3，Ninja 1.12.1，Python 3.13.11，esptool v5.7.0。使用已安装的 SDK 和依赖，关闭组件管理、编译缓存和 Git 子模块检查。SDK 提示 Wi-Fi 私有头文件引用及部分配置语法弃用，四版均成功完成链接。

## 离线复验

在仓库的 `firmware` 目录运行以下主机测试。需要支持 AddressSanitizer 和 UndefinedBehaviorSanitizer 的 Clang。

```sh
set -e
D="$(mktemp -d)"
shasum -a 256 -c validation-v0.6.10/assembly-D-inputs.sha256
shasum -a 256 -c validation-v0.6.10/profiles.sha256
cmake -S test -B "$D/host" -DCMAKE_BUILD_TYPE=Debug
cmake --build "$D/host" -j2
ctest --test-dir "$D/host" --output-on-failure
for test_name in check-edges check-vbat
do
  clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-sanitize-recover -Icomponents/core/include \
    "validation-v0.6.10/$test_name.c" components/core/src/*.c -lm -o "$D/$test_name"
  "$D/$test_name"
done
```

以下是本轮的基础版离线复现步骤。先激活已安装且依赖完整的 ESP-IDF v6.1.1 环境。创建隔离的源码副本，在新目录生成默认配置。构建可选配置时分别选用[固件说明中的配置组合](README.md#测试与编译)。

```sh
set -e
D="$(mktemp -d)"
mkdir "$D/app"
cp -R CMakeLists.txt components main sdkconfig.defaults "$D/app/"
export IDF_COMPONENT_MANAGER=0 CCACHE_DISABLE=1
cd "$D/app"
cmake -S . -B "$D/stock" -G Ninja -DIDF_TARGET=esp32s3 \
  -DPYTHON="$IDF_PYTHON_ENV_PATH/bin/python" -DPYTHON_DEPS_CHECKED=1 \
  -DCCACHE_ENABLE=0 -DCMAKE_DISABLE_FIND_PACKAGE_Git=ON \
  -DSDKCONFIG="$D/stock/sdkconfig" -DSDKCONFIG_DEFAULTS=sdkconfig.defaults \
  -DESP_PLATFORM=1
ninja -C "$D/stock" -j2
esptool --chip esp32s3 image-info "$D/stock/light_ring.bin"
shasum -a 256 "$D/stock/light_ring.bin" "$D/stock/light_ring.elf"
```

## 保护与输入覆盖

- [核心回归](test/test_core.c)通过 1/1。覆盖按键、灯效、姿态、USB 热锁、双路板温探头、冷却回差、休眠恢复、中高档合计 900 秒、高亮单次 60 秒和静置 300 秒。
- [热控边界](validation-v0.6.10/check-edges.c)通过 36 个门限与相邻浮点输入、2 组限时和恢复序列，以及 8 组各 10,000 次采样的 USB 会话、唤醒和重新插线序列。实际动作还受 ADC 校准和探头安装影响，见[板温误差](../docs/thermal-assembly-v0.6.10/probe_error.md)。
- [分压回归](validation-v0.6.10/check-vbat.c)使用 R24 为 249 kΩ、R25 为 100 kΩ 的独立整数参考。遍历 ADC 输入 −1 至 1,601 mV，分别带外供和不带外供，共 3,206 种状态。3.49 倍电压换算、欠压恢复、深度欠压关机和采样间断检查通过。
- [实物验收](../hardware/lceda/assembly/charge.md)仍需检查 C19 采样响应、待机漏电、反灌和负载突降。两路较高板温触发软件限亮，不能代替电芯温度测量或硬件充电窗口。

## 实物复核顺序

1. 按[限流台架与上电规则](../hardware/lceda/assembly/charge.md)先确认电池模拟器、独立硬件充电窗口与双路板温探头，默认版不接扬声器。用示波器同时看 LED_EN、DATA、VLED、EN2、SD_MODE 以及输入电流，记录电源事件到实际卸载的延迟。
2. 控制每个板温探头分别跨过 39、39.5、40、40.5、41、45 °C，核对其余一路断线、USB 已插和冷启动复读。回程核对两路严格低于 39、38.5、38 °C 各连续 60 秒。若已有 USB 会话热锁，须确认拔线并稳定使用健康电池满 500 ms，同时满足最后一级冷却，重新插线后再确认 CC 200 ms。让 30 mA 热锁保持到 180 秒，检查全黑后不会反复点亮。过温关机时只允许按键唤醒。
3. 保持真实活动，核对 900 秒与 60 秒截止帧和重新选择条件。分别测试休眠、重启、掉电及 NVS 异常。计时按应用墙钟，执行中的 I²C、RMT、无线驱动及存储操作仍可能拖后实际关灯，须量测而非推断。
4. 最后在合盖状态分别做 25 °C 和 35 °C 温升试验。记录两处板温、独立电芯热点、外壳温度与退档后余热，覆盖预期最不利的贴合与散热条件。39～41 °C 之间相邻 0.5 °C 门限在名义 ADC 上仅约 5～7 mV，可能小于实际测量误差。需先校准偏差及温度响应滞后，再判断可持续时间和安全裕量。禁止用软件板温代替独立的电芯保护。
