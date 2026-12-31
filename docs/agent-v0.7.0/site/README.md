# 生成 Light Ring v0.7.0 发布附件与 Pages

从含历史提交的完整仓库根目录执行。[五种玩法](https://vegure.github.io/light-ring/#playground)用示例数据模拟灯效，不读取访客的麦克风或传感器。基础固件见 [v0.6.10 发布页](https://github.com/vegure/light-ring/releases/tag/v0.6.10)。下方的 [v0.7.0 发布包](https://github.com/vegure/light-ring/releases/tag/v0.7.0)用于可选的 Codex 扩展。

## 发布包

需要 Apple Silicon Mac、Swift 6 命令行工具、Python 3.12 和仓库锁定的 [ESP-IDF 环境](../../../tools/repro/env/esp-idf.json)。下面的命令构建、签名和检查本地副本，不登录、不上传、不烧录。

```sh
set -eu
T="$(mktemp -d)"
./companion/build-app.sh
python3 -B firmware/agent/verify.py --repeat --out "$T/idf"
python3 -B tools/agent-v0.7.0/release.py "$T/release" --firmware "$T/idf/LightRing-v0.7.0-firmware-agent.zip"
python3 -B tools/agent-v0.7.0/release.py "$T/release"
(cd "$T/release" && shasum -a 256 -c SHA256SUMS)
```

发布包只含签名应用与经过核对的固件包，另附两个 ZIP 的 SHA-256 清单。验证工具会用系统归档工具解压应用并核对签名、架构、观察脚本和私有路径。固件验证覆盖 43 份输入和 5 份烧录文件。Mac 签名和工具链可能使重新编译的 ZIP 摘要不同，下载时请对照同次发布的校验清单。

## 站点

[生成工具](../../../tools/agent-v0.7.0/pages.py)复用 v0.6.10 站点的 105 个交付文件。下列命令从已发布站点的固定提交提取基线。也可以按[原站构建说明](../../industrial-design/site/README.md)生成同一基线。新站点在单独目录创建，不修改旧工程。

```sh
set -eu
T="$(mktemp -d)"
mkdir "$T/base"
git archive 6ef03ec53d8b6e543ec732c64a94042ecf334462 | tar -x -C "$T/base"
python3 -B tools/agent-v0.7.0/pages.py "$T/pages" --base "$T/base"
python3 -B tools/agent-v0.7.0/pages.py "$T/pages"
(cd "$T/pages" && shasum -a 256 -c checksums-v0.7.0.txt)
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$T/pages"
```

- [首页模板](companion.html)依次展示五种玩法、按键操作、工作原理、[软件 DIY](../../../firmware/DIY.md)、可选扩展和工程资料。[样式](companion.css)和[交互](companion.js)支持用中心键循环切换，或直接选择一种玩法。`#diy` 提供基础固件、校验清单和源码入口。`#companion` 可展开 Mac 端的离线截图。
- 构建时把原版影片、概念片与七个工程章节插入模板对应位置，保留原站交互和地址。请检查 `#product`、`#voice`、`#agent` 与 `#bom` 等链接能直接到达目标，位于折叠区的内容应自动展开。
- 上面的 Python 服务适合预览排版。测试影片跳转时，请用支持 HTTP Range 的静态服务器，确认拖动进度条或选择章节后能从指定时间播放。
- 原首页逐字节保存为 [index-v0.6.10.html](https://vegure.github.io/light-ring/index-v0.6.10.html)。站点的旧清单仅把这一项改到归档文件名，保留全部原始摘要。新清单覆盖 111 项。部署时合入 `gh-pages`，保留其他历史版本目录和 `.nojekyll`。
- 提交及发布后核对仓库首页与 Pages 的版本、基础固件和扩展下载入口及文件摘要。用浏览器实际检查切换、手机布局、视频跳转、物料检索、报价、仿真和三维装配。扩展附件可再次用上面的 `release.py` 校验。
