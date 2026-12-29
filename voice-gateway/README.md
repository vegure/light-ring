# Light Ring v0.6.10 可选语音网关

这是一台灯环的按键对讲原型。固件把单次录音发给你部署的 HTTPS 网关。网关调用 [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/)，将回答解包成扬声器可播放的 PCM。灯环不需要保存模型 API 密钥。只使用本地音效时，无需部署网关。

## 先离线验证

在仓库根目录运行。需要 Python 3.11 或更高版本，只用标准库。

```sh
cd voice-gateway
python3 -B -m unittest -v
```

测试通过本机回环端口收发 HTTP，模拟模型响应，检查 µ-law 解码、WAV 格式、鉴权、会话隔离、时长上限和异常处理。无需联网、密钥或真实录音。

## 单设备部署

1. 用 `python3 -c 'import secrets; print(secrets.token_hex(32))'` 生成一个独立随机设备令牌，保存在密码管理器。不要把令牌、Wi-Fi 密码、密钥或含这些内容的固件提交到仓库。
2. 在网关主机用密钥管理器或进程管理器注入下表中的环境变量。在 `voice-gateway/` 下运行 `python3 gateway.py`，进程仅监听 `127.0.0.1:8787`。请用普通用户运行，保留本机防火墙。

| 环境变量 | 用途 |
|---|---|
| `LIGHT_RING_TOKEN` | 必填。设备令牌，32–128 个 ASCII 字母、数字、减号或下划线 |
| `OPENAI_API_KEY` | 必填。[项目 API 密钥](https://developers.openai.com/api/docs/quickstart)，只放在网关主机 |
| `OPENAI_AUDIO_MODEL` | 默认 [gpt-audio-1.5](https://developers.openai.com/api/docs/models/gpt-audio-1.5)，替换时确认支持 WAV 输入和 24 kHz 单声道 16 位 WAV 输出 |
| `OPENAI_AUDIO_VOICE` | 默认 `alloy`，可更换为模型支持的音色 |

3. 在同一主机用 HTTPS 反代。把以下 [Caddy 配置](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)中的域名换成自己的，配置 DNS 和[证书签发](https://caddyserver.com/docs/automatic-https)。设备须能解析该域名并信任证书链。只向受信任的设备网络放行，限制访问频率和开销。不要将 Python 原型服务器直接暴露到公网，也不要记录请求头、请求体或音频。

```caddyfile
voice.example.com {
    request_body {
        max_size 64000
    }
    reverse_proxy /v1/talk 127.0.0.1:8787
}
```

4. 运行 `curl -i -X POST https://voice.example.com/v1/talk`，应得到 `401`。这一步验证域名、证书链和网关路由，不发送录音或调用模型。若证书验证失败，请修复证书链。
5. 按[固件说明](../firmware/README.md)启用扬声器和对话，将 `LR_VOICE_URL` 设为 `https://voice.example.com/v1/talk`，将 `LR_DEVICE_TOKEN` 设为 `LIGHT_RING_TOKEN` 的值。令牌泄露或设备丢失时立即在网关更换令牌并重启服务。

## 录音、上下文和费用

请先告知使用者回答由 AI 生成，在参与者知情同意后使用。网关向 OpenAI 发送本次录音及同一会话最多两轮历史录音和回答文本。短期上下文仅保留在进程内存里，闲置 120 秒、切换会话或重启后清空。网关不写音频文件或访问日志。API 请求设置 `store=false`，服务商的临时存储与安全日志仍遵循[数据政策](https://developers.openai.com/api/docs/guides/your-data)。

真实对话会产生 [API 费用](https://developers.openai.com/api/docs/pricing)，重复发送的上下文也会计入输入。配置独立项目和用量告警。请求发出后即使取消播放或上游超时，也可能产生费用。网关不会自动重试。

## 设备接口

| 项目 | 约定 |
|---|---|
| 方法和路径 | `POST /v1/talk` |
| 请求头 | `Authorization: Bearer <设备令牌>`、`X-Session: <16 位十六进制>`、`Content-Type: audio/basic` 和准确的 `Content-Length` |
| 请求体 | 8 kHz 单声道 G.711 µ-law，2,000–64,000 字节（0.25–8 秒）。不带 WAV 头，不压缩或分块 |
| 成功 | `200`，`application/octet-stream` 和准确的 `Content-Length`。24 kHz 单声道有符号 16 位小端 PCM，最多 20 秒（960,000 字节） |
| 请求拒绝 | `400` 格式或长度错误，`401` 鉴权失败，`413` 过长，`415` 类型错误，`429` 上一轮仍在处理 |
| 网关失败 | `502` 上游失败或回答不完整、超长、格式不符，`504` 读写超时。模型连接超时设为 20 秒，网关不把供应商错误正文转发给设备 |
