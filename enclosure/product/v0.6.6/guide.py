"""Offline reading view of the five release notes. Requires Pandoc for generation only."""

from pathlib import Path
import hashlib
import html
import re
import subprocess
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOCS = {
    "README.md": ("build", "首件组装"),
    "fit.md": ("fit", "公差核查"),
    "viewer/README.md": ("viewer", "三维操作"),
    "procurement/README.md": ("procurement", "五套采购"),
    "optics/README.md": ("optics", "光学仿真"),
}
STYLE = """
html{scroll-padding-top:74px}
body{margin:0;font:16px/1.8 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#172f40;overflow-wrap:anywhere}
a{color:#006b61;text-underline-offset:3px} a:hover{text-decoration-thickness:2px}
header{background:#0d2031;color:white;position:sticky;top:0;z-index:2}
header div,main{max-width:1090px;margin:auto;padding:0 28px}
nav{display:flex;align-items:center;gap:25px;white-space:nowrap;min-height:60px;overflow:auto}
nav a{color:#ddecef;text-decoration:none;font-size:15px}nav a:first-child{color:#6ee5d1;font-weight:bold}
h1,h2,h3{line-height:1.36}h1{font-size:clamp(27px,4vw,40px);margin-top:0}h2{font-size:25px;margin-top:44px}
article{padding:48px 0;border-bottom:1px solid #cfdee3}img{display:block;width:100%;border-radius:10px}
p,ol,ul{margin:15px 0}li{margin:10px 0}ul,ol{padding-left:25px}code{font-size:.9em;background:#eef4f5;padding:2px 5px;border-radius:4px}
pre{padding:14px;background:#f2f6f7;overflow:auto;line-height:1.45}pre code{background:transparent;padding:0}
.scroll{overflow:auto}table{border-collapse:collapse;font-size:15px;width:100%;min-width:620px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #d3dfe4;padding:9px 12px}th{background:#edf4f5}
aside{font-size:14px;color:#536d7e}aside a{display:inline-block;margin-top:16px}
@media(max-width:600px){header div,main{padding:0 17px}nav{gap:20px}article{padding:28px 0}h2{font-size:21px}body{font-size:15px}}
@media print{header{display:none}article{break-before:page;padding:0}article:first-child{break-before:avoid}body{font-size:11pt}h2{break-after:avoid}li,img,tr{break-inside:avoid}.scroll,pre{overflow:visible}pre{white-space:pre-wrap}table{font-size:9pt;min-width:0}a{color:#123c46}img{max-height:155mm;object-fit:contain}}
"""


def stamp():
    return hashlib.sha256(b"".join((HERE / k).read_bytes() for k in DOCS)).hexdigest()


def article(k, part, label):
    path = HERE / k

    def normalize(m):
        title, link = m.groups()
        if link.startswith(("https://", "http://")):
            return m.group(0)
        file = (path.parent / unquote(link.split("#")[0])).resolve()
        if file == HERE / "manual.html":
            return "[" + title + "](#build)"
        if not file.exists():
            raise FileNotFoundError(file)
        if not file.is_relative_to(HERE):
            return title + "（仓库 " + str(file.relative_to(ROOT)) + "）"
        local = file.relative_to(HERE).as_posix()
        goto = "#" + DOCS[local][0] if local in DOCS else local
        if "#" in link and local not in DOCS:
            goto += "#" + link.split("#")[1]
        return "[" + title + "](" + goto + ")"

    source = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)", normalize, path.read_text(encoding="utf8")
    )
    section = subprocess.run(
        [
            "pandoc",
            "--from=gfm",
            "--to=html5",
            "--wrap=none",
            "--no-highlight",
            "--id-prefix=" + part + "-",
        ],
        input=source,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    for key, _ in DOCS.values():
        section = section.replace(f'href="#{part}-{key}"', f'href="#{key}"')
    section = section.replace("<table>", '<div class="scroll"><table>').replace(
        "</table>", "</table></div>"
    )
    section = section.replace("<img ", '<img loading="lazy" ')
    return (
        '<article id="'
        + part
        + '">'
        + section
        + '<aside><a href="#top">回到开头 ↑</a>　·　<a href="'
        + k
        + '">查看原始说明</a></aside></article>'
    )


def generate():
    nav = "".join(
        f'<a href="#{key}">{html.escape(title)}</a>' for key, title in DOCS.values()
    )
    main = "\n".join(article(k, *v) for k, v in DOCS.items())
    return f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="input-sha256" content="{stamp()}">
<title>首件手册 · Light Ring 0.6.6</title>
<style>{STYLE}</style></head>
<body id="top"><header><div><nav><a href="index.html">← LIGHT RING</a>{nav}<a href="measure.html">四孔选配 ↗</a></nav></div></header>
<main>{main}</main></body></html>
"""


if __name__ == "__main__":
    (HERE / "manual.html").write_text(generate(), encoding="utf8")
