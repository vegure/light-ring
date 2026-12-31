# Light Ring Companion v0.7.0

Mac 上的会话面板、菜单栏和虚拟光环。灯环接收状态，录音、听写和播报都在 Mac 上完成。首次打开处于离线示例，不会连接你的账号、请求蓝牙或打开麦克风。

[接入 Codex](PROVIDERS.md) · [ESP32 固件与按键](../firmware/agent/README.md) · [天线安装](../hardware/antenna-v0.7.0/README.md) · [测试记录和样机检查表](../docs/agent-v0.7.0/README.md)

![Companion 离线示例，外圈显示已通过的测试，中圈蓝色旋转](../docs/agent-v0.7.0/companion.png)

## 先用虚拟环

Apple Silicon、macOS 14 及以上可[下载 Mac 版](https://github.com/vegure/light-ring/releases/download/v0.7.0/LightRing-v0.7.0-macOS-arm64-codex.zip)和[校验清单](https://github.com/vegure/light-ring/releases/download/v0.7.0/SHA256SUMS)。解压后打开 Light Ring。使用本地临时签名，未做 Developer ID 签名和 Apple 公证。若系统阻止运行，可以使用下方源码构建流程。

**发布后的 dev 修复**　下文的额度关联提示、首帧录音提示和[静音语音自检](INSTALL.md#静音语音自检)需要从 dev 源码构建。v0.7.0 发布包保持原样。

从源码构建需要 macOS 14 或以上、Swift 6 命令行工具，验证平台为 Apple Silicon。完整克隆仓库，保留同级的 `firmware/`。在仓库根目录执行。

```sh
./companion/build-app.sh
open "companion/dist/Light Ring.app"
```

脚本使用系统框架、本机工具和仓库内源码构建当前架构的应用，临时签名，不安装到系统目录。未做 Developer ID 签名和苹果公证。重新签名后，系统可能要求重新确认权限。只运行 `swift run` 的命令行进程没有应用权限用途说明，录音和蓝牙需要启动打包的应用。

1. 先选 **离线示例**。点击虚拟中心键切换项目，双击显示额度。也可用 ⌘J 和 ⌘K。右侧可切换状态并降低预览的 LED 动态电流上限。屏幕亮度做了显示补偿，不能拿预览图估算实际亮度。
2. 点 **示例回放**，或者在输入框输入 `Run the tests`。第 12 项模拟失败后输入 `Try it again` 或单击重试。这个示例不运行真实任务。切换会话或超出等待时间后，旧重试会失效。
3. 输入 `How much of my plan is left?` 或 `查询会员额度`。外圈为短窗，中圈为明确识别的七天窗口。示例为 75% 和 50%，分别亮 27/36 颗和 12/24 颗。到期、缺失或请求失败显示未知。内圈 12 点和 6 点的琥珀点分别指示两个未知窗口，红点表示对应窗口确实耗尽。8 秒后恢复任务显示。
4. 选择 English 或普通话，点 **启用本机听写**。系统会询问麦克风和语音识别权限。按住中心键约半秒开始启动麦克风，看到青色波形再说话，松开识别。蓝牙麦克风切换输入可能多花一点时间。8 秒从按下开始计算，超时后先松手再重新按。设备缺少对应语言包时仍可用文字联调。可关闭「电脑播报」。
5. 按[项目接入说明](INSTALL.md)安装并审阅 Codex Hooks。在 **本机 Codex** 中选 **只读联调 · 禁止投递**，再打开目标会话。先选择一行，查看来源标签。已选会话消失、账户或服务绑定变化时，需要重新选择。关闭窗口后菜单栏仍可使用，退出应用会停止连接。只关屏时保留状态显示并禁用实体录音。电脑休眠后蓝牙心跳会中断。

只读联调时，单击切换会话，双击查询 Codex 额度。仅返回周窗口时，中圈显示剩余额度，内圈 12 点的琥珀色标记代表短窗口未知。此模式禁用文字投递。需要测试文字投递时请先断开，再明确选择完整连接。

如果列表显示「正在核对额度归属」，等核对结束再选择会话。「额度未关联」表示无法确认该行属于当前额度来源。仍可观察它的状态，查额度时请选没有该标记的行。「仅有索引」说明实时状态尚不可见，即使能查询额度，灯环也会将任务状态标为未知。

已连接 Codex 的共享服务和本项目 Hook 时，蓝光旋转表示执行，外圈橙色双闪表示等待电脑审批。绿色向外扩散表示本轮结束，内圈两颗暖白灯表示中断。请在发起任务的客户端确认结果。可查看[双会话实测](../docs/agent-v0.7.0/README.md#codex-双会话实测)，或用[打包应用离线回放](INSTALL.md#双会话任务验收)核对灯效。

## 虚拟环如何自动省电

在主窗口的灯环旁或菜单栏展开后查看当前模式。先判断窗口是否可见，再看 Mac 的供电和系统低电量模式。

| 模式 | 自动进入条件 | 虚拟环表现 |
|---|---|---|
| 标准 | 窗口可见、接电且系统低电量模式关闭 | 执行、等待输入和等待服务按 24 帧/秒采样。空闲时每 6 秒呼吸 1.2 秒。 |
| 省电 | 窗口可见且使用电池，或可见时开启了系统低电量模式 | 连续动画按 18 帧/秒采样，周期不变。空闲保持一颗暗蓝灯。完成和中断提示先播完，再转为静态。 |
| 后台 | 关闭主窗口、最小化、隐藏或被完全遮挡 | 停止虚拟环绘制，菜单栏继续同步。重新可见时读取当前状态，并从原有相位继续。 |

应用失去键盘焦点但窗口部分可见时，仍会播放灯效。系统启用「减少动态效果」时沿用低频预览。麦克风与额度画面随数据更新。亮度上限仅作用于预览。显示模式不改变实体灯环的 20 字节控制帧、审批流程、蓝牙心跳或会话更新时机。

关闭主窗口会卸载仪表盘并取消屏幕按键正在进行的录音。已授权的光环按键仍可完成录音。需要确认普通文本时，应用会重新打开窗口，只有你确认后才发送。菜单栏的麦克风图标跟随录音开关，展开菜单仍可查看状态和切换会话。

电脑休眠、桥接心跳过期或连接被其他实例接管时，旧的选择与发送确认失效。恢复连接后请重新选择会话。若中断前已确认过发送，请先查看原会话，应用不会自动重发。

接入后，普通面板和验收器都监听 Codex 共享服务通知与本机 Hook 文件变化。保留低频状态复核和本机连接续期。断开实体环后停止蓝牙心跳。详见[更新时机](PROVIDERS.md#状态如何更新)、[三种模式的历史实测记录](../docs/agent-v0.7.0/companion-power.md)和[关窗长测与电池复测](../docs/agent-v0.7.0/companion-residency.md)。

## 会话与语音

本机播报需先启用听写并保持「电脑播报」勾选。只想用文字调试时无需授权麦克风。已打包的应用在「接入与按键说明」里提供可选配置命令，复制后请先核对，再自行在可信项目中运行。应用不会自行修改 Codex 启动配置。

| 输入 | 行为 |
| --- | --- |
| `Status`、`What are you doing?`、`当前状态` | 朗读选中会话的状态，使用系统语音 |
| `Quota`、`查询额度` | 请求或读取官方窗口，短暂显示灯光并播报。不会把这个问题发给模型 |
| `Next session`、`切换会话` | 切到下一会话。选择同时绑定提供方、会话编号及连接代次 |
| 其他普通文本 | 支持投递时先展示目标和全文。电脑按下确认才交给本机 Codex。只读会话保留文字，便于复制到原窗口 |
| 单独的同意、审批、重试及斜杠命令 | 实际权限与阻塞问答留在原窗口处理。语音重试仅用于示例回放 |

电脑端不会默许系统授权，不会自动创建或恢复 Agent 会话。语音转成单行普通文字后，最多 1,024 UTF-8 字节。发送时原会话已有的权限和计费规则仍有效。不要口述密码、令牌或私密信息。没有记录原始音频或转录文件，确认后的文字会进入目标 Agent 自己的历史记录，CLI 命令参数也可能被本机工具看到。

**当前支持范围**见 [PROVIDERS.md](PROVIDERS.md)。Codex 已加载会话优先从本机共享服务读取。独立服务只能证明索引存在时显示未知，需额外配置官方 Hooks 才能观察对应窗口。已安装旧版的用户可按[升级说明](INSTALL.md#安装与升级)保留原有 Codex Hook 配置。

## 看真实的 12 项测试进度

在示例或本机模式选择「关联自检」，复制一次性命令。在本仓库根目录、安装了 [science 依赖](../tools/repro/env/science.lock)的 Python 3.12 环境下执行。命令中的标识只在当前电脑、当前选择下有效，五分钟内启动一次。也可单独运行测试，不连接界面。

```sh
python3 -B companion/Scripts/project-checks.py
```

- 测试组来自 [Contracts](../tools/repro/test_repro.py)。每通过一项，外圈增加 3 颗灯。只在 12 项全部通过且没有跳过时报告通过。失败和跳过均不会点亮完整进度。
- 关联只读取本机用户私有目录中该次任务的计数快照。应用不会执行复制的命令，测试名称、输出和会话编号不会进入报告。运行中超过 45 秒无新数据或切换会话后，解除显示。测试自身继续运行。
- 这份结果只说明该组测试是否通过。对于未上报分母的一般 Agent 任务，灯环只做旋转提示。模型回复或空闲不会被推断为工程测试通过。

## 连接硬件

先完成 [RF1 天线安装](../hardware/antenna-v0.7.0/README.md)，核对真实电池、温度探头和供电条件，再参照[固件说明](../firmware/agent/README.md)进入配对窗口。普通 USB100 冷启动禁灯、禁无线。只在确认的工作电源条件下使用。

选择「实体光环」→「扫描光环」→ 选择设备。每次重新连接后，如果需要实体按键录音，先启用听写，再在设备页主动允许按键控制电脑麦克风。实体键只传送手势，不传原始语音。系统使用单主机加密绑定，首次配对请在可信环境操作。选中示例时，已连接硬件也会显示示例数据。

## 开发与验证

```sh
./companion/swiftpm.sh test -j 3
python3 -B tools/agent-v0.7.0/verify.py --host --mac
```

如要先核实两种语言的本机能力，可用以下独立检查。脚本仅查询 [Speech 本机支持标志](https://developer.apple.com/documentation/speech/sfspeechrecognizer/supportsondevicerecognition)并把两句固定示例[合成到内存](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizer/write%28_%3Atobuffercallback%3A%29)，不涉及录音、音频文件或实际播放。返回 0 表示两种语言均通过，2 表示能力不齐或无有效信号，124 表示检查超时。

```sh
xcrun swift -module-cache-path companion/.build/voice-cache companion/Scripts/VoiceCheck.swift
```

只读探针独立于默认测试。以下命令可能通过官方客户端联系服务端，输出仅包含接入方式、会话数量和 Codex 额度窗口可用性。探针不会写 Companion 心跳、改变 Agent 配置、发起任务或打印会话名称与实际额度。官方 CLI 仍可能维护自己的缓存和日志。需要验证原生画面时，另见[虚拟灯环验收步骤](INSTALL.md#只读验收)。

```sh
./companion/swiftpm.sh run RingProbe --read-only
```

- `Sources/Companion` 提供 SwiftUI 窗口、菜单栏、CoreBluetooth 中央设备、Speech 和 AVFoundation。
- 蓝牙特征订阅成功后，应用声明一项[允许 Mac 正常休眠的用户活动](https://developer.apple.com/documentation/foundation/processinfo/activityoptions/userinitiatedallowingidlesystemsleep)，降低窗口在后台时心跳被限速的风险。断开后立即结束该活动。关窗、锁屏和系统睡眠的行为仍须在配对样机上验证。
- `Sources/AgentProviders` 管理受限的本地 CLI 进程、事件快照及确认投递。接入脚本在 `Integration/`。
- `Sources/RingCore` 管理会话选择、语音意图、额度新鲜度、节流、手势和 20 字节协议。
- `Sources/RingEngine` 直接编译 ESP32 使用的 C 灯效与限流源码。虚拟面板另校正 D127、D128 的 USB 避让位置。全程无第三方 Swift 包依赖。
- `swiftpm.sh` 处理升级命令行工具后旧版私有包描述文件与新版库共存的情况，仅在项目的忽略目录中选用当前公开接口。

参考 [Apple CoreBluetooth](https://developer.apple.com/documentation/corebluetooth)、[本机语音识别](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/requiresondevicerecognition) 和 [AVSpeechSynthesizer](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizer)。
