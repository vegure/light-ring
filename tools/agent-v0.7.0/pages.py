#!/usr/bin/env python3
"""Build the v0.7.0 Pages overlay on the verified industrial-design site. Offline."""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import shutil
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/agent-v0.7.0"
TEMPLATE = ROOT / "docs/industrial-design/site/index.html"
OLD = "checksums-v0.6.10.txt"
ARCHIVE = "index-v0.6.10.html"
PREFIX = "companion/v0.7.0"
MANIFEST = "checksums-v0.7.0.txt"
REPO = "https://github.com/vegure/light-ring"
DOWNLOAD = REPO + "/releases/download/v0.7.0"
BASE_DIGEST = "d8f8e3a74184a729d55a3af93912bbe0e3d0a39fdf059e6292ef210086f75d5c"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def render():
    text = TEMPLATE.read_text(encoding="utf-8")

    def edit(before, after):
        nonlocal text
        need(text.count(before) == 1, "Check the source template near " + before[:60])
        text = text.replace(before, after)

    edit("Light Ring · 三圈光，五种玩法 | v0.6.10", "Light Ring v0.7.0 · Codex 桌面光环")
    edit("Light Ring v0.6.10 · 76 颗灯，一枚掌上光环", "Light Ring v0.7.0 · Codex 桌面光环")
    edit("一枚直径 84 mm 的互动光环。看英语语音示例与 Agent 状态同步概念动画，",
         "用 Mac 虚拟光环跟踪 Codex 会话、审批和额度。下载 Companion 和 ESP32-S3 固件，")
    edit("/media/cover-v0.6.10.jpg", f"/{PREFIX}/companion.png")
    edit("</head>", f'<link rel="stylesheet" href="{PREFIX}/companion.css">\n'
                     f'<script defer src="{PREFIX}/companion.js"></script>\n</head>')
    edit('class="brand" href="#product"', 'class="brand" href="#companion"')
    edit("<small>v0.6.10</small>", "<small>v0.7.0</small>")
    edit('<nav aria-label="章节">', '<nav aria-label="章节"><a href="#companion">桌面</a>')
    edit('href="#product">Light Ring　↑', 'href="#companion">Light Ring　↑')
    edit('class="skip" href="#product">跳到影片', 'class="skip" href="#companion">跳到桌面光环')
    edit('<h1 id="film-label"', '<h2 id="film-label"')
    edit("三圈光，五种玩法</h1>", "三圈光，五种玩法</h2>")
    edit("<main>", "<main>\n" + (DOC / "site/companion.html").read_text(encoding="utf-8").rstrip())
    edit("<span>产品宣传片</span>", "<span>v0.6.10 宣传片</span>")
    edit("概念动画　/　40 秒", "v0.6.10 概念动画　/　40 秒")
    edit("轻点，再按住中心键发出指令。看灯光就能分清 Agent 正在执行、等你确认，还是在等服务响应。",
         "片中手势为早期方案。v0.7.0 启用 Mac 听写后，直接按住约 0.5 秒，内圈变青再说话。"
         "在实体环上轻点再长按用于切换模式。")
    edit("<strong>可选语音演示</strong>", "<strong>v0.6.10 独立语音演示</strong>")
    edit("中心键切换默认五种玩法。", "以下硬件和仿真沿用 v0.6.10，未计入 RF1 或蓝牙常驻负载。中心键切换默认五种玩法。")
    edit("想让光环开口回答，", "影片中的独立联网语音方案")
    edit("主板、结构、固件与制造资料统一为 v0.6.10。",
         "Mac Companion 与蓝牙固件为 v0.7.0。主板、结构与制造资料沿用 v0.6.10。")
    edit('  <div class="downloads">', f'''  <div class="links release-links">
   <a href="{REPO}/releases/tag/v0.7.0">v0.7.0 发行说明</a>
   <a href="{DOWNLOAD}/LightRing-v0.7.0-macOS-arm64-codex.zip">Mac Companion</a>
   <a href="{DOWNLOAD}/LightRing-v0.7.0-firmware-agent.zip">ESP32-S3 固件</a>
   <a href="{DOWNLOAD}/SHA256SUMS">下载包 SHA-256</a>
   <a href="{REPO}/tree/v0.7.0/docs/agent-v0.7.0">测试记录</a>
   <a href="{REPO}/blob/v0.7.0/companion/INSTALL.md">接入 Codex</a>
  </div>
  <div class="downloads">''')
    edit('href="checksums-v0.6.10.txt">在线文件 SHA-256</a>',
         f'href="{MANIFEST}">在线文件 SHA-256</a><a href="{ARCHIVE}">v0.6.10 原首页</a>')
    return text


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs = set(), set()

    def handle_starttag(self, tag, attrs):
        row = dict(attrs)
        if "id" in row:
            need(row["id"] not in self.ids, "Duplicate ID " + row["id"])
            self.ids.add(row["id"])
        for key in ("src", "href", "poster"):
            if row.get(key):
                self.refs.add(row[key])


