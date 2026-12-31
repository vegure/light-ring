# Light Ring v0.7.0 · 接入本机 Codex 与 Claude Code

先用 Companion 的虚拟灯环和演示会话试按键。需要真实会话时再连接本机 Agent，从列表选择提供方、项目目录名和会话编号末六位。即便项目同名，实际路由也使用提供方与完整会话 ID。切换后请重新确认语音草稿。

| 场景 | 可以做什么 | 限制 |
|---|---|---|
| Codex 共享本地服务 | 读取已加载会话的运行、等待与审批状态，按需查询账户限额，给明确指定的活动或空闲会话排队发送普通文字 | 需要本机 CLI 支持共享服务和队列命令 |
| Codex 独立 App Server | 查看本机当前账户索引，按需查询该账户限额。可选 Hooks 补充独立窗口的状态 | 仅有历史记录时显示未知并禁发。不会为观察而恢复会话 |
| Claude Code 终端 | 读取交互和后台会话状态，可以选配 Hooks 及状态栏 | 旧版不向现有窗口注入文字 |
| Claude Code 本地 Mod | 读取当前会话状态、已报告的限额，在空闲时接收经电脑确认的普通文字 | 只在明确加载此 Mod 的本地 macOS 会话内生效。验证基线为 2.1.351 |
| 远端、云端或其他登录配置 | 按本机接口能证明的范围显示 | 不假设所有 IDE、SSH、Desktop 窗口都能被枚举 |

## 启用和停用

电脑端使用已有的本地官方 CLI 及其默认登录。搜索顺序为 `~/.local/bin`、`/opt/homebrew/bin`、`/usr/local/bin`，Codex 还支持应用包中已知的 CLI 位置。请只在可信任的个人账户和本地项目中使用。首次连接不写入 Agent 的配置。点击查询额度时，官方 CLI 可能向服务端发请求。已确认的文字按目标会话原有的模型、计费和权限策略处理。

**首次联调**请选「只读联调 · 禁止投递」。此模式在界面、接入层和 Claude Mod 三处禁用投递。Claude Code 只提供状态，Mod 不查询身份或用量，不调用子进程，不创建投递绑定。Codex 可按需查询当前账户的额度。不同实例不能抢占对方仍有效的心跳。退出上一个实例或等待过期后再重新连接。

按[本机安装说明](INSTALL.md)将运行文件复制到用户私有目录，保留已有设置。Claude Code 可能向插件目录生成类型声明，请勿直接加载签名应用包或 Git 源码中的 Mod。下列命令从本仓库的 `companion/` 目录执行。已使用安装器时无需重复追加 Hooks。

```sh
mod="$HOME/Library/Application Support/LightRing/Integration-v1/ClaudeMod"
helper="$mod/bridge.py"
```

### Codex

1. 连接本机 Agent。可见的共享服务优先走 `codex app-server proxy`。未发现兼容共享服务时回退到独立的 `codex app-server --stdio`。
2. 若其他窗口一直显示未知，先检查是否使用同一个本地 CLI 配置。要启用可选事件，执行下列命令，**只打印配置片段**。

   ```sh
   /usr/bin/python3 -I "$helper" config codex
   ```

3. 审阅后将需要的命令合入受信任项目的 `.codex/hooks.json`，已有同名事件时追加到对应数组。保留已有配置，勿用重定向覆盖文件。只接受自己核对过的 Hook。在需要监控的窗口重启会话，检查 `/hooks`。关闭时移除新增的 `bridge.py hook codex` 项并重新启动该窗口。片段使用本机绝对路径，请勿提交至公开仓库。
4. 只有完整连接中可由当前账户索引定位，且共享服务确认能直接输入的根线程才开放投递。Hook 的会话标识可能由父子线程共用，故独立 Hook 只更新状态。其有效期为 45 秒，长期无事件时回到未知。投递采用 `codex queue --thread <UUID> --message <文字>`，不用 `--resume`。队列按会话自身的调度执行，空闲窗口可能要由用户继续。文字在短命 CLI 进程的参数中可见，勿输入秘密。

