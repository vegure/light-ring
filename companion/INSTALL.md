# Light Ring · 在本机接入 Codex

Companion 只连接 Codex。使用离线示例无需安装 Hook。若希望观察独立窗口的状态，在可信的完整仓库根目录先预览安装计划。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py
```

## 安装与升级

退出正在连接的 Companion。若旧会话加载过上一版插件，也请先关闭该会话，避免旧进程继续使用原来的代码。预览只显示待变动文件数。确认后执行以下命令。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py --install
/usr/bin/python3 -I companion/Scripts/install-integration.py --check
```

- 全新安装在项目 `.codex/hooks.json` 中追加 7 项事件。观察脚本存放在 `~/Library/Application Support/LightRing/Integration-v1/Codex/bridge.py`，同级安装根目录的 `install.json` 记录项目路径摘要、受管事件和脚本摘要。
- 从双客户端版本升级时，安装器核对本工作目录的旧收据，清理项目 `.claude/settings.local.json` 中由 Light Ring 追加的完整匹配项、插件清单、插件事件文件和专用启动器。只有先前由安装器创建且清理后为空的设置文件才会删除。
- **已有 Codex Hook 沿用原始命令**。如果当初审阅的是 `Integration-v1/ClaudeMod/bridge.py`，原位换成只处理 Codex 的脚本，字节与新应用包中的 `Codex/bridge.py` 相同。原来的目录名仅用于保持绝对路径稳定。新安装不会创建该目录。
- 安装器保留其他 Hook、权限、状态栏、未登记文件和自动生成的类型声明，不修改全局配置或客户端信任记录。若发现同一条 Hook 重复、受管文件被编辑、其他设置仍依赖退役插件或收据来自其他工作目录，会停止自动迁移。请先核对相关配置。
- 对用户自行保留的观察脚本，只有内容与当前版本完全相同、权限为 `0600` 时才复用。安装器不会更新或删除这样的副本。若旧收据缺少共享脚本的登记，请先核实它的归属并备份自管配置。
- 重复安装只同步有变化的受管内容。`--check` 退出码 0 表示安装与记录相符。客户端是否加载和信任这些命令，仍需在客户端中核对。安装程序不登录、不启动 Codex。

私有副本由一份工作目录管理。切换工作目录前，请在原目录卸载。请勿公开项目本地配置或安装记录。

## 加载和停用