def verify(root):
    page = (root / "index.html").read_text(encoding="utf-8")
    need(page == render(), "Homepage drift")
    links = Links()
    links.feed(page)
    for ref in links.refs:
        url = urlsplit(ref)
        if url.scheme or url.netloc:
            need(url.scheme == "https", "Unexpected external link " + ref)
        elif url.path:
            file = (root / unquote(url.path)).resolve()
            need(file.is_relative_to(root), "Escaping URL " + ref)
            need((file / "index.html" if file.is_dir() else file).is_file(), "Unresolved " + ref)
        else:
            need(unquote(url.fragment) in links.ids, "Unresolved anchor " + ref)
    for asset in ("LightRing-v0.7.0-macOS-arm64-codex.zip", "LightRing-v0.7.0-firmware-agent.zip", "SHA256SUMS"):
        need(DOWNLOAD + "/" + asset in links.refs, "Missing asset " + asset)
    for name in ("companion.js", "companion.css", "quota.png", "companion.png"):
        src = DOC / ("site" if not name.endswith("png") else "") / name
        need(digest(src) == digest(root / PREFIX / name), "Changed preview asset " + name)
    recorded = (root / OLD).read_bytes()
    original = recorded.replace(f"  {ARCHIVE}\n".encode(), b"  index.html\n")
    need(sha256(original).hexdigest() == BASE_DIGEST, "Unexpected base site")
    expected = {row[66:] for row in recorded.decode().splitlines()} | {OLD, "index.html"}
    expected.update(f"{PREFIX}/{name}" for name in ("companion.js", "companion.css", "quota.png", "companion.png"))
    rows = (root / MANIFEST).read_text().splitlines()
    need(len(rows) == len(expected) and {row[66:] for row in rows} == expected, "Incomplete manifest")
    for row in [*recorded.decode().splitlines(), *rows]:
        sha, rel = row.split("  ", 1)
        file = root / rel
        need(file.resolve() == file and digest(file) == sha, "Checksum mismatch for " + rel)
    print(f"PASS · {len(rows)} site files, {len(links.refs)} distinct references, {len(links.ids)} IDs")


def build(base, out):
    manifest = (base / OLD).read_bytes()
    need(sha256(manifest).hexdigest() == BASE_DIGEST, "Expected the original v0.6.10 site manifest")
    out.mkdir(parents=True, exist_ok=False)
    for line in manifest.decode().splitlines():
        sha, name = line.split("  ", 1)
        src = base / name
        need(src.resolve() == src and digest(src) == sha, "Changed base input " + name)
        dest = out / (ARCHIVE if name == "index.html" else name)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, dest)
    need((out / ARCHIVE).read_bytes() == TEMPLATE.read_bytes(), "Template / published site mismatch")
    (out / OLD).write_bytes(manifest.replace(b"  index.html\n", f"  {ARCHIVE}\n".encode()))
    (out / PREFIX).mkdir(parents=True)
    for src in (DOC / "site/companion.css", DOC / "site/companion.js", DOC / "companion.png", DOC / "quota.png"):
        shutil.copyfile(src, out / PREFIX / src.name)
    (out / "index.html").write_text(render(), encoding="utf-8")
    files = sorted(p for p in out.rglob("*") if p.is_file())
    (out / MANIFEST).write_text("".join(f"{digest(p)}  {p.relative_to(out).as_posix()}\n" for p in files))
    (out / ".nojekyll").touch()
    verify(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--base", type=Path, help="Build into a fresh directory. Omit to verify an existing site.")
    args = parser.parse_args()
    if args.base:
        build(args.base.resolve(), args.destination.resolve())
    else:
        verify(args.destination.resolve())
