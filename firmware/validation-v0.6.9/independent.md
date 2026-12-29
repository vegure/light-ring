# LightRing v0.6.9 固件独立复验

2026-12-28 UTC，macOS arm64。复验通过。当前工程和独立构建副本的 42 个输入逐项相同，主机 CTest 通过 1/1，ESP-IDF 全新默认构建完成 892/892。应用头、内嵌 ELF 摘要、镜像校验和、验证哈希和分区容量均通过独立检查。在本次核对的控制项中未发现阻断性遗漏。没有连接硬件、烧录、联网、提交或修改原工程。

## 复验环境与输入

按《firmware/VALIDATION-v0.6.9.md》的清单算法，取 CMakeLists.txt、sdkconfig.defaults、components 与 main 中所有文件。主机测试和文档不计入应用树。构建前后及报告生成前分别比对原工程与副本。三轮均为 42 项，树 SHA-256 均为 `53e6715bb97352c9a0d5bf8639ebd0c720032e043d2a9b1ff11671a512e7b8c3`，与原记录相符。

- 主机用 /usr/bin/clang，Apple Clang 21.0.0，CMake 4.2.3，Debug，-j2。原工程 test 和 9 个 core 源文件在独立目录编译。10 个编译单元均带 `-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover`。链接同样启用两种检查。CTest core 在 17.20 秒内通过，输出 `all checks passed`。
- 固件使用 ESP-IDF v6.1.1、Python 3.13.11、Xtensa GCC 15.2.0（esp-15.2.0_20251204）、CMake 4.0.3、Ninja 1.12.1、esptool 5.7.0。激活 IDF 前将 Homebrew Python 3.13 加入 PATH 首位，清除 PYTHONPATH，设 IDF_PYTHON_ENV_PATH 为 `$HOME/.espressif/python_env/idf6.1_py3.13_env`，IDF_COMPONENT_MANAGER=0、CCACHE_DISABLE=1、CMAKE_BUILD_PARALLEL_LEVEL=2。
- 在独立的临时目录 second/src 中只复制上述构建输入。以 `source "$HOME/esp/esp-idf-v6.1.1/export.sh"` 激活，运行 `idf.py -B "$D/stock" -D "SDKCONFIG=$D/stock/sdkconfig" -D SDKCONFIG_DEFAULTS=sdkconfig.defaults reconfigure` 和 `ninja -C "$D/stock" -j2`，D 为 second 的绝对路径。项目描述确认读取副本内的 defaults，未使用原工程旧配置或旧构建目录。
- 目标 esp32s3，8 MB Flash，DIO 80 MHz，CPU 160 MHz，FreeRTOS 1000 Hz，主任务栈 8192，USB Serial/JTAG 控制台。逐灯、扬声器、语音和其余可选项均关闭。编译数据库含 20 个项目 C 单元，无 speaker.c 和 voice_client.c。配置时出现 5 条 esp_wifi 与 wpa_supplicant 互用私有头文件目录的 CMake 警告，编译和链接完成。

## 新构建产物

默认应用 `light_ring`，版本 `v0.6.9`，IDF `v6.1.1`，芯片 ID 9（ESP32-S3），7 段。应用头记录编译时间 2026-12-29 01:43:27（本机时间）。factory 分区起始 0x10000，容量 1,048,576 字节，应用占 327,296 字节，余 721,280 字节。

