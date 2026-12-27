"""Storyboard poses. Cameras and annotations are calculated from world space."""

from math import atan2, pi, sin, cos
from PIL import ImageDraw
from gfx import MINT, ICE, SUB, GOLD, CYAN, PACK, TOOL, radial, txt, smooth, mix
from assembly import (
    FLOAT,
    LIMIT,
    TRAVEL,
    PICKS,
    TABS,
    FOAM,
    SOUND,
    FASTENER,
    LOCK_ORDER,
    PAD_ORDER,
    bolt_pose,
    CUTS,
    base,
    lower,
    top,
    complete,
    locked,
    tools,
    screw,
    explode,
    stagger,
    lid,
    opening,
    deflect,
)
from overlay import Notes, RED, LAV, BLUE, plaque, pointer, logo
from script import SHOTS


def hero(s, poster=False):
    s.reset()
    explode(s)
    s.cam(-67, 18.5, 8.55, (0, 0, 6), (1305, 538))
    image = s.image()
    d = ImageDraw.Draw(image)
    logo(d, 83, 218, 1.25)
    txt(d, (73, 371), "装配与拆盖", 111, ICE, "bold")
    d.line((85, 493, 199, 493), MINT, 8)
    txt(d, (82, 596), "四孔托具   /   对角锁紧", 45, ICE, "bold")
    txt(d, (82, 674), "隔光架与软垫   /   三点暗扣", 40, SUB)
    txt(d, (85, 842), "PCB    v0.6.2", 31, MINT, "caps")
    d.line((331, 823, 331, 863), "#476374", 2)
    txt(d, (367, 843), "普通通风版", 29, SUB)
    return image


