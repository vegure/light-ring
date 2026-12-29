# Light Ring · Agent 状态同步

**[观看 40 秒概念片](https://vegure.github.io/light-ring/#agent)**　·　[1080p / 50 fps](https://vegure.github.io/light-ring/media/agent-v0.6.10.mp4)　·　[540p / 25 fps](https://vegure.github.io/light-ring/media/agent-v0.6.10-lite.mp4)　·　[简中字幕](Agent-Sync.zh-CN.srt)　·　[English](Agent-Sync.en.srt)

[![Light Ring 的外圈显示本时段余额，中圈显示本周余额，点击播放概念片](Agent-Sync.jpg)](https://vegure.github.io/light-ring/#agent)

如果电脑正在跑测试，你能不能只看桌上的灯，就知道何时需要回来处理？片中演示了一次从发出语音指令、确认重试到查询会员额度的过程。英文对白使用合成语音，画面保留英文原句和中文译文。

**这是交互概念演示。** 片中任务、按钮事件、等待时间、12 项测试和会员额度均来自[示例时间线](events.json)。没有读取真实账户、调用在线 Agent 或连接样机。配音中的 Agent 回复模拟由电脑播报。当前装配未配扬声器，[现有语音功能](../../firmware/README.md)与本片的任务同步方案是不同功能。

## 看灯光读进度

| 时间 | 操作与状态 | 灯环与画面 |
| --- | --- | --- |
| 00:00 | 电脑与 Light Ring 建立联系 | 图标和移动光点表示连接 |
| 00:02.5 | 轻点一次，再按住中心键说 “Run the test, please.” | 青色内圈随人声变化，松开发送 |
| 00:06.5 | Agent 执行 12 项测试 | 蓝光旋转，外圈每 3 颗对应一项。画面中白色空心格表示当前正在跑的测试 |
| 00:11 | 一项失败，Agent 问是否重试 | 两侧琥珀色弧段呼吸，等人回复 |
| 00:15.5 | 轻点再按住，说 “Yes, try it again.” | 内圈转青，录下确认 |
| 00:19 | 重试第 12 项 | 前 11 项的结果保留，最后一项重新执行 |
| 00:21.5 | 全部通过 | 绿光从内圈扩到外圈 |
| 00:24.5 | 轻点再按住，问 “How much of my plan is left?” | 青色内圈响应语音 |
| 00:29 | 等待额度数据 | 紫色光点旋转，此时无须用户回复 |
| 00:31 | 查看剩余额度 | 由 12 点方向顺时针填充。外圈 27/36 为本时段 75%，中圈 12/24 为本周 50%，内圈熄灭 |
| 00:38 | 返回常态 | 三圈恢复流动光效，40 秒结束 |

## 如果要接入电脑

以 [Codex App Server 官方协议](https://developers.openai.com/codex/app-server/) 为例，电脑端程序可以按任务 ID 区分 `turn/started`、需要补充输入的 `tool/requestUserInput`（实验性）和 `turn/completed`。完成事件仍要检查状态。片中的逐项进度需要测试程序提供，不能从开始、结束两个事件推算。等待确认时，电脑应保留原请求并校验回复对应的任务。

额度查询可参考同一协议的 [账户与速率限制](https://developers.openai.com/codex/app-server/)，由电脑读取 `account/rateLimits/read` 并按 `account/rateLimits/updated` 刷新。示例假定两个窗口的 `usedPercent` 分别是 25、50，剩余灯数取 `round(灯数 × (100 − usedPercent) / 100)`。窗口长度和可用字段随账户而变，实际标签须按返回的窗口确定。未知值应显示不可用，避免误报为额度耗尽。灯环只需接收状态、进度和有效的百分比，不需要账户凭据。

## 画面依据和验证边界

- 影片基于 v0.6.10 [装配网格](../../assembly-mesh/scene/)的 47 组部件、正式板面贴图和既有[光学传输数据](../v0.6.10-voice/render/README.md)。相机沿三维模型运动。键帽下沉 0.35 mm，提示轮廓跟踪透视投影。手势时序参考固件的轻点、再次按住和 500 ms 录音门槛。
- [灯效脚本](render.py)按 PCB 实际位序驱动 36、24、16 颗灯，每颗使用 192,000 条标称光线的传输结果。双色刻度按点亮灯数计，实物扩散、相邻漏光和视觉边界还需样机验证。音量曲线取自干声，配乐不会点亮录音指示。
- 灯效按每个 RGB 通道满码 12 mA 估算，动画动态电流峰值 248.66 mA，录音和等待额度时峰值 29.84 mA。该估算未计静态电流、无线及整机耗电。若将电脑端回复改成设备播音，还需按[固件语音限流](../../firmware/components/core/src/app.c)重新分配灯光预算并实测。片中灯效未写入设备固件。
- [验证记录](checks.json)覆盖完整 2,000 帧主片和 1,000 帧轻量片、两版的音频对齐与章节、每种语言 18 条字幕。验证脚本从解码图像的灯珠投影位置取色，32.4–37.5 秒分别检查 256 帧和 128 帧的额度显示。这些检查只验证影片呈现。
- 两版共用 48 kHz 立体声混音。主片约 22.32 MB，网页默认播放约 3.68 MB 的轻量版。网页支持逐章跳转和字幕选择。原[英文问答宣传片](../v0.6.10-voice/README.md)继续单独提供。

## 从仓库重建

在完整仓库根目录执行。现有成片可直接播放。校验依赖 Python、NumPy、SciPy、Pillow、FFmpeg 和 ffprobe。完整渲染还需要 macOS 上可用的 Metal、Clang、系统字体、Shapely 和启用 libx264 的 FFmpeg。本次环境为 Python 3.12.10、NumPy 2.3.5、SciPy 1.18.1、Pillow 13.0.0、Shapely 2.2.0、FFmpeg 8.0.1。使用仓库中的 [40 秒混音](score.wav) 和时间线，无需语音服务或账号。

```sh
set -eu
A=video/v0.6.10-agent
W="$(mktemp -d)"
export PYTHONDONTWRITEBYTECODE=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B "$A/verify.py"
python3 -B video/v0.6.10-voice/render/render.py prepare --work "$W"
python3 -B "$A/render.py" --work "$W"
python3 -B "$A/edit.py" --work "$W" --out "$W/rebuilt"
python3 -B "$A/verify.py" --out "$W/rebuilt" --write
printf '%s\n' "$W/rebuilt"
```

轻量版采用单线程 H.264 编码，避免并行码率分配带来的文件差异。默认校验会核对提交文件的 SHA-256。重建时用新的临时目录，`--write` 只在全部验收项通过后新建一份结果。不同 GPU、字体或编码器可能导致像素和文件摘要不同。
