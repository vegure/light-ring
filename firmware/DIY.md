# 软件 DIY 与固件下载

要用氛围灯、音乐律动、水平提示、转盘和指南针，可以直接下载基础固件。想自己改灯效，跳到[源码示例](#自己改灯效)。电脑端测试无需主板。

当前通过修改 C 源码、重新编译并烧录整套固件来定制玩法。设备暂不支持单独安装玩法插件。下面的命令适用于 macOS 和 Linux。

## 下载基础版固件

把 [v0.6.10 基础版 ZIP](https://github.com/vegure/light-ring/releases/download/v0.6.10/LightRing-v0.6.10-firmware-stock.zip) 和同版 [SHA256SUMS](https://github.com/vegure/light-ring/releases/download/v0.6.10/SHA256SUMS) 放进同一个空目录。在该目录打开终端，依次校验下载包、解压、校验包内文件。每次校验都应显示 `OK`，失败时先停止。

```sh
grep '  LightRing-v0\.6\.10-firmware-stock\.zip$' SHA256SUMS | shasum -a 256 -c - &&
unzip -q LightRing-v0.6.10-firmware-stock.zip -d stock &&
cd stock &&
shasum -a 256 -c SHA256SUMS
```

这个包已包含引导程序、分区表和应用，可直接进入[烧录步骤](#烧录到主板)。若要用蓝牙同步 Codex 状态，另见 [v0.7.0 扩展版](agent/README.md)，不要混用两版文件。

## 自己改灯效

下载 [v0.6.10 源码](https://github.com/vegure/light-ring/archive/refs/tags/v0.6.10.zip)，解压后进入 `firmware/`。已有仓库也可以直接使用这个目录。

**把彩虹的变色速度减半。** 打开 [effects.c](components/core/src/effects.c)，在 `ambient()` 的彩虹分支中，把 `t * 30.0f` 改为 `t * 15.0f`，保留原来的灯圈偏移和亮度。

```c
frame[i] = lr_hsv(lr_led_angle(i) + t * 15.0f + lr_ring_of(i) * 40.0f, in->intensity);
```

`t` 的单位是秒。每秒色相变化从 30° 降至 15°，同一个灯位的颜色循环就从 12 秒变成 24 秒。摇晃切换到的呼吸灯保持原速。

先用 CMake 和支持 ASan、UBSan 的 Clang 或 GCC 在电脑上运行[核心测试](test/test_core.c)。这些测试检查程序逻辑，实际灯光仍要上板观察。

```sh
cmake -S test -B build-host
cmake --build build-host
ctest --test-dir build-host --output-on-failure
```

测试通过后，按[乐鑫安装说明](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/get-started/index.html)安装并激活 ESP-IDF v6.1.1。项目验证环境使用 Python 3.13。仍在 `firmware/` 下，用独立的 `build-diy` 目录构建基础版。

```sh
idf.py -B build-diy -D SDKCONFIG="$PWD/build-diy/sdkconfig" \
  -D SDKCONFIG_DEFAULTS=sdkconfig.defaults build
```

检查 `build-diy/sdkconfig`，确认目标是 `esp32s3`，没有启用 `CONFIG_LR_SPEAKER=y` 或 `CONFIG_LR_VOICE=y`。不要复用其他配置的构建目录。

## 烧录到主板

**尚未上板验证。** 仅适用于 v0.6.10 装配 D 主板、ESP32-S3-MINI-1U-N8、8 MB Flash。先按[电源与上电验收](../hardware/lceda/assembly/charge.md)检查供电和 RT1、RT2 两路板温探头，首件先用电池模拟器，暂不接真电芯和扬声器。

连接数据线，把 `PORT` 替换为[实际串口](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/get-started/establish-serial-connection.html)。首次通过 USB 烧录时，按住 BOOT，复位后松开 BOOT，进入下载模式。以下两种方法选一种，都会覆盖现有固件。跨版本前先核对分区和已保存的校准数据。

**下载的 ZIP**　安装 [esptool 5](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/installation.html)，在解压后的 `stock/` 中执行。[乐鑫烧录说明](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/flashing-firmware.html)中的 `@flash_args` 会读取包内地址和参数，一次写入三个镜像。

```sh
python -m esptool --chip esp32s3 --port PORT write-flash "@flash_args"
```

**自己编译的固件**　在激活 ESP-IDF 的终端中回到 `firmware/`，执行[烧录并打开串口日志](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/api-guides/tools/idf-py.html)。

```sh
idf.py -B build-diy -p PORT flash monitor
```

普通电脑 USB100 冷启动时会保持熄灯，仍可下载和查看日志。先确认写入校验通过、两路板温读数有效，再按[首件检查](README.md#首件低亮逐灯检查)核对点灯条件。验证自定义灯效时，请使用自己编译的常规固件。

## 增加一种玩法

1. 在 [effects.h](components/core/include/lr/effects.h) 的 `LR_PLAY_COUNT` 前追加玩法编号，保留已有编号，以免改变已保存的模式。
2. 参照 [effects.c](components/core/src/effects.c) 的 `ambient()` 写渲染函数，在文件末尾的 `lr_plays[]` 登记名称和函数。可用 [ring.c](components/core/src/ring.c) 的 `lr_ring_add_dot()` 在指定灯圈和角度绘制光点。
3. [app.c](components/core/src/app.c) 会按玩法数量轮换，统一处理限流和保护。若新玩法需要麦克风或磁力计，还要核对 `mic_on`、`mag_on` 的启用条件。在 [test_core.c](test/test_core.c) 补上新玩法的切换和输出测试，再按上面的流程编译。

## 自己写电脑端程序

如果希望电脑把任务进度显示在灯环上，可以参考 [v0.7.0 的蓝牙协议](agent/README.md#协议-v1)和 [Mac 客户端源码](../companion/Sources/)。这条路径需要蓝牙扩展固件和 [RF1 天线](../hardware/antenna-v0.7.0/)，配对与射频尚待实测。

现有协议只接受规定的状态和按键消息，每帧 20 字节。电脑写入状态、进度等字段，光环自己计算灯效，再通过通知把按键事件送回电脑。若要添加新的消息类型或从电脑逐颗设置 RGB 颜色，需要一起修改客户端和固件。
