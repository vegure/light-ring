# Light Ring v0.7.0 · Codex 桌面光环

[查看交互预览和硬件设计](https://vegure.github.io/light-ring/) · [Mac 使用说明](https://github.com/vegure/light-ring/tree/v0.7.0/companion) · [接入 Codex](https://github.com/vegure/light-ring/blob/v0.7.0/companion/INSTALL.md) · [验证记录](https://github.com/vegure/light-ring/tree/v0.7.0/docs/agent-v0.7.0)

没有实体样机也可以使用 Mac Companion。默认打开三个离线示例，点击虚拟中心键切换会话，双击查看额度，按住说话。连接本机 Codex 后，灯环可显示执行、等待回复、审批、完成和中断。初次使用建议选「只读联调」。权限审批始终由原客户端处理。

## 下载

| 文件 | 使用范围 |
| --- | --- |
| [Mac Companion](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-macOS-arm64-codex.zip) | Apple Silicon，macOS 14 及以上。本地临时签名，未做 Developer ID 签名和 Apple 公证。如系统阻止运行，可按使用说明从源码构建 |
| [ESP32-S3 固件](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-firmware-agent.zip) | ESP32-S3-MINI-1U-N8，8 MB Flash，装配 D。包含引导程序、分区表、应用及烧录参数，供台架验证 |
| [SHA256SUMS](https://github.com/vegure/light-ring/releases/download/v0.7.0/SHA256SUMS) | 将两个 ZIP 和清单放在同一目录，运行 `shasum -a 256 -c SHA256SUMS` |

## 本版变化

- 专注 Codex。可在多个会话间切换，按需显示账户返回的额度窗口。缺少数据时显示未知。旧版用户请按[升级说明](https://github.com/vegure/light-ring/blob/v0.7.0/companion/INSTALL.md#安装与升级)迁移项目 Hook，保留已审阅的 Codex 命令。
- 状态由本机服务通知和项目 Hook 驱动，保留低频复核。界面根据供电和窗口可见性切换标准、省电与后台模式。
- 按键语音使用 Mac 的麦克风、听写和扬声器。启用投递后，普通文字须在电脑逐条确认。设备与 Mac 之间仅传输状态和按键帧。

## 验证范围

113 项 Swift 测试、22 项 Hook 与安装测试、5 组固件主机测试通过。虚拟环离线回放通过 5 次状态变化和 6 次切换。ESP-IDF 在两个独立目录重建的 5 份烧录文件逐字节相同。此前真实 Codex 任务与电池测试的环境和边界见验证记录。

主板、结构、参考电池和制造文件沿用 [v0.6.10](https://github.com/vegure/light-ring/releases/tag/v0.6.10)。使用蓝牙需另装 [RF1 天线](https://github.com/vegure/light-ring/tree/v0.7.0/hardware/antenna-v0.7.0)。首次通电前请阅读[固件与配对说明](https://github.com/vegure/light-ring/tree/v0.7.0/firmware/agent)和[装配 D 电源验收](https://github.com/vegure/light-ring/blob/v0.7.0/hardware/lceda/assembly/charge.md)。普通 USB100 冷启动禁灯、禁无线。实体配对、射频、实机温升和电池续航仍待验证。