def frame(s, idx, t):
    s.reset()
    sh = SHOTS[idx]
    k = sh.key
    f = min(t / sh.sec, 1.0)
    u = smooth(f)
    h = s.holes
    a = s.data["lock"]
    mx, my = s.data["mic"]
    pads = a["foam_centers_mm"]
    n = Notes(s, idx, t)
    pin = n.pin

    def section(name, rr, zz, scale, el=1.4):
        theta = CUTS[name][0]
        s.cuts = name
        s.cam(theta - 90, el, scale, radial(theta, rr, zz), (1210, 461))
        n.map("section", name)

    def fall(height, start=0.07, end=0.83):
        return height * (1 - smooth(f, start, end))

    def arrowz(x, y, z, w, col=GOLD):
        n.arrow((x, y, z), (x, y, w), col)

    def arrowxy(p, q, col=GOLD):
        n.draw(pointer, p, q, col)

    def bpoint(r, z):
        return radial(FASTENER, r, z)

    def padpoint(r, z):
        return radial(FOAM, r, z)

    def hp(r, z):
        return radial(TABS[0], r, z)

    def wp(r, z):
        return radial(PICKS[0], r, z)

    def scale_read(label, mm, c=GOLD):
        n.metric(label, f"{max(mm, 0.0):.2f} mm", c)

    if k == "start":
        # Presentation only. No tools, adhesive or feet yet.
        explode(s, 0.05 + 0.95 * smooth(t, 0.45, 4.7))
        s.cam(-98 + 30 * u, 28 - 9 * u, 9.98 - 2.24 * u, (0, 0, 1 + 5 * u), (1220, 478))
        n.note("装配前先断电", "样块试装 · 分层间距示意")
        if t > 3.55:
            pin((31.0, 0, 3.8 + 38 * (0.05 + 0.95 * smooth(t, 0.45, 4.7))), "上盖", 1847, 152, CYAN)
            pin((-27.0, 0, 1.8 + 10 * (0.05 + 0.95 * smooth(t, 0.45, 4.7))), "隔光下架", 581, 319, MINT)
            pin((33.0, 0, 0), "PCB", 1847, 532, MINT)
            pin((-32.0, -22, -9.0 - 23 * (0.05 + 0.95 * smooth(t, 0.45, 4.7))), "底座", 581, 805, LAV)
    elif k == "face":
        s.add(s.board)
        s.cam(-102 + 12 * u, 61 + 29 * u, 11.0, (0, 0, 0), (1200, 464))
        n.map("holes", ("从灯面看", "USB-C 朝下"))
        if f < 0.5:
            pin((0, -38.0, -2.7), "USB-C", 1842, 824, CYAN)
            pin((0, 0, 1.5), "中央开关", 578, 312, GOLD)
        else:
            for i, q in enumerate(LOCK_ORDER):
                x, y = h[q]
                n.ring((x, y, 0), 21)
                n.count((x + (-4.1 if x < 0 else 4.1), y, 0.1), i + 1)
            n.ring((mx, my, 0), 14, CYAN)
            pin((mx, my, 0), "麦克风声孔", 574, 780, CYAN)
    elif k == "back":
        s.add(s.board)
        s.cam(-90, 90 - 163 * smooth(t, 0.15, 3.36), 11, (0, 0, -1), (1200, 475))
        n.note("板背检查", "RT2 与电芯探头分开确认", CYAN)
        if t > 2.85:
            pin((10, -23.8, -3.85), "RT2", 1843, 228, RED)
            pin((-13.0, -26.0, -4.1), "探头引线", 576, 195, GOLD)
            pin((0.0, 26.0, -4.9), "主控模组", 579, 763, CYAN)
    elif k == "nuts":
        s.add("rear")
        s.cam(-92 + 2 * u, -148 + 24 * u, 11.3, (0, 0, -8), (1205, 468))
        n.note("从外底放入", "不贴封贴，不装脚垫", GOLD)
        for i, q in enumerate(LOCK_ORDER):
            dz = -14 * (1 - stagger(smooth(f, 0.05, 0.78), i))
            s.add("nuts", dz, quadrant=q)
            x, y = h[q]
            if dz < -7:
                arrowz(x + 3, y, -9 + dz, -11, GOLD)
            if f > 0.76:
                n.ring((x, y, -11.0), 33, GOLD)
        if f < 0.6:
            pin((*h[1], -9.5 - 14 * (1 - stagger(smooth(f, 0.05, 0.78), 2))), "黄铜螺母", 578, 725, GOLD)
            pin((*h[2], -12), "六角窝", 1854, 340, CYAN)
    elif k == "tool":
        s.add("cradle")
        s.cam(-74 - 16 * u, 57 - 32 * u, 14.3 + 1.3 * u, (0, 0, -12), (1207, 476))
        n.note("只在装配时使用", "中孔直径 3.00 mm", LAV)
        pin((0, -31.1, -12.1), "定位缺口", 586, 859, LAV)
        pin((*h[0], -10.0), "中空六角凸台", 1857, 150, LAV)
        if t > 2.8:
            for x, y in h.values():
                n.ring((x, y, -9.9), 39, GOLD)
    elif k == "fit":
        base(s, False, 0.0)
        dz = -fall(14, 0.19, 0.81)
        s.add("cradle", dz)
        s.cam(-90, -145 + 7 * u, 11.4, (0, 0, -10 + dz * 0.44), (1210, 463))
        n.note("四个凸台朝向螺母", "缺口和充电口在同侧", LAV)
        pin((0, -31.2, -14 + dz), "托具缺口", 586, 138, LAV)
        pin((0, -39.85, -11.5), "USB-C 侧", 1855, 94, CYAN)
        if f < 0.58:
            for x in (-35, 35):
                arrowz(x, 0, -13 + dz, -12, LAV)
        else:
            pin((26, 12, -14 + dz), "托具平贴外底", 1856, 685, LAV)
    elif k == "collar":
        base(s, False, 0)
        dz = -fall(3.28, 0.06, 0.65)
        s.add("cradle", dz)
        s.cuts = "bolt"
        s.cam(FASTENER - 90, 0, 87, bpoint(28.50, -11.02 + dz * 0.36), (1212, 460), roll=180)
        n.map("section", "bolt")
        pin(bpoint(30.2, -8.65), "六角螺母", 580, 766, GOLD)
        pin(bpoint(30.26, -10.43 + dz), "托圈薄边", 581, 337, LAV)
        pin(bpoint(28.50, -12.67 + dz), "螺尾通道", 1857, 174, CYAN)
        if t > 3.26:
            n.dim(bpoint(26.64, -9.50), bpoint(26.64, -9.90), 1511, "0.40 mm", GOLD)
        else:
            arrowxy((1651, 280), (1651, 437), LAV)
    elif k == "turn":
        turn = smooth(t, 0.48, 5.47)
        base(s, True, -FLOAT * smooth(turn, 0.235, 0.318))
        s.cam(-90, -138 - 182 * turn, 10.13, (0, 0, -6.3), (1209, 469))
        n.metric("两件保持贴合", f"已翻转  {round(180 * turn)}°", LAV)
        if t < 2.26:
            pin((-20, 20, -14), "托具", 582, 705, LAV)
        if t > 4.14:
            pin((0, -38.2, -3.5), "USB-C 侧", 1850, 794, CYAN)
    elif k == "float":
        gap = FLOAT * smooth(t, 0.72, 3.05)
        base(s, True, -gap)
        section("bolt", 28.5, -10.12, 99, 1.0)
        pin(bpoint(30.15, -8.61 - gap), "螺母", 1856, 234, GOLD)
        pin(bpoint(26.76, -10.66), "中空凸台", 578, 652, LAV)
        pin(bpoint(29.94, -7.88), "窝内承面", 576, 174, CYAN)
        scale_read("螺母下移", gap, LAV)
        if t >= 3.05:
            n.dim(bpoint(30.2, -7.90), bpoint(30.2, -7.90 - gap), 1551, "0.40 mm", GOLD, 38)
    elif k == "dummy":
        base(s)
        dz = fall(14, 0.08, 0.72)
        s.add(PACK, dz)
        s.cam(-97 + 7 * u, 31 + 14 * u, 12.55, (0, 0, -5 + dz * 0.45), (1222, 472))
        n.note("样块代替带电电芯", "先看包络，再查线束")
        pin((24.0, -2.0, -2.1 + dz), "保护板端", 1858, 265, GOLD)
        pin((-6.9, -18.45, -5.5 + dz), "电芯探头", 587, 764, RED)
    elif k == "board":
        base(s)
        s.add(PACK)
        dz = fall(20, 0.07, 0.79)
        s.add(s.board, dz)
        s.cam(-104 + 14 * u, 20 + 22 * u, 12.7, (0, 0, -4 + 0.48 * dz), (1211, 463))
        n.note("托具保持在底面", "主板与底座平行", LAV)
        pin((0.0, -38.45, -3.0 + dz), "USB-C", 1856, 757, CYAN)
        if f < 0.55:
            for x in (-39, 39):
                arrowz(x, 0, dz + 0.1, 0.1)
        else:
            for x, y in h.values():
                n.ring((x, y, dz), 19)
    elif k == "wash":
        base(s)
        s.add(PACK)
        s.add(s.board)
        s.cam(-104 + 14 * u, 31 + 26 * u, 11.57, (0, 0, 0.4), (1210, 463))
        n.metric("硬垫厚度", "0.50 mm", CYAN)
        for i, q in enumerate(LOCK_ORDER):
            dz = 13 * (1 - stagger(smooth(f, 0.08, 0.89), i))
            s.add("spacers", dz, quadrant=q)
            x, y = h[q]
            if dz > 4.5:
                arrowz(x + 3.4, y, dz, 0.1, CYAN)
            if f > 0.76:
                n.ring((x, y, 0.5 + dz), 38, CYAN)
            if q == 1:
                pin((x - 2, y, dz + 0.45), "硬垫在板上", 578, 245, CYAN)
    elif k == "lower":
        base(s)
        s.add(PACK)
        s.add(s.board)
        s.add("spacers")
        dz = fall(17, 0.15, 0.75)
        s.add("baffle", dz)
        s.cam(-103 + 13 * u, 27 + 47 * u, 10.8, (0, 0, -2 + dz * 0.48), (1207, 464))
        n.note("防止转错半圈", "看左下声管座", MINT)
        pin((mx + 0.20, my - 2.565, 2.45 + dz), "声管座", 577, 739, CYAN)
        if f > 0.56:
            pin((h[0][0] + 1.62, h[0][1] - 0.62, 1.3 + dz), "固定小耳", 1858, 241, MINT)
        if dz > 7:
            for q in (1, 2):
                x, y = h[q]
                arrowz(x + 3.2, y, dz + 1, 0.7)
        if f > 0.77:
            n.ring((mx, my, 5.54), 38, CYAN)
    elif k == "bore":
        lower(s)
        s.add("cradle")
        s.add("nuts", -FLOAT)
        s.cam(-90, 90, 77 + 55 * u, (mx, my, 0), (1222, 469))
        n.map("section", "sound")
        pin((mx, my, 0.0), "板孔 0.50 mm", 1851, 369, CYAN)
        pin((mx - 2.12, my, 3.3), "声管座", 578, 651, MINT)
        n.ring((mx, my, 0.0), 0.25 * s.scale + 8, CYAN)
    elif k == "insert":
        lower(s)
        s.add("cradle")
        s.cam(-99 + 9 * u, 29 + 20 * u, 12.5, (0, 0, 5.5 - 6.2 * u), (1203, 468))
        n.note("原长安装", "上环暂时不装", GOLD)
        for i, q in enumerate(LOCK_ORDER):
            dz = 16.6 * (1 - stagger(smooth(f, 0.08, 0.85), i))
            elev, _ = screw(s, q, 0, dz)
            x, y = h[q]
            if dz > 10.4:
                arrowz(x + 2.8, y, 1 + elev - 8, 1.3, GOLD)
            if q == 2:
                pin((x, y, 2.95 + elev), "M2 × 12", 1859, 408, GOLD)
    elif k == "bit":
        lower(s)
        s.add("cradle")
        x, y = h[0]
        tool = fall(4.9, 0.10, 0.52)
        for q in LOCK_ORDER:
            screw(s, q, 0, tool=tool if q == 0 else None)
        s.cam(18 - 14 * u, 36 + 16 * u, 57 + 13 * u, (x, y, 5.1 + tool * 0.4), (1190, 506))
        pin((x + 1.82, y, 8.1 + tool), "细直杆", 1847, 182, CYAN)
        pin((x + 1.57, y + 0.25, 4.35), "半圆头", 577, 413, GOLD)
        pin((x + 2.32, y + 2.12, 3.24), "隔光壁", 1840, 783, MINT)
        n.note("按实物内六角试配", "不使用球头或粗套筒", GOLD)
    elif k in {"thread", "cross"}:
        lower(s)
        s.add("cradle")
        first = k == "thread"
        # A complete turn of contact on all four, then two alternating
        # passes, each of three turns. The final turn is nut draw-up.
        span = 4 if first else 8
        beat = min(span - 1.0e-8, t / sh.sec * span)
        index = int(beat)
        roundno, index0 = divmod(index, 4)
        frac = beat - index
        before, count = (0.0, 1.0) if first else (1.0 + 3 * roundno, 3.0)
        phase = smooth(frac, 0.224, 0.776)
        for j, q in enumerate(LOCK_ORDER):
            spin = 1.0 if j < index0 else (phase if j == index0 else 0.0)
            screw(s, q, before + count * spin)
        # Reposition ONE driver after it clears the head. The tip travels
        # at Z=12.45, above all PCB/holder parts for each diagonal move.
        x, y = h[LOCK_ORDER[index0]]
        angle = atan2(y, x) - 2 * pi * count * phase
        z = bolt_pose(before + count * phase)[0]
        shift = -1 if frac < 0.118 else 1 if frac > 0.882 else 0
        if shift and 0 <= index + shift < span:
            nx, ny = h[LOCK_ORDER[(index0 + shift) % 4]]
            mix_step = smooth((frac if shift < 0 else 1.0 - frac), 0.118, -0.118)
            delta = atan2(ny, nx) - atan2(y, x)
            angle += delta * mix_step
            x, y = mix(x, nx, mix_step), mix(y, ny, mix_step)
        climb = 1.0 - smooth(frac, 0.118, 0.22) + smooth(frac, 0.78, 0.882)
        s.add(TOOL, mix(z, 10.0, climb), x, y, rotate=angle)
        s.cam(-90, 60 if first else 63, 12.07, (0, 0, 2.0), (1212, 474))
        for j, q in enumerate(LOCK_ORDER):
            x, y = h[q]
            n.count((x + (-6 if x < 0 else 6), y, 2.0), j + 1, j == index0)
            if j == index0:
                n.ring((x, y, 2.95 + z), 42, GOLD)
                if 0.224 < frac < 0.776:
                    xx, yy = s.project((x, y, 2.95 + z))
                    theta = 2 * pi * count * phase
                    pts = [
                        (xx + 42 * cos(theta - 0.5 + j * 0.1), yy + 42 * sin(theta - 0.5 + j * 0.1))
                        for j in range(6)
                    ]
                    n.draw(pointer, pts[-4], pts[-1], ICE)
        n.map(
            "holes",
            (
                "手动起牙" if first else ("第一轮" if roundno == 0 else "第二轮"),
                "当前  " + ("右上", "左下", "左上", "右下")[index0],
            ),
            index0,
        )
    elif k == "seat":
        lower(s)
        s.add("cradle")
        for q in LOCK_ORDER[:3]:
            screw(s, q, 7.0)
        # Show the last 0.4 mm separately; hold the hex socket in the
        # section plane. Thread forms, rotation and the driver are hidden.
        turns = 6 * smooth(t, 0.32, 2.79) + smooth(t, 2.9, 4.76)
        dz, drop = screw(s, 2, turns, sliced=True)
        section("bolt", 28.5, -4.12 + dz * 0.4, 42.35 - 1.2 * dz)
        pin(bpoint(29.93, 2.13 + dz), "螺钉头", 1857, 103, GOLD)
        pin(bpoint(26.82, 0.89), "小耳", 584, 160, MINT)
        pin(bpoint(26.76, 0.24), "绝缘硬垫", 582, 295, CYAN)
        pin(bpoint(30.23, -8.7 + drop), "螺母", 1853, 619, GOLD)
        pin(bpoint(26.6, -11.45), "托具", 582, 791, LAV)
        scale_read("螺母回升", 0.4 + drop, GOLD)
        if t > 4.84:
            pin(bpoint(28.5, -10.7), "螺尾", 1853, 813, CYAN)
    elif k == "pull":
        locked(s, False)
        dz = -17.0 * smooth(t, 3.04, 5.64)
        s.add("cradle", dz)
        s.cam(-90, -320 + 179 * smooth(t, 0.12, 2.94), 10.62, (0, 0, -5.9 + dz * 0.48), (1215, 475))
        if t > 2.8:
            pin((28, 6.9, -14 + dz), "轴向撤托", 1855, 324, LAV)
            if t < 5.2:
                for x in (-35, 35):
                    arrowz(x, 0, -12.8 + dz, -20.5 + dz, LAV)
        n.note("四处已锁紧", "撤托后再检查封底", LAV)
    elif k == "tail":
        locked(s, False)
        section("bolt", 28.5, -10.2, 104 + 10 * u, 0.24)
        pin(bpoint(26.83, -9.48), "螺母外端", 582, 168, GOLD)
        pin(bpoint(28.5, -10.69), "螺尾", 584, 799, GOLD)
        # The dashed datum is the inner face of a film that is NOT installed yet.
        v = s.project(bpoint(28.5, -12))[1]
        for x0 in range(940, 1484, 33):
            n.draw(lambda d, x0, y: d.line((x0, y, x0 + 19, y), CYAN, 3), x0, v)
        n.dim(bpoint(29.39, -9.5), bpoint(29.39, -10.7), 1534, "1.20 mm", GOLD)
        n.dim(bpoint(29.39, -10.7), bpoint(29.39, -12), 1534, "1.30 mm", CYAN)
        n.draw(plaque, (1210, v + 58), "外底贴合平面", CYAN)
    elif k == "film":
        locked(s, False)
        s.cam(-90, -142 + 23 * u, 11.25, (0, 0, -8.3), (1209, 463))
        for j, q in enumerate(LOCK_ORDER):
            dz = -10 * (1 - stagger(smooth(t, 0.15, 2.85), j, 0.10))
            s.add("retainers", dz, quadrant=q)
            if q == 3 and t < 3:
                pin((*h[q], -12.15 + dz), "防掉贴", 578, 241, BLUE)
        if t >= 3:
            for i, (x, y) in enumerate(s.data["feet"]):
                dz = -8 * (1 - stagger(smooth(t, 3.1, 5.63), i, 0.10))
                s.add(f"foot_{i + 1}", dz)
                if i == 3:
                    pin((x, y, -14.5 + dz), "脚垫", 1849, 372, CYAN)
        n.note("托具已取下", "平贴四片，检查四脚", BLUE)
    elif k == "dry":
        locked(s)
        lid(s, 0)
        s.add("upper")
        section("foam", 28.5, 3.64, 131 + 22 * u, 0.45)
        pin(padpoint(27.1, 4.28), "上环底面", 588, 240, GOLD)
        pin(padpoint(27.1, 2.83), "下架平座", 588, 650, MINT)
        n.dim(padpoint(29.77, 3.0), padpoint(29.77, 3.84), 1589, "0.84 mm", BLUE)
        n.metric("标称闭合空隙", "0.84 mm", BLUE)
    elif k == "foam":
        s.add("upper")
        s.pad_scale = 1 / 0.84
        s.cam(-100 + 10 * u, -151 + 32 * u, 14.8, (0, 0, 2.0), (1204, 467))
        n.map("pads")
        for j, q in enumerate(PAD_ORDER):
            dz = -12 * (1 - stagger(smooth(t, 0.65, 6.7), j, 0.14))
            s.add("cushions", dz, quadrant=q)
            x, y = pads[j]
            if dz < -4.0:
                arrowz(x + 2.2, y, 2.5 + dz, 3.8, BLUE)
            if f > 0.74:
                n.ring((x, y, 2.84 + dz), 33, BLUE)
            if q == 0:
                pin((x, y, 2.84 + dz), "软垫 · 胶面向环", 1854, 290, BLUE)
        if f > 0.48:
            n.draw(plaque, (1208, 474), "单片反力筛选上限 14.1 mN", BLUE)
    elif k == "stack":
        # First finish the flip in isolation. Only then bring in the fixed base.
        if t < 2.65:
            top(s, TRAVEL, 0, False)
            s.cam(-90, -119 - 211 * smooth(t, 0.02, 2.64), 13.5, (0, 0, 4.5), (1210, 468))
            n.note("扶稳上环翻面", "软垫留在上环底面", BLUE)
        else:
            locked(s)
            dz = 14 * (1 - smooth(t, 3.4, 7.16))
            top(s, TRAVEL, dz, False)
            s.cam(-90, 30 + 14 * smooth(t, 3, 8), 12.4, (0, 0, -1.7 + dz * 0.54), (1208, 475))
            if dz > 4.2:
                for i in (0, 2, 3):
                    x, y = pads[i]
                    arrowz(x, y, 2.65 + dz, 3.2, BLUE)
            pin(radial(FOAM, 28.5, 4.43 + dz + 0.16), "上隔光环", 1854, 208, GOLD)
            pin((mx + 0.20, my - 2.565, 2.85), "导音位置", 587, 745, CYAN)
            n.map("pads")
    elif k == "tube":
        locked(s)
        top(s, TRAVEL, 0, False)
        dz = fall(10, 0.09, 0.64)
        s.add("tube", dz)
        if t < 4.4:
            s.cam(-79, 36 + 11 * u, 39 + 6.5 * u, (mx, my, 4.8 + dz * 0.44), (1208, 473))
            pin((mx + 1.21, my, 4.9 + dz), "导音管", 1856, 225, CYAN)
            pin((mx + 0.20, my - 2.565, 1.75), "声管座", 582, 639, MINT)
            n.map("section", "sound")
        else:
            section("sound", 28.5, 3, 95, 0.35)
            pin((mx, my, 0), "板上声孔", 575, 779, CYAN)
            pin(radial(SOUND, 29.6, 5.73), "上端密封面", 1850, 149, CYAN)
            n.metric("管端反力上限", "20 mN", CYAN)
    elif k == "cap":
        lid(s, 11)
        dz = -16 * (1 - smooth(t, 0.16, 2.78))
        s.add("button", 11 + dz)
        turn = smooth(t, 3.07, 5.91)
        s.cam(-90, -135 - 180 * turn, 10.55, (0, 0, 14.5 + dz * 0.38), (1205, 464))
        if t < 2.94:
            pin((0, -3.1, 16 + dz), "键帽", 1847, 279, CYAN)
            pin(radial(242, 38.4, 6.2), "弹臂", 575, 228, MINT)
            if dz < -4.0:
                for x in (-13.0, 13.0):
                    arrowz(x, 0, 15.0 + dz, 15.0, GOLD)
        if t > 4.25:
            pin((0, 0, 19.34), "扶住帽顶", 1850, 243, GOLD)
        n.note("从盖内侧放入", "翻面时托住中心", CYAN)
    elif k == "close":
        g = fall(20, 0.12, 0.86)
        complete(s, g)
        s.cam(-106 + 16 * u, 15 + 9 * u, 12.7, (0, 0, -1.25 + g * 0.46), (1205, 466))
        pin((0, -38.45, -3.1), "USB-C", 1855, 782, CYAN)
        if f < 0.61:
            pin((-2.5, -38.55, -0.59 + g), "上盖舌边", 578, 393, GOLD)
        if f > 0.41:
            for theta in TABS:
                x, y, _ = radial(theta, 32.5, 0.0)
                arrowz(x, y, g + 15.2, g + 7.53, MINT)
        n.note("同轴放平", "三处同步轻压", MINT)
    elif k in {"snap", "free"}:
        reverse = k == "free"
        if reverse:
            g = 0.32 + 1.22 * smooth(t, 0.51, 6.08)
            tools(s, LIMIT)
        else:
            g = 1.61 * (1 - smooth(t, 0.33, 6.45))
        complete(s, g)
        d = deflect(g)
        section("hook", 38.02, -3.77 + g * 0.62, 145, 0.15)
        root = a["arm_root_z_mm"]
        w = (root + 2.44) / (root - a["arm_neck_z_mm"])
        pin(hp(38.1 + (0.26 - d) * w * w * (3.0 - w) * 0.5, -2.44 + g), "上盖弹臂", 573, 204, CYAN)
        pin(hp(38.96 - d - 0.44, -4.8 + g), "卡头", 575, 733, GOLD)
        pin(hp(38.58, -4.56), "底座台肩", 1850, 736, MINT)
        scale_read("累计抬高" if reverse else "卡头内收", g if reverse else d, GOLD)
        state = (
            "自由"
            if g >= 1.28
            else ("已扣合" if g <= 0.00001 else ("通过台肩" if d > 0.4299 else "弹臂变形"))
        )
        n.draw(plaque, (1680, 113), state, GOLD)
        if 0.08 < f < 0.84:
            if reverse:
                arrowxy((1139, 372), (1139, 235), MINT)
            else:
                arrowxy((1139, 211), (1139, 348), MINT)
    elif k == "squash":
        rise = fall(TRAVEL, 0.10, 0.79)
        complete(s, rise)
        section("foam", 28.5, 3.72, 142, 0.22)
        pin(padpoint(27.34, 4.21 + rise), "上环", 580, 218, GOLD)
        pin(padpoint(27.58, 3.42 + 0.5 * rise), "软垫", 580, 497, BLUE)
        pin(padpoint(27.0, 2.63), "独立平座", 580, 739, MINT)
        n.dim(padpoint(29.91, 3.0), padpoint(29.91, 3.84 + rise), 1587, f"{0.84 + rise:.2f} mm", BLUE)
        n.metric("名义压缩率", f"{100 * (TRAVEL - rise):.1f}%", BLUE)
    elif k == "seam":
        complete(s)
        s.cam(-118 + 57 * u, 8 + 26 * u, 13.55, (0, 0, -2.45), (1214, 475))
        pin((0, 0, 8.34), "键帽", 1845, 211, CYAN)
        pin(radial(-124, 39.98, 0), "壳体接缝", 578, 703, MINT)
        n.note("实物逐项确认", "勿提着上盖搬运整机", GOLD)
    elif k == "locate":
        complete(s)
        n.map("parts")
        if t < 4.15:
            s.cam(-90, 81 + 8 * smooth(t, 0, 4.15), 8.53, (0, 0, 0), (1224, 481))
            for i, (theta, x, y) in enumerate(zip(PICKS, (1565, 626, 1847), (113, 769, 669))):
                pin(radial(theta, 39.91, 0), f"浅口 {i + 1}  ·  {theta}°", x, y, RED)
                n.ring(radial(theta, 39.91, 0), 20, RED)
            pin((0, -39.4, -0.5), "USB-C 侧", 1764, 855, CYAN)
        else:
            a0 = PICKS[1]
            s.cam(a0 - 7 + 10 * smooth(t, 4.15, 7), 4.5, 79, radial(a0, 39.84, 0), (1213, 476))
            pin(radial(a0, 39.97, 0.48), "第二处浅口", 1842, 270, RED)
            pin(radial(a0 - 4.25, 39.88, -0.36), "接缝", 581, 634, CYAN)
    elif k == "profile":
        s.add("pick0")
        s.cam(-121 + 29 * u, 24 - 16 * u, 69, (46.75, 0, 0), (1207, 463))
        pin((39.48, -1.79, 0.80), "斜面向上", 587, 173, RED)
        pin((39.55, -1.77, 0), "底面贴平", 579, 739, CYAN)
        pin((40.0, -1.78, -1.39), "限深止挡", 1046, 813, GOLD)
        pin((51.2, -1.79, 2.78), "手持端", 1843, 174, RED)
        n.note("薄端先进入", "尖端厚 0.48 mm", RED)
    elif k == "picks":
        p = -4.6 + 5.0 * smooth(t, 0.41, 3.61) + 0.52 * smooth(t, 3.82, 6.56)
        g = opening(p)
        complete(s, g)
        tools(s, p)
        s.cam(-90, 50 + 16 * u, 8.57, (0, 0, 0.0), (1209, 492))
        n.map("parts")
        for i, theta in enumerate(PICKS):
            rr = LIMIT - p
            A = radial(theta, 45 + rr, 2.86)
            B = radial(theta, 40.5, 2.86)
            n.arrow(A, B, RED)
            n.count(radial(theta, 49.6 + rr, 2.83), i + 1, True, RED)
        pin(radial(334, 46 + LIMIT - p, 1.15), "斜面朝上盖", 1850, 541, RED)
    elif k == "wedge":
        p = -0.26 + 1.18 * smooth(t, 0.37, 6.57)
        g = opening(p)
        complete(s, g)
        tools(s, p)
        section("slot", 39.88, 0.24, 219, 0.03)
        pin(wp(39.36, 1.02 + g), "上盖浅口", 578, 185, CYAN)
        pin(wp(40.07 + LIMIT - p, -0.82), "限深台阶", 1859, 828, RED)
        pin(wp(39.53 + LIMIT - p, 0.79), "起盖片斜面", 1857, 169, RED)
        pin(wp(39.62, -0.2), "底座平面", 577, 735, MINT)
        scale_read("插入深度", max(0, p), RED)
        if g > 0.035:
            n.dim(wp(39.07, -0.00), wp(39.07, g), 816, f"{g:.2f} mm", GOLD)
        else:
            arrowxy((1690, 438), (1532, 438), ICE)
    elif k == "off":
        g = 0.32 + 1.11 * smooth(t, 0.25, 1.56) + 30 * smooth(t, 2.33, 5.78)
        complete(s, g)
        if t < 3.65:
            tools(s, 0.92 - 69 * smooth(t, 1.57, 3.65))
        s.cam(-87 - 14 * u, 21 - 15 * u, 10.4 + 1.5 * u, (0, 0, -2 + g * 0.5), (1211, 478))
        if t < 3.3:
            n.note("保持平行", "三片沿原路退出", RED)
            for theta in PICKS:
                n.arrow(radial(theta, 41, 3), radial(theta, 48, 3), RED)
        else:
            n.note("垂直取盖", "扶稳键帽，避免掉落", CYAN)
            cap = 16 * smooth(t, 5.05, 6.38)
            s.add("button", g - cap)
            if t > 5.97:
                pin((0, -9.7, 5.74 + g - cap), "接住键帽", 1835, 418, CYAN)
            if t < 5.5:
                for x in (-44.0, 44.0):
                    arrowz(x, 0, g - 0.2, g + 9.0, MINT)
    elif k == "service":
        locked(s)
        if t < 3.14:
            top(s, 0.16, 0, False)
            y = 13 * smooth(t, 0.31, 2.92)
            s.add("tube", y)
            s.cam(-86, 34, 30, (mx, my, 4.5 + 0.43 * y), (1232, 464))
            pin((mx + 1.30, my, 5.06 + y), "先拔导音管", 1840, 276, CYAN)
            arrowz(mx - 4, my, y + 1.8, y + 6.5, CYAN)
            n.note("先取导音管", "避免拉住上环", CYAN)
        else:
            dz = 19 * smooth(t, 3.53, 6.75)
            top(s, TRAVEL, dz, False)
            s.cam(-110 + 19 * smooth(t, 3.14, 7), 29 - 7 * u, 12.65, (0, 0, -2.2 + 0.47 * dz), (1208, 472))
            pin(radial(16, 28.45, 4.9 + dz), "上环带软垫", 1853, 231, GOLD)
            if dz > 6.6:
                pin((*h[3], 2.95), "螺钉保留", 575, 731, MINT)
            n.map("pads")
    elif k == "end":
        if t < 3:
            locked(s)
            s.cam(-90, 54 + 14 * smooth(t, 0, 3), 11.84, (0, 0, -1), (1209, 460))
            n.note("如需进一步拆解", "先托住底部再松螺钉", GOLD)
            for x, y in h.values():
                n.ring((x, y, 2.95), 33, GOLD)
        else:
            complete(s)
            s.cam(-65 - 14 * smooth(t, 3, 6), 24 + 8 * smooth(t, 3, 6), 12.9, (0, 0, -2.7), (1212, 463))
            n.note("完成复装后", "实测装拆力、声道与光效", MINT)
            n.draw(plaque, (1205, 822), "装配模型演示  ·  首件需实测", MINT)
    else:
        raise ValueError(k)
    return n.finish(s.image())
