"""Original front-view placement diagram and dimensioned 1:1 cut reference."""

from math import cos, sin, radians


def diagram(out, *, points, pads, fpc, port, joint, profile, angle, metrics):
    # Fixed white background works on GitHub's light and dark themes.
    ink, muted, teal, orange, pale = "#123348", "#536c7d", "#007e77", "#e67426", "#dbe9eb"
    fragments = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1536 1030" width="1536" height="1030" role="img">',
        "<title>Light Ring RF1 装配定位图，灯面俯视和右侧剖面</title>",
        '<style>text{font-family:"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif}line,polyline{stroke-linejoin:round;stroke-linecap:round}</style>',
    ]
    add = fragments.append

    def label(x, y, s, size=19, color=ink, bold=450, align="start"):
        add(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{bold}" text-anchor="{align}">{s}</text>'
        )

    def box(x, y, w, h, fill, edge="none", radius=0):
        add(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{radius}" fill="{fill}" stroke="{edge}" stroke-width="1.4"/>'
        )

    def cir(x, y, r, fill, edge="none", sw=1):
        add(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill}" stroke="{edge}" stroke-width="{sw}"/>'
        )

    def path(points, clr=ink, w=2, fill="none"):
        pos = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        add(f'<polyline points="{pos}" stroke="{clr}" stroke-width="{w}" fill="{fill}"/>')

    def view(x, y, *_):
        return (430 + 8.75 * x, 534 - 8.75 * y)

    def top(x, y, w, h, c, edge="none", r=0):
        box(*view(x, y + h), w * 8.75, h * 8.75, c, edge, r)

    def section(x, z):
        return (933 + 39 * (x - 24), 279 - 39 * (z + 1.6))

    box(0, 0, 1536, 1030, "#f0f5f6")
    label(50, 64, "Light Ring    /    RF1 天线组件", 39, ink, 680)
    label(52, 102, "v0.7.0     ·     2.4 GHz    /    50 Ω     ·     亿佰特 TX2400-FPC3-2509", 20, muted)
    label(1482, 67, "装配基准   v0.6.10", 23, teal, 630, "end")
    label(1482, 101, "单位 mm   /   机械试装图   /   未实测射频", 18, muted, 450, "end")
    box(40, 134, 784, 797, "#ffffff", pale, 22)
    box(847, 134, 649, 797, "#ffffff", pale, 22)
    label(65, 176, "A    灯面俯视", 20, ink, 650)
    label(797, 176, "+Y", 19, muted, 600, "end")
    path([(786, 205), (786, 184), (779, 192)], muted)
    path([(786, 184), (793, 192)], muted)
    for r, c, stroke in (
        (42, "#cbdce1", "#aec6cd"),
        (38, "#f7fafb", "#789aaa"),
        (37, "none", "#8faeb3"),
    ):
        cir(*view(0, 0), 8.75 * r, c, stroke, 1.4)
    # Four insulating bridges retained on the stock board.
    for a, b in ((22, 28), (50, 71), (200, 207), (328, 336)):
        path([view(37 * cos(radians(q)), 37 * sin(radians(q))) for q in range(a, b + 1)], "#649e9c", 9)
    for x in (-18.3194, 18.3194):
        for y in (-21.8323, 21.8323):
            cir(*view(x, y), 29, "#d0dfe4", "#a0b9be")
            cir(*view(x, y), 12, "#f6f9fa", "#92aab6")
    top(-27.75, -16.6, 53, 34, "#e5edf2", "#a2b7bf", 8)
    top(-4.47, -38.50, 8.94, 7.50, "#bfced4", muted, 4)
    label(430, 802, "USB-C", 16, muted, 600, "middle")
    label(420, 526, "603450", 31, muted, 640, "middle")
    label(420, 559, "参考电池  53 × 34", 19, muted, 500, "middle")
    label(420, 595, "+X  →", 17, muted, 500, "middle")
    top(-7.7, 19.3, 15.4, 15.4, "#c1d4db", "#718e9c", 5)
    top(-6.9, 23.0, 13.8, 10.9, "#a9c0ca")
    label(456, 285, "U6", 19, ink, 700, "middle")
    for x, y, ref in ((-29.5, 0, "U9"), (31, 0, "U8"), (28.6, 13.4, "C10"), (-9.9, 20.875, "C16")):
        cir(*view(x, y), 8, ink)
        if ref == "U9":
            label(170, 569, ref, 15, muted, 550, "middle")
    top(fpc[0], fpc[1] - 12.5, 9 * cos(radians(angle)), 25, "#b9e2d4", teal, 3)
    top(28, -7, 5, 18, "#88cdb6")
    label(693, 579, "RF1", 18, ink, 700, "middle")
    for x, y, deg in pads:
        px, py = view(x, y)
        add(f'<g transform="rotate({-deg:.2f} {px:.2f} {py:.2f})">')
        box(px - 8.75, py - 21.875, 17.5, 43.75, "#d7b18a", ink, 2)
        add("</g>")
    route = [view(*p) for p in points]
    path(route, "#fff", 12)
    path(route, orange, 7.1)
    label(340, 329, "C16", 14, ink, 640, "middle")
    label(701, 397, "C10", 14, ink, 640, "middle")
    label(702, 522, "U8", 14, ink, 640, "middle")
    for x, y in [(28.6, 13.4), (31, 0)]:
        cir(*view(x, y), 6.5, ink, "#fff", 1)
    for i, (x, y, _) in enumerate(pads, 1):
        px, py = view(x, y)
        cir(px, py, 12, ink, "#fff", 1.4)
        label(px, py + 5, str(i), 14, "white", 600, "middle")
    for p, name in ((port, "U6"), (joint, "RF1")):
        cir(*view(*p), 10, orange, "#fff", 2)
    path([view(*port), (345, 400), (292, 400)], ink, 1.7)
    label(284, 406, "三代插头", 17, ink, 520, "end")
    path([view(*joint), (630, 467), (550, 467)], teal, 1.7)
    label(537, 473, "馈点", 17, teal, 600, "end")
    label(152, 876, "1 – 4   固线", 15, muted, 500, "middle")
    label(718, 876, "主板背面投影", 15, muted, 500, "middle")
    label(883, 181, "B    右侧剖面", 20, ink, 650)
    label(1455, 181, "+Z  ↑     +X  →", 17, muted, 500, "end")
    box(903, 224, 546, 55, "#bed3da", muted, 3)
    label(1170, 259, "PCB    ·    1.60", 18, ink, 610, "middle")
    box(903, 279, 546, 273, "#f7fafb")
    box(903, 552, 546, 32, "#c4d9df")
    box(903, 309, 79, 233, "#e5edf2", "#a2b7bf", 4)
    label(941, 430, "电池", 16, muted, 580, "middle")
    # Overlay U8 and C10 as projection only, at different Y.
    for left, right, z, text in ((27.6, 29.6, -3.05, "C10"), (29.65, 32.5, -3.10, "U8")):
        x, y = section(left, z)
        box(x, 279, 39 * (right - left), y - 279, "#cad9df", muted)
        label(x + (right - left) * 19.5, 315, text, 16, ink, 580, "middle")
    box(*section(25.75, -6.4), 1.60 * 39, 2.2 * 39, "#c4d9df", muted)
    box(*section(28, -8.468), 5 * 39, 0.132 * 39, "#c9b17c")
    path([section(*p) for p in [*profile, profile[0]]], ink, 1.6, "#77bdb4")
    label(1147, 505, "绝缘斜衬", 16, ink, 620, "middle")
    ca, sa = cos(radians(angle)), sin(radians(angle))
    path(
        [
            section(fpc[0] + q * ca + h * sa, fpc[2] - q * sa + h * ca)
            for q, h in [(0, 0), (9, 0), (9, 0.245), (0, 0.245), (0, 0)]
        ],
        teal,
        0.5,
        teal,
    )
    cir(*section(joint[0], joint[2]), 15.8, orange, "white", 2)
    label(1357, 445, f"{angle:.0f}°", 31, teal, 660, "middle")
    label(1357, 476, "FPC 贴面", 17, muted, 530, "middle")
    label(1170, 615, "U8、C10、馈线与止挡沿 Y 轴投影，非同一切片", 16, muted, 500, "middle")
    path([(886, 648), (1457, 648)], pale, 2)
    label(886, 693, "C    首件核对", 20, ink, 650)
    for i, (a, b) in enumerate(
        [
            ("插头轴心 XY", f"{port[0]:+.2f}   /   {port[1]:+.2f}"),
            (
                "同轴线长   /   最小拟合弯曲半径",
                f"{metrics['length_mm']:.2f}   /   {metrics['min_sampled_radius_mm']:.2f}",
            ),
            (
                "FPC 至壳体   /   同轴至器件",
                f"{metrics['near_mm']['radiator/rear']:.2f}   /   {metrics['near_mm']['coax/electronics']:.2f}",
            ),
            ("电池包络向外扩 0.50 后", f"余  {metrics['oversize_battery_min_mm']:.2f}"),
        ]
    ):
        label(888, 742 + 45 * i, a, 19, muted)
        label(1453, 742 + 45 * i, b, 20, ink, 620, "end")
    label(
        50,
        988,
        "按中心键找原点，USB 朝下。先用无电样块试合，确认馈线避开 C10、C16 及电池，严禁强压合盖。",
        20,
        ink,
        500,
    )
    label(1484, 988, "RF1    /    01", 18, teal, 650, "end")
    add("</svg>")
    out.write_text("\n".join(fragments) + "\n")


