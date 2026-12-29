"""Plot release layers and placement coordinates, and measure legend clearances.

Run with the dependencies in video/v0.6.10/board_maps.py. The geometry here
comes from the manufacturing ZIP. The rendering is an illustration of the
unpopulated board. Distances are measured on polygons before rasterization.
"""

from pathlib import Path
import argparse
import csv
import re
import sys
import tempfile
from zipfile import Path as ZipPath, ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import shapely as sh

ROOT = Path(__file__).resolve().parents[3]
VERSION = (ROOT / "VERSION").read_text().strip()
sys.path.insert(0, str(ROOT / "video" / VERSION))
import board_maps as bm  # noqa: E402

FAB = ROOT / "hardware/lceda"
VERIFY = FAB / "verification"
GERBER = FAB / "release" / f"LightRing-{VERSION}-Gerber.zip"


def merged(parts):
    return sh.union_all([x for group in parts.values() for x in group])


def legend(out):
    """Compare stroked shapes with the edge of openings and the drill tool."""
    notes = [
        f"Light Ring {VERSION} | distances in mm, nominal CAM polygons",
        "Drills include tool radius. Text height measured on cap centre lines.",
        "A distance of zero indicates contact. No printer or drill tolerance applied.",
    ]
    with ZipFile(GERBER) as z:
        plated, bare = (
            bm.holes(ZipPath(z, f"Drill_{t}_Through.DRL")) for t in ("PTH", "NPTH")
        )
        vias = [(p, d) for p, d in plated if p.length == 0]
        other = bare + [(p, d) for p, d in plated if p.length > 0]
        bm.require((len(vias), len(other)) == (643, 11), "drill counts")
        for face in ("Top", "Bottom"):
            silk = ZipPath(z, f"Gerber_{face}SilkscreenLayer.G{face[0]}O").read_text()
            area = merged(bm.read_layer(bm.Silk(silk)))
            mask = merged(
                bm.read_layer(ZipPath(z, f"Gerber_{face}SolderMaskLayer.G{face[0]}S"))
            )
            raw = silk.split("G04 Text End*", 1)[0]
            text_parts = bm.read_layer(bm.Silk(raw))
            text = merged(text_parts)
            sizes = dict(re.findall(r"%ADD(\d+)C,([0-9.]+)\*%", silk))

            def widths(s):
                return sorted(
                    set(float(sizes[x]) for x in re.findall(r"G54D(\d+)\*", s))
                )

            bm.require(widths(raw) == [0.15], "unexpected legend text tool")
            xy = sh.get_coordinates(area) - bm.ORIGIN

            def gap(ink, tools):
                curves, diameters = zip(*tools)
                return float((sh.distance(ink, curves) - np.array(diameters) / 2).min())

            gaps = {
                "outline": 37 - np.linalg.norm(xy, axis=1).max(),
                "solder mask opening": area.distance(mask),
                "NPTH and plated slots": gap(area, other),
                "text to via": gap(text, vias),
                "all legend to via": gap(area, vias),
            }
            notes.extend(
                (
                    "",
                    face,
                    f"text segments {sum(map(len, text_parts.values()))}",
                    f"text width {widths(raw)[0]:.4f}, minimum line {min(widths(silk)):.4f}",
                )
            )
            notes.extend(f"{k} gap {v:.6f}" for k, v in gaps.items())
            bm.require(min(gaps.values()) >= 0.15, (face, gaps))
            if face == "Bottom":
                box = sh.box(91, -92, 109, -90)
                stamp = box.intersection(text)
                x0, y0, x1, y1 = stamp.bounds
                height = y1 - y0 - widths(raw)[0]
                bm.require(
                    not stamp.touches(box) and abs(height - 1.08204) < 0.0001,
                    stamp.bounds,
                )
                notes.append(
                    f"LIGHT RING {VERSION} | text height {height:.5f}, "
                    f"ink bounds ({x0:.5f},{y0:.5f}) to ({x1:.5f},{y1:.5f})"
                )
                notes.append(
                    f"version to mask {stamp.distance(mask):.6f}, "
                    f"version to via {gap(stamp, vias):.6f}"
                )
    (out / "silkscreen.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return bare


def board_image(maps, side):
    # Channels are independent fields, not associated-alpha colour.
    fields = Image.open(maps / ("board_" + side + ".png"))
    n = bm.SIZE
    bm.require(fields.size == (n, n) and fields.mode == "RGBA", "map format")
    copper, silk, window, drill = fields.split()
    image = Image.new("RGB", fields.size, "#0c4844")
    image.paste("#11594e", mask=copper)
    image.paste("#efb55a", mask=window)
    image.paste("#f8fefa", mask=silk)
    axis = np.arange(n) + 0.5 - n / 2
    edge = np.clip(n / 2 + 0.5 - np.hypot(axis[:, None], axis), 0, 1)
    image.putalpha(
        Image.fromarray(np.rint(edge * (255 - np.asarray(drill))).astype("uint8"))
    )
    return (
        image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if side == "bottom" else image
    )


def plot(out, maps, bare, font):
    with (VERIFY / "placements.csv").open(encoding="utf-8-sig") as fp:
        parts = {i["Reference"]: i for i in csv.DictReader(fp)}
    bm.require(len(parts) == 250, "CPL cardinality")
    w, h = 2240, 1024
    dia, cy = 710, 517
    canvas = Image.new("RGB", (w, h), "#0f2636")
    draw = ImageDraw.Draw(canvas)
    white, soft, teal, amber, sky = (
        "#f8fbff",
        "#bad1dc",
        "#80e6d6",
        "#ffce7b",
        "#8dccff",
    )

    def label(x, y, content, size, color, anchor="lm", thick=0):
        face = ImageFont.truetype(str(font), size)
        draw.text(
            (x, y), content, font=face, fill=color, anchor=anchor, stroke_width=thick
        )

    def rule(points):
        draw.line(points, fill="#365165", width=2)

    rule([(56, 123), (w - 56, 123)])
    rule([(56, 908), (w - 56, 908)])
    rule([(1120, 164), (1120, 868)])
    label(56, 66, "灯面", 45, teal, thick=1)
    label(207, 71, "153 个贴装位", 31, soft)
    label(1176, 66, "背面", 45, amber, thick=1)
    label(1327, 71, "97 个贴装位", 31, soft)
    label(w - 56, 71, "LIGHT RING   /   " + VERSION, 30, white, "rm")
    label(56, 960, "Ø74 mm    /    四层 FR-4    /    1.6 mm", 29, soft)
    label(
        w - 56,
        960,
        "由 Gerber 和贴片坐标绘制，未装元件。两面均以 USB-C 朝下。",
        29,
        soft,
        "rm",
    )

    for side, cx in [("top", 696), ("bottom", 1544)]:
        board = board_image(maps, side)
        sheet = Image.new("RGB", (3200, 3200), "#fafafa")
        sheet.paste(board, (64, 64), board)
        sheet.resize((2400, 2400), Image.Resampling.LANCZOS).save(out / (side + ".png"))
        icon = board.resize((dia, dia), Image.Resampling.LANCZOS)
        canvas.paste(icon, (cx - dia // 2, cy - dia // 2), icon)
        front = side == "top"

        def callout(ref, y, name, desc, color, is_hole=False):
            comp = parts[ref]
            bm.require(comp["Side"].lower() == ("bottom" if is_hole else side), ref)
            xy = np.array([float(comp["X_mm"]), float(comp["Y_mm"])])
            if is_hole:
                point, _ = min(bare, key=lambda p: p[0].distance(sh.Point(xy)))
                bm.require(point.distance(sh.Point(xy)) < 2, "microphone port")
                xy = np.array([point.x, point.y])
            dx, dy = (xy - bm.ORIGIN) * dia / 74
            x, yy = round(cx + (dx if front else -dx)), round(cy - dy)
            tx, a, elbow = (274, "rm", 345) if front else (1934, "lm", 1880)
            pts = [(tx + (24 if front else -24), y), (elbow, y), (x, yy)]
            if ref == "U8":
                pts.insert(2, (x + 135, 374))
            if ref == "U6":
                pts.insert(2, (x + 96, 179))
            if ref == "U15":
                pts.insert(2, (x + 75, y))
            draw.line(pts, "#082332", width=7, joint="curve")
            draw.line(pts, color, width=3, joint="curve")
            draw.ellipse(
                (x - 8, yy - 8, x + 8, yy + 8), color, outline="#102737", width=3
            )
            label(tx, y - 23, name, 32, color, a, 1)
            label(tx, y + 24, desc, 27, soft, a)

        if front:
            callout("D115", 245, "外圈", "36 颗", teal)
            callout("D146", 376, "中圈", "24 颗", teal)
            callout("SW1", 517, "SW1", "中心按键", white)
            callout("D172", 647, "内圈", "16 颗", teal)
            callout("U7", 815, "导音孔", "通往背面 U7", sky, True)
        else:
            callout("U6", 185, "U6", "ESP32-S3", amber)
            callout("U8", 290, "U8", "六轴惯性传感器", amber)
            callout("U9", 466, "U9", "磁力计 · WLP", amber)
            callout("U15", 630, "U15", "板载功放", amber)
            callout("U7", 815, "U7", "底进音麦克风", sky)
    canvas.save(out / "pcb.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument(
        "--font",
        type=Path,
        default="/System/Library/Fonts/STHeiti Medium.ttc",
        help="font with Chinese glyphs",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    bare = legend(args.out)
    with tempfile.TemporaryDirectory() as d:
        bm.bake(Path(d), ROOT / "assembly-mesh/scene/scene.json")
        plot(args.out, Path(d), bare, args.font)


if __name__ == "__main__":
    main()
