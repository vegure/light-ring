"""Build a standalone GitHub Pages tree from the frozen Light Ring viewer."""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote


VERSION = "v0.6.6"
SOURCE = Path(__file__).resolve().parent / VERSION / "preview/assembly.html"
SOURCE_SHA256 = "d4eeeefda1fecbb51ba65d115a7d421a9020656f8c96c461fdae911c82ee53a6"

ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
<rect width="32" height="32" rx="8" fill="#102f40"/>
<g fill="none" stroke-width="3">
<circle cx="16" cy="16" r="11" stroke="#77e2ce"/>
<circle cx="16" cy="16" r="6" stroke="#ffd27a"/>
</g></svg>"""

# Keep navigation inside start(), after the original controls have been bound.
START = """controls();
  function openLinkedView(){
    switch(window.location.hash){
      case "#shell": return select("shell");
      case "#explode": return select("explode");
      case "#assembly": return walkthrough(0);
      case "#disassembly": return walkthrough(steps.findIndex(([key])=>key==="pry"));
      case "#screw": return select("screw",4);
      case "#pad": return select("screw",3);
      default: return select("fit");
    }
  }
  window.addEventListener("hashchange",openLinkedView);
  openLinkedView();"""


def page():
    source = SOURCE.read_bytes()
    if sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Viewer changed. Review the view names and step order before updating the hash.")
    html = source.decode("utf-8")
    head = (
        f'<meta name="description" content="Light Ring {VERSION} 三维装配预览。旋转整机、查看分解图、'
        '逐步装拆，并剖看螺钉和软垫位置。">\n'
        f'<link rel="icon" href="data:image/svg+xml,{quote(ICON, safe="")}">\n</head>'
    )
    for old, new in (
        ("正在读取离线模型…", "正在加载 Light Ring 三维装配模型…"),
        ('controls();select("fit");', START),
        ("</head>", head),
    ):
        if html.count(old) != 1:
            raise ValueError(f"Expected a single viewer marker: {old}")
        html = html.replace(old, new, 1)
    return html.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New or empty deployment directory")
    args = parser.parse_args()
    site = args.output
    if site.exists() and (not site.is_dir() or any(site.iterdir())):
        parser.error("Choose a new or empty deployment directory")
    data = page()
    (site / VERSION).mkdir(parents=True)
    (site / ".nojekyll").touch()
    for path in (site / "index.html", site / VERSION / "index.html"):
        path.write_bytes(data)
        print(sha256(data).hexdigest(), path)


if __name__ == "__main__":
    main()