def template(path, points, pads, profile, fpc, angle):
    """Plain DXF reference. Polylines in assembly XY, saddle profile on the right."""
    parts = []

    def pair(code, value):
        parts.extend([str(code), str(value) if type(value) is str else f"{value:.5f}"])

    pair(0, "SECTION")
    pair(2, "HEADER")
    pair(9, "$ACADVER")
    pair(1, "AC1015")
    pair(9, "$INSUNITS")
    pair(70, "4")
    pair(0, "ENDSEC")
    pair(0, "SECTION")
    pair(2, "ENTITIES")

    def outline(pts, name, closed=True):
        for (x, y), (ex, ey) in zip(pts, pts[1:] + ([pts[0]] if closed else [])):
            pair(0, "LINE")
            pair(8, name)
            pair(10, x)
            pair(20, y)
            pair(11, ex)
            pair(21, ey)

    def rect(x, y, w, h, name, deg=0):
        c = cos(radians(deg))
        s = sin(radians(deg))
        outline(
            [
                (x + c * i - s * j, y + s * i + c * j)
                for i, j in [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
            ],
            name,
        )

    for x, y, r in [(0, 0, 37), *((s * 18.3194, t * 21.8323, 1.1) for s in (-1, 1) for t in (-1, 1))]:
        pair(0, "CIRCLE")
        pair(8, "PCB_GUIDE")
        pair(10, x)
        pair(20, y)
        pair(40, r)
    for x, y, angle_pad in pads:
        rect(x, y, 2.0, 5.0, "TIE_4941", angle_pad)
    outline([p[:2] for p in points], "COAX_XY", False)
    width = 9 * cos(radians(angle))
    rect(fpc[0] + width / 2, fpc[1], width, 25, "FPC_XY")
    rect(30.5, 2, 5, 18, "BOND_9472LE")
    outline([(x + 20, z + 10) for x, z in profile], "PE_PROFILE_XZ")
    rect(52, 18, 10, 10, "CAL_10MM")
    pair(0, "ENDSEC")
    pair(0, "EOF")
    path.write_text("\n".join(parts) + "\n", encoding="ascii")