| second/ 下的文件 | 字节 | SHA-256 |
|---|---:|---|
| stock/light_ring.bin | 327296 | `464aba79e25313ea23028b25a3303f455c3d49ca671850cc5e2c66eb269599d7` |
| stock/light_ring.elf | 5657784 | `2ff6340a95e8968507195328a88914876e0c7ab9d52e5bc6aae2db5e8b90af08` |
| stock/sdkconfig | 81361 | `90c8030a567a2df6c2a149a17c473c5ea203086c748a372bc8b2c005404fc08a` |
| stock/bootloader/bootloader.bin | 21168 | `537e890adaad8766e68d7c009d90b90590727a4b537a1ee685e2eafcaf8ae5bc` |
| stock/partition_table/partition-table.bin | 3072 | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` |

- esptool 与单独解析镜像的脚本均确认应用校验和 `0xce`，内嵌验证哈希 `e46768d52ccc02bc7f4a0ecce9aa459bc66d78437d92f4431795cd3e09c4201b`。从二进制应用描述读取的 ELF SHA-256 与实际 ELF 文件相符。
- 启动镜像 3 段，校验和 `0x24`，内嵌验证哈希 `3e9a91d4e319924b53662ff48b610f969359ebef5f9f24a6b2402544e04bd30e`，两种检查均通过。
- 与原记录相比，应用树、生成配置摘要、应用名称和版本、目标与应用大小一致。本次 ELF、应用文件、内嵌验证哈希和校验和不同。构建嵌入编译时间，路径等环境差异也可影响结果。原构建文件未参与复验，无法逐字节比较或归因全部差异。以上摘要仅标识本次运行。

## 控制逻辑复核

| 最热有效板温 | 首次升温时电池 RGB 上限 | 核对结果 |
|---|---:|---|
| 39 °C | 500 mA | 拒绝新高亮，可保留已有高亮 |
| 39.5 °C | 250 mA | 结束高亮。重新准入要求两路均低于 39 °C，另计高亮冷却 |
| 40 °C | 100 mA | 结束本轮中档，禁音，禁止 RILIM。两路均低于 38 °C 连续 60 秒才有解除资格 |
| 40.5 °C | 30 mA | 启动累计 180 秒限时。两路均低于 38.5 °C 满 60 秒解除 |
| 41 °C | 0 mA | 断灯。两路均低于 39 °C 满 60 秒且无 180 秒超时才可恢复 |
| 45 °C | 0 mA | 保护关机，限按键唤醒，再次双采样 |

- `components/core/src/app.c` 和 `main/main.c` 按实际经过毫秒扣中档与高亮合计 900 秒，高亮单次最多 60 秒。计时独立于动画步长。到期先卸载旧帧，临界双击不能立即撤销自动退档。手动低档暂停中档计时，合格的低档冷却满 60 秒后可恢复额度，仍需手动双击。启动保护依赖持久化标记，拒绝保存时退回低档。
- `components/core/src/power.c` 和 `components/core/include/lr/power.h` 会保留任一有效读数触发的热锁，即使另一路坏样。仅探头失效时关闭输出，不虚构真实过温或 180 秒限时。真实 30 mA 热限时累计至 180,000 ms 关灯，因 41 °C 或探头故障熄灯时暂停，恢复后仅用剩余额度。已超时须两路低于 38.5 °C 满 60 秒。各级热回差在等于门限、坏样或热探头采样间隔超过 150 ms 时重计。
- 真实热锁遇 USB 或供电证据冲突即锁定会话。持续插线降温不会重开 RILIM。原主机测试的两个一小时模拟场景分别只有一次 RILIM 启动。锁定时未确认电池保持黑屏，已确认电池且其他保护允许时最多 15 mA。两路低于 38 °C 连续 60 秒、拔线证据及健康电池连续 500 ms 须同时满足，随后重插重新确认 CC 至少 200 ms。深睡保留热锁和限时进度，唤醒重新累计冷却与拔线资格。
- 在工程之外以相同主机检查选项追加测试。两个探头分别检查 6 个温度门限本身和相邻浮点值，共 36 项。两个探头各验 179,999 / 180,000 ms 与 59,999 / 60,000 ms。组合探头、CC 方向和有无已确认电池，8 组各 10,000 次采样，覆盖另一探头故障、插线降温、深睡恢复、499 / 500 ms 拔线和 199 / 200 ms 重插确认。均通过。
- 附加测试初稿一次跳过 179,999 ms 并误期望仍能亮灯。该间隔会重置电池供电确认，输出应为零。第二版分开验证长间断与正常连续采样，确认长间断也计入已触发的限时，连续采样下 179,999 ms 仍为 30 mA，下一毫秒熄灯。只调整了工程外的测试，原工程未改。

## 核验边界与证据

此处的热锁保证限于供电信号可信且会话状态仍保留的情形。硬复位、完全断电或 RTC 状态丢失后，固件会从双采样重新判定。若 PGOOD、CHG_STAT、两路 CC 同时表现为已拔线且 VBAT 持续健康，软件无法仅靠这些信号辨别误报。热探头反映板温。需实测电芯、ADC 误差、外壳热滞后和实际关断延时。此次只复验默认版，未复跑可选配置构建、NVS 替身测试或硬件测试。镜像校验没有验证固件签名、物理温度或充电安全。

可复查[输入](second/input-final.txt)、[42 文件清单](second/manifest-original-final.sha256)、[附加测试](second/check-extra-v2.c)、[附加测试结果](second/extra-v2.txt)、[应用头](second/image-info.txt)、[启动镜像](second/bootloader-info.txt)、[文件摘要](second/output.sha256)、[独立解析结果](second/audit-output.txt)。附加测试单独编译运行。在 firmware/ 下执行下列命令。原始构建缓存和可烧录文件均未收录。

```sh
D="$(mktemp -d)"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover \
  -Icomponents/core/include components/core/src/*.c validation-v0.6.9/second/check-extra-v2.c -lm -o "$D/edges"
"$D/edges"
```
