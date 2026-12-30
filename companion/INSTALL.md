# Light Ring · 本机项目接入

从可信的完整仓库根目录执行，使用 macOS 自带的 Python 3 命令行工具。先查看将要变动的文件数。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py
```

## 安装

如果 `claude` 已指向支持本地 Mod 的 Claude Code **实际可执行文件**，下面一组命令可同时安装 Hooks 和本项目的 Claude 启动器。当前验证使用的 Mod 接口基于 Claude Code 2.1.351。若当前终端默认版本较旧或是符号链接，请将 `cli` 改为合适版本的绝对路径，文件名需为 `claude`。安装器不启动该文件，不检查账号。

```sh
cli="$(command -v claude)"
/usr/bin/python3 -I companion/Scripts/install-integration.py --install --claude-cli "$cli"
/usr/bin/python3 -I companion/Scripts/install-integration.py --check
```

如需仅安装 Hooks 和 Mod 文件，省略 `--claude-cli "$cli"`。重复安装会同步自己维护的文件，保留已有的启动器。只运行 `--check` 时，退出码 0 表示文件与登记相符，**不能证明客户端已加载、授权或连接**。

安装范围如下。

| 位置 | 操作 |
|---|---|
| 项目 `.codex/hooks.json` | 追加 Light Ring 的 Codex 事件 |
| 项目 `.claude/settings.local.json` | 追加 Claude Code 事件，保留其他 Hooks、权限和原来的状态栏 |
| `~/Library/Application Support/LightRing/Integration-v1/ClaudeMod` | 复制插件清单、两个 Hook 文件及 `bridge.py`，与签名应用和公开源码隔离 |
| 同级 `install.json` | 私有安装记录，含仓库路径摘要、所添加的事件和受管文件摘要，不含账号、历史配置和使用量 |
| 同级 `claude-light-ring` | 可选启动器，始终进入这一份仓库，只接受零参数，追加本机 `--plugin-dir` |

不要提交项目本地配置、安装记录、启动器或客户端自动生成的类型声明。私有副本由本机一个工作目录管理。如果需要切换工作目录，请先在原目录卸载。

## 加载和停用

1. 在 Companion 中连接本机客户端。新建会话前先让 Companion 处于准备状态，便于接收启动事件。
2. 按[官方 Codex Hooks 说明](https://developers.openai.com/codex/hooks/)在可信项目中查看 `/hooks`，逐条检查新增事件的来源、绝对路径和命令。通过客户端审阅后再重开目标会话。安装器不会更改信任记录。已配置相同事件的全局脚本仍会各自运行。
3. [Claude 项目 Hooks](https://code.claude.com/docs/en/hooks)在当前项目生效。需要 Mod 时，在一个新终端中手动执行下面任意一种方式。`--plugin-dir` 只在[该次会话](https://code.claude.com/docs/en/cli-reference)加载，不改动全局插件列表。请在终端内核对可信来源及授权。退出目标终端会话即可停用 Mod。

```sh
"$HOME/Library/Application Support/LightRing/Integration-v1/claude-light-ring"
```

未安装启动器时，在项目根目录手动打开兼容的客户端。

```sh
claude --plugin-dir "$HOME/Library/Application Support/LightRing/Integration-v1/ClaudeMod"
```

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

另开终端启动上面的 Claude Mod。完成后先退出测试窗口和 Companion，最后在第一个终端停止自己的服务。普通启动的桌面客户端可能使用其他服务。切勿为连接灯环而启用公网监听、跳过信任审阅或关闭原有客户端。

## 只读验收

先退出其他正在连接的 Companion。构建后在仓库根目录按需运行下列命令，每次只启动一项。它们会在内存中验证真实界面与 76 颗灯的帧，不截图、不打开麦克风、不发送模型任务。`claude` 和 `turns` 不请求额度，其他模式会通过官方客户端读取 Codex 额度。**所有模式下 Claude Code 都只用于状态同步**。客户端自己的插件和状态栏仍受原客户端配置控制。

```sh
./companion/build-app.sh
app="companion/dist/Light Ring.app/Contents/MacOS/LightRing"
"$app" --verify-live codex
```

| 传给 `--verify-live` 的参数 | 通过条件 |
|---|---|
| `codex` | 选中当前服务能确认的会话，用返回的窗口核对外圈、中圈和未知标记，再恢复状态显示 |
| `claude` | 在加载 Mod 的本地空闲会话收到状态，确认灯光和选择一致，不查额度 |
| `hooks` | 观察到 Codex 新 Hook 的真实阶段并核对 Codex 额度，单独启动空窗口不满足要求 |
| `project` | 同时捕获 Codex 的真实 Hook 和 Claude Mod，跨客户端切换并检查 Codex 额度。空会话测试用 `combined` |
| `shared /绝对路径/套接字` | 只连接显式指定的本机官方服务，要求两个已加载的空闲 Codex 会话，完成往返切换和额度显示 |
| `combined /绝对路径/套接字` | 在上一项基础上加入一个 Claude Mod，会话切换一整圈 |
| `turns /绝对路径/套接字` | 只跟踪指定的两个 Codex 临时根会话，检查五次状态变化和六次切换。需要独立的发起端，见下文 |

除 `turns` 外，程序输出 `observer ready` 后，在另一终端打开要验证的空会话。Claude 使用上方的启动器。Codex 先检查项目 Hooks 是否可信。已在共享服务中确认活动状态的会话优先显示「共享服务」，应选对应验收方式。只有历史索引时不会声称已获得实时状态。Hook 只证明阶段，若该会话未进入当前账户索引，额度验收会另选可证明归属的 Codex 会话，并明确标记这一点。这些模式最多等待 55 秒寻找目标，退出码 2 表示条件未满足或校验不一致。

指定套接字的验收不会自行创建会话、恢复历史或开启服务。须由本机用户拥有套接字、发布目录及实际端点目录，且不向组或其他用户开放。没有此类服务时，直接在「只读联调」内用单击、双击和会话列表验证。未知窗口与剩余 0% 的标记分别为琥珀色与红色。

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

构建应用后从仓库根目录运行。脚本使用隔离的模拟客户端，预热 3 秒后测 30 秒，共两轮。默认测试当前应用。可选 `--baseline` 指向自己构建并信任的旧版应用包，放在独立目录下做同时对照。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/measure_idle.py
```

输出的 `index-load`、`metadata`、`other`、`starts` 分别计数索引读取、会话元数据读取、另一模拟客户端的启动和预热后的代理启动。两轮均检查只读心跳，不读真实账户。实测功耗还需要在目标设备上测量。

## 卸载和测试

结束使用该副本的客户端后再卸载。安装器仅移除已登记且可匹配的项目项，保留后续编辑、预先存在的相同事件、其他文件和本机生成物。客户端自己记录的 Hook 信任由客户端管理。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py --uninstall
```

离线测试使用临时工程、临时用户目录和假的 CLI，不触及实际项目配置。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/test_install.py -v
```