连接先按协议初始化，使用 `thread/loaded/list` 和 `thread/list` 读取当前账户索引。共享模式最多 32 个已加载 ID，独立发现最多 12 个最近会话。请求设置 `currentAccountOnly` 和 `useStateDbOnly`。对于共享服务已加载、索引中还没有的会话，仅向同一服务补读 `thread/read` 元数据。可观察临时根会话和最近十分钟创建的空闲、无预览、非分叉根窗口，禁止向这些未索引会话投递。它们显示的是同一服务当前账户的额度。补读和投递前的状态复查都指定 `includeTurns: false`。接口可能附带预览，程序不保留、不显示、不转发预览或自动生成的会话标题。

空窗口刚启动时，官方服务已可返回 `idle`。[Codex 对首轮 Hook 的说明](https://github.com/openai/codex/issues/54353)指出，`SessionStart` 会延到第一轮任务才执行。若要在输入前看见真实状态，必须让窗口与光环连到同一服务，见[本机共享服务](INSTALL.md#本机共享服务)。

#### 状态如何更新

- 连接时先读一次会话。之后监听 [Codex App Server](https://developers.openai.com/codex/app-server/) 的状态、会话生命周期和账户变化，以及本地 Hook、Mod 文件的替换或删除。通知触发重新核对会话归属和状态，不直接赋予投递权限。未连接同一共享服务时，实时性取决于本地事件能否送达。
- 同一来源的首个事件开启 15 ms 合并窗口。每批事件仅启动一个单次计时器，提前回调时仍按原截止时间等待，后续通知不会延长窗口。没有事件时不启动这项计时。15 ms 是合并时长，实际更新还取决于系统调度和客户端响应。
- 正在读取时又收到事件，读完再补一次。两种客户端可以独立更新。Mod 心跳只重读本地记录，内容不变时不重绘面板。额度仍按需查询。
- 空闲时约每 30 秒复核，任务进行或等待时约每 8 秒复核。终态、Hook、Mod 和额度按各自有效期提前处理。已找到 Codex CLI 但服务不可用时，复核从 1 秒开始退避，最长 30 秒。已回退到独立服务时单独安排共享服务重试。Claude CLI 按常规节奏复核。电脑唤醒、桥接归属或目录改变后重新核对绑定，必要时重新选择会话。
- Companion 每 5 秒续期一次本机桥接。续期不会主动读取两端会话。仅连接实体环时才每 2 秒补发蓝牙帧，满足固件 6 秒断联保护。窗口可见时才调度动态灯效。
- 关窗和仅关闭显示器时保持会话。系统睡眠、连接重置、心跳中断或其他实例接管后，先前的选择和发送确认会失效。恢复后重新核对目标并手动选择。投递前会再检查当前连接、心跳和确认有效性。若队列进程已经启动或文字已经写入管道，请先检查原会话，应用不会自动重发。
- Codex 首次建立共享连接超时并回退到独立服务时，允许一次较早的重连检查。正常连接仍由事件驱动。外部命令等待输出和退出共用一次超时预算，取消或到期后结束等待。

#### Codex 轮次和绑定

**如何判断一轮结束**　共享服务的执行、等待输入和审批状态优先。光环只把 `thread/status/changed` 当作活动证据，单独收到 `idle` 时保持空闲。项目 Hook 用本次连接特有的轮次标记和起始时间关联事件，不写入原始轮次编号。根会话回到空闲且同轮出现 `Stop` 或 `Interrupt` 时，分别显示绿色完成或暖白中断，最多保留到该事件发生后 8 秒。开始下一轮或更换绑定即清除提示。短任务可能跳过执行动画，若未捕获开始或终态，界面可能直接显示空闲。

只有独立 Hook 时，显示的是最近一次事件，无法确认共享服务是否已经空闲。其他 Hook 可能让一次 `Stop` 后继续执行。绿色只表示收到结束信号，具体结果以原客户端和工程测试报告为准。验收器另外由发起端核对确切轮次与 `turn/completed` 结果。参见 [Codex Hook 事件语义](https://developers.openai.com/codex/hooks/)和[双会话任务验收](INSTALL.md#双会话任务验收)。

**Mac 网络与账户切换**　独立客户端仅采用已有的本机回环 HTTP 或 HTTPS 代理，排除带认证信息、路径、查询串或远端主机的地址。不会复制整个环境或修改系统设置。已运行的共享服务无法继承后设置的代理。若发现本机 HTTPS 代理，已索引会话的额度由同一官方 CLI 的短时独立进程读取。查询前后在独立进程及返回时在共享服务分别按当前账户和精确会话 ID 校验。校验失败就丢弃结果。手动指定的测试套接字全程仅连接该服务。旧版或未知的账户变化会使绑定失效。仅对本机协议明确说明为同一账户启动就绪的 `workspaceRoutingReady` 保留绑定。

参考 [App Server](https://developers.openai.com/codex/app-server/)、[Hooks](https://developers.openai.com/codex/hooks/) 和 [CLI 队列](https://developers.openai.com/codex/cli/reference/#codex-queue)。

### Claude Code

**新终端推荐只对本次会话开启 Mod**。优先使用[安装器生成的启动器](INSTALL.md#加载和停用)。也可以用支持 Mod 的 Claude Code 在目标项目目录执行下列命令，退出此会话后即停用。

```sh
claude --plugin-dir "$mod"
```

Mod 每 1.5 秒检查一次本机 Companion 心跳。只读连接下只观察 `session.info()`、`session.id()` 和状态。在完整连接下还能读取 `session.usage()`，仅在本机空闲且原会话、临时绑定标识、有效期均匹配时调用 `prompt.submit`。收到文字后若用户已切换会话、出现审批或会话忙碌，就丢弃该次投递。命名管道只用于交接一次文字，不把语音内容写入普通文件。若 Agent 拒绝或用户中断，回到原会话查看，不自动重试。Mod 会话状态超过 8 秒即失效。新到的审批、工作中等 Hook 可否决过时的空闲状态。

完整连接下，Mod 在宿主许可时用 `session.identity()` 在内存中比较登录方式、账户和组织的变化。它不传递这些字段，不保存身份文件，也不会请求凭据。若宿主拒绝调用，尊重拒绝。观察到切换账户、登录或退出时，撤销旧绑定及额度，等下一次主会话回答。旧版状态栏不提供账户标识，配套 Hooks 可额外识别会话重启及认证失败。若在外部切换登录且宿主没有发出任何信号，请断开并重开会话后再查。

**旧 CLI** 可直接使用 `claude agents --json --all` 对应的监控能力。需要订阅数据时，以下命令仅在新启动的会话使用临时 Hooks 和轻量额度状态栏，退出即可还原原来的使用方式。

```sh
claude --settings "$(/usr/bin/python3 -I "$helper" config claude-status)"
```

若要保留自定义状态栏，将 `claude-status` 改为 `claude`，仅加载 Hooks。需要同时保留已有状态栏和额度统计，可在自己的状态栏脚本中把同一份标准输入再交给 `/usr/bin/python3 -I "$helper" status` 并忽略其标准输出，避免将原始 JSON 记入日志。集成脚本本身不会改全局设置。状态栏需要在 Companion 连接后重新产生快照。

参考 [会话 JSON](https://code.claude.com/docs/en/agent-view#read-session-state-from-a-script)、[Hooks](https://code.claude.com/docs/en/hooks)、[状态栏](https://code.claude.com/docs/en/statusline#rate-limit-usage)、[Mod API](https://code.claude.com/docs/en/plugins/mods/api) 与 [本地 Mod 测试](https://code.claude.com/docs/en/plugins/mods/test)。

## 数据解释与故障处理

- **任务状态**由本机状态快照提供。忙碌之后空闲只表示该轮结束，不能据此判断测试通过。等待可能来自工具、登录或沙盒。涉及权限、文件改动、命令和敏感操作的批准均在原窗口完成。仅发送经屏幕确认的一行普通文本，最多 1024 字节，不支持以 `/`、`!` 开头的本机命令。
- **Codex 额度**取 `account/rateLimits/read` 中目标桶 `rateLimitsByLimitId.codex`，兼容旧版单桶字段。新协议传 `excludeResetCreditDetails: true`，只在收到参数不兼容的明确错误时回退到无参读取。收到对应的 `account/rateLimits/updated` 后在下一次读取流时更新。窗口按服务端返回的分钟数显示，只有明确的 10080 分钟才标周。90 秒后需重新查询，登录状态变化时清空。独立显示的 Hook 如未匹配本机账户索引，无法证明归属，禁发且不绑定额度。
- **Claude 额度**取同一会话上一次报告的 `five_hour` 和 `seven_day`。状态栏使用 Unix 秒，Mod 使用 ISO 时间。初次模型响应前、API Key、部分套餐或缺失字段都可能无数据。读取本地快照不会强制向服务器刷新。独立的 `quotaAt` 在首次观测到窗口、额度字段变化或 Mod 确认主会话产生新的回答时更新，心跳、界面重绘、窗口减少均不顺延。超过 10 分钟或窗口到达重置时间即失效。有效的状态栏额度不会被空 Mod 心跳覆盖。网关消费预算、上下文使用和 API 费用不混入。
- **窗口过期**后该窗口显示未知。剩余 0% 为有效值。不能从时间推断重置后一定已恢复到 100%。不足 1% 或超过 99% 且未到端点时，屏幕显示 `<1%` 或 `>99%`，线上的整数相应为 1 或 99，只有精确耗尽才发 0。查询超时导致服务重连时，请在提示后重新选择会话。
- **慢进程和断开**时，每个提供方独立排队，等待上限为 10 秒。实际执行时再分别计时，会话快照为 3 秒，Codex 额度为 8 秒，Claude 普通文字投递为 6 秒。重复刷新共用同一次抓取。Codex 额度请求超时后弃用原来的辅助连接，防止迟到响应进入下一次读取。断开会终止本应用启动的辅助进程，不关闭用户自己的会话。投递超时后先核对原窗口，避免重复发送。
- **隐私范围**。本地 `~/Library/Application Support/LightRing/Bridge-v1` 限当前用户访问。正常连接时仅短时处理会话 ID、项目目录末级名称、状态、额度窗口、时间和临时绑定标识。Hook 不读取转录文件，不把提示词、工具参数、音频或凭据存入状态目录。过期记录不再使用，正常连接期间会清理超过一小时的记录。退出后可以自行清除该目录。官方 CLI 仍按自身策略维护其状态和日志。
- **只读诊断**可用 `AgentBridge(observeOnly: true)`。它不创建、更新或清理上述目录，不开启心跳，拒绝投递。只读模式仍会运行本机 CLI，并可在调用查询时读取该账户的限额。诊断程序不能输出用户文本、目录名或会话 ID。

## 离线验证

```sh
./swiftpm.sh test -j 2 --filter AgentProvidersTests
/usr/bin/python3 -I Integration/tests/test_bridge.py -v
/usr/bin/python3 -I -B Integration/tests/test_install.py -v
/usr/bin/python3 -I Integration/tests/check_codex_schema.py
/usr/bin/python3 -I Integration/tests/check_claude_mod.py
```

后两条可在末尾传入官方 CLI 的绝对路径。它们使用新建的临时空用户目录，前者生成协议 schema，后者调用 Claude Code 自带的 `plugin validate` 和 `plugin test` 模拟事件。旧版 Claude CLI 可能尚无 Mod 测试命令。这里使用本地开发插件，不提交插件目录。目录发布的独立许可证检查属于另一个流程。

Swift 测试真的启动合成子进程、校验代理 WebSocket 与 stdio 两条路径、一次性 FIFO、断连、超时、会话切换和只读模式。以上只证明本机协议和适配器行为，不能代替用户账户、实际会话或 BLE 样机验收。