1. 在 Companion 中选择「本机 Codex」和「只读联调 · 禁止投递」。新会话启动前先让 Companion 处于连接状态。
2. 按[官方 Codex Hooks 说明](https://developers.openai.com/codex/hooks/)检查 `/hooks`，逐项核对命令、来源和信任状态，再开启目标会话。全局配置中已有的脚本会独立运行。
3. 断开 Companion 即停止接收事件。需要移除项目 Hook 时，按下方[卸载说明](#卸载和测试)操作。

## 本机共享服务

日常可直接用「只读联调」。若 Codex 与 Companion 分别启动了不同的服务，想在输入第一条消息前就看见空闲窗口，可用官方 CLI 建立一个仅本机可访问的独立服务。以下命令从项目根目录执行，保留第一个终端。先确认终端使用的是本人已配置、能连接 Codex 的网络环境。

```sh
dir="$(mktemp -d /tmp/lr.XXXXXXXX)" || exit 1
printf 'LR_SOCKET=%s/codex.sock\n' "$dir"
codex app-server --listen "unix://$dir/codex.sock"
```

将第一条输出的 `LR_SOCKET=…` 赋值语句分别复制到其他终端。在第二个终端打开常规 Mac 面板。用这个参数启动时，即使断开后再连接也只允许观察。

```sh
app="companion/dist/Light Ring.app/Contents/MacOS/LightRing"
"$app" --observe-codex "$LR_SOCKET"
```

在第三个终端打开 Codex。如要测试切换，可在第四个终端使用相同地址运行同一条命令。只输入本机服务地址，不传提示词。

```sh
codex --remote "unix://$LR_SOCKET" --sandbox read-only
```

完成后先退出测试窗口和 Companion，最后在第一个终端停止自己的服务。普通启动的桌面客户端可能使用其他服务。切勿为连接灯环而启用公网监听、跳过信任审阅或关闭原有客户端。

## 只读验收

先退出其他正在连接的 Companion。构建后在仓库根目录按需运行下列命令，每次只启动一项。它们会在内存中验证真实界面与 76 颗灯的帧，不截图、不打开麦克风、不发送模型任务。`idle` 和 `turns` 均不查询额度。`codex`、`shared` 和 `hooks` 会通过官方客户端读取 Codex 额度。

```sh
./companion/build-app.sh
app="companion/dist/Light Ring.app/Contents/MacOS/LightRing"
"$app" --verify-live codex
```

| 传给 `--verify-live` 的参数 | 通过条件 |
|---|---|
| `codex` | 选中当前服务能确认的会话，用返回的窗口核对外圈、中圈和未知标记，再恢复状态显示 |
| `hooks` | 观察到 Codex 新 Hook 的真实阶段并核对 Codex 额度，单独启动空窗口不满足要求 |
| `shared /绝对路径/套接字` | 只连接显式指定的本机官方服务，要求两个已加载的空闲 Codex 会话，完成往返切换和额度显示 |
| `idle /绝对路径/套接字` | 保持只读连接 75 秒，检查空闲会话与心跳。供隔离的空闲调用量测试使用 |
| `turns /绝对路径/套接字` | 只跟踪指定的两个 Codex 临时根会话，检查五次状态变化和六次切换。需要独立的发起端，见下文 |

在 `codex`、`shared`、`hooks` 模式下，程序输出 `observer ready` 后，在另一终端打开要验证的空会话。请先检查项目 Hooks 是否可信。已在共享服务中确认活动状态的会话优先显示「共享服务」，应选对应验收方式。只有历史索引时不会声称已获得实时状态。Hook 只证明阶段，若该会话未进入当前账户索引，额度验收会另选可证明归属的 Codex 会话，并明确标记这一点。这些模式最多等待 55 秒寻找目标，退出码 2 表示条件未满足或校验不一致。

指定套接字的验收不会自行创建会话、恢复历史或开启服务。须由本机用户拥有套接字、发布目录及实际端点目录，且不向组或其他用户开放。没有此类服务时，直接在「只读联调」内用单击、双击和会话列表验证。未知窗口与剩余 0% 的标记分别为琥珀色与红色。

### 静音语音自检

在 dev 构建的 Light Ring 中点「启用本机听写」，由本人确认系统权限。下面的可选检查复用应用的识别设置。它只把系统合成的固定短句在内存中交给设备端识别，核对状态、切换会话和查询额度三种意图，每种各测英语与普通话一次。不会主动请求权限、启动麦克风、播放声音、投递任务、查询真实额度或写出录音。

```sh
log="$(mktemp)" || exit 1
open -n -g -W --stdout "$log" "companion/dist/Light Ring.app" --args --verify-speech
cat "$log"
```

使用与授权时相同的应用副本。两种语言共六条结果，检查未获授权或缺少语言包时会明确提示。合成短句不能验证麦克风的输入路由、口音识别率或扬声器音量。真人复测时选中一个会话，按住中心键，等青色波形出现后说 `Status` 并松开。状态出现后再按住说 `Next session`，核对选中行是否变化。在只读模式下，未匹配的普通文字仍需本人处理。

### 双会话任务验收

**只想复查灯效时**，构建应用后运行下方的离线回放。它在临时用户目录内使用模拟 CLI 和应用包内的 Hook，验证空闲时没有 2 秒轮询、主动推送能够唤醒面板、五种状态顺序、六次切换和审批异常回退，全程不发真实任务。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/test_turn_replay.py
```

**真实任务验收**需要独立的 [Codex App Server 客户端](https://developers.openai.com/codex/app-server/) 发起任务，可能产生模型用量。光环仅观察。先按上文同步最新版 Hook，检查 `/hooks`。只在有发任务权限时进行以下步骤。

1. 在本机私有服务中创建 A、B 两个空闲、只读的临时根会话。只加载这两个会话，B 使用人工审批。另启观察进程 `"$app" --verify-live turns "$LR_SOCKET"`，由发起端在十秒内通过标准输入管道写入一行，格式为 A 的完整 UUID、一个空格、B 的完整 UUID 和换行。不要在命令行参数或公开日志中填写会话编号。
2. 等待 `turns ready`。发起端在 A 读取公开版本文件，核对最终回答和 `turn/completed` 的 `completed`。等到 `turns A success` 后，在 B 对只读字节统计发起审批请求。
3. 发起端确认收到对应会话和轮次的人工审批请求，且状态带有 `waitingOnApproval`。看到 `turns B approval` 后中断该轮，不批准命令。确认收到 `interrupted` 且该命令没有执行。
4. 验收器和普通面板共用事件调度，验收器只订阅这两个目标会话。`turns frame A running` 表示选中会话、控制帧及灯珠 RGB 已匹配，随后 `turns A running` 表示离屏渲染及该步附加检查通过。可在发起端用同一单调时钟记录收到各消息的时刻。
5. 验收器在五分钟内检查顺序和渲染。通过时输出 `turns switches=6 missing=none` 与事件计数，并以 0 退出。输入无效时返回 64，未满足验收条件返回 2。正式判断还需核对发起端的回执。详见[本次观测](../docs/agent-v0.7.0/README.md#codex-双会话实测)。

### 空闲调用量复测

构建应用后从仓库根目录运行。脚本使用隔离的模拟客户端，预热 3 秒后测 30 秒，共两轮。默认测试当前应用。可选 `--baseline` 指向自己构建并信任的、支持 `--verify-live idle` 的应用包，放在独立目录下做同时对照。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/measure_idle.py
```

输出的 `index-load`、`metadata`、`starts` 分别计数索引读取、会话元数据读取和预热后的代理启动。两轮均检查只读心跳，不读真实账户。实测功耗还需要在目标设备上测量。

## 卸载和测试

结束使用该副本的客户端后再卸载。安装器仅移除已登记且可匹配的项目项，保留后续编辑、预先存在的相同事件、其他文件和本机生成物。客户端自己记录的 Hook 信任由客户端管理。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py --uninstall
```

离线测试使用临时工程、临时用户目录和假的 CLI，不触及实际项目配置。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/test_install.py -v
```
