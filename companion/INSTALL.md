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

先退出其他正在连接的 Companion。构建后在仓库根目录按需运行下列命令，每次只启动一项。它们会在内存中验证真实界面与 76 颗灯的帧，不截图、不打开麦克风、不发送模型任务。除 Claude 单独测试外，程序可通过官方客户端读取 Codex 当前账户的额度。**所有模式下 Claude Code 都只用于状态同步**。客户端自己的插件和状态栏仍受原客户端配置控制。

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

程序输出 `observer ready` 后，在另一终端打开要验证的空会话。Claude 使用上方的启动器。Codex 先检查项目 Hooks 是否可信。已在共享服务中确认活动状态的会话优先显示「共享服务」，应选对应验收方式。只有历史索引时不会声称已获得实时状态。Hook 只证明阶段，若该会话未进入当前账户索引，验收会另选可证明归属的 Codex 会话查询额度，并明确标记这一点。只读验收最多等待 55 秒寻找目标，退出码 2 表示条件未满足或校验不一致。一次会话状态变化或短时网络问题都可能需要重试。

指定套接字的验收不会自行创建会话、恢复历史或开启服务。须由本机用户拥有套接字、发布目录及实际端点目录，且不向组或其他用户开放。没有此类服务时，直接在「只读联调」内用单击、双击和会话列表验证。未知窗口与剩余 0% 的标记分别为琥珀色与红色。

## 卸载和测试

结束使用该副本的客户端后再卸载。安装器仅移除已登记且可匹配的项目项，保留后续编辑、预先存在的相同事件、其他文件和本机生成物。客户端自己记录的 Hook 信任由客户端管理。

```sh
/usr/bin/python3 -I companion/Scripts/install-integration.py --uninstall
```

离线测试使用临时工程、临时用户目录和假的 CLI，不触及实际项目配置。

```sh
/usr/bin/python3 -I -B companion/Integration/tests/test_install.py -v
```
