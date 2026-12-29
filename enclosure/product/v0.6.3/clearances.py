"""v0.6.3 后盖增量检查。灯面朝上、USB 在下、板心为原点，单位 mm。

侧槽和挡片按未倒圆的外包络做 XY 投影。脚垫盲孔只从外侧切入，
与内件可以投影重叠，单独查剩余底厚。不能替代三维试装或通风试验。
"""
import csv
import heapq
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
EDA = HERE.parents[2] / "hardware/lceda"
GBS = "Gerber_BottomSolderMaskLayer.GBS"
POSTS = [(x, y) for x in (-18.3194, 18.3194) for y in (-21.8323, 21.8323)]
# 与装配试算一致，壳板偏移 X、Y 各 0.20，Z 0.10，再扣 0.20 打印形差。
XY_ALLOWANCE = math.hypot(.2, .2) + .2
Z_ALLOWANCE = .1 + .2


def _require(test, message):
    if not test:
        raise ValueError(message)


def _placements():
    # 对应 assembly/rt2.md 所用的工程外接尺寸估计，另加 0.1 mm 装配偏差。
    sizes = {"0402": (1.10, .55), "0603": (1.75, .95), "0805": (2.2, 1.45),
             "1206": (3.4, 1.8), "SMF": (4, 2.2), "SOD-882": (1.1, .7),
             "SC-70-5": (2.35, 2.5), "USB-C 16P": (9.1, 7.9),
             "ESP32-S3-MINI-1U": (15.5, 15.5), "LGA-6 3.5x2.65mm": (3.6, 2.8),
             "LGA-14 3x2.5mm": (3.2, 2.7), "WLP-4": (1, 1),
             "TQFN-16 3x3mm": (3.1, 3.1), "VQFN-16 3x3mm": (3.1, 3.1)}
    with (EDA / "verification/placements.csv").open(encoding="utf-8-sig") as src:
        rows = list(csv.DictReader(src))
    _require(len(rows) == len({r["Reference"] for r in rows}) == 250, "贴片表位号不全或重复")
    result = {}
    for row in rows:
        if row["Side"] == "Top":
            continue
        pkg, deg = row["Package"], float(row["Rotation_deg"])
        _require(row["Side"] == "Bottom" and deg % 90 == 0, f"复核 {row['Reference']} 朝向")
        w, h = (3.15, 3.15) if pkg in ("SOT-23", "SOT-23-5", "SOT-23-6") else sizes[pkg]
        if deg % 180:
            w, h = h, w
        result[row["Reference"]] = (float(row["X_mm"]) - 100, float(row["Y_mm"]) + 100, w, h, .1)
    _require(len(result) == 97, "背面组装位数量已变")
    return result


def _openings(gerber=None):
    """只接受本版量产 GBS 的 421 个焊盘闪绘及 U7 环形开窗。"""
    # 旧算例沿用原输入，复用本模块的装配显式传入其配套铜图。
    if gerber is None:
        gerber = EDA / "release/LightRing-v0.6.2-Gerber.zip"
    with ZipFile(gerber) as z:
        text = z.read(GBS).decode("ascii")
    _require("%FSLAX45Y45*%" in text and "%MOMM*%" in text, "请复核 GBS 坐标制")
    sizes, pads = {}, []
    for number, kind, dims in re.findall(r"%ADD(\d+)(\w+),?([^*]*)\*%", text):
        if kind == "PolygonMacro1":  # U6.61 削角焊盘保守取外接矩形
            sizes[number] = (1.2, 1.2, 0)
        else:
            vals = list(map(float, dims.split("X")))
            if kind == "RoundRect":
                d, a, b, c, e = vals
                sizes[number] = (2 * max(abs(a), abs(c)), 2 * max(abs(b), abs(e)), d / 2)
            else:
                _require(kind in ("C", "O", "R"), f"未知 GBS 光圈 {kind}")
                d = 0 if kind == "R" else min(vals)
                sizes[number] = (vals[0] - d, vals[-1] - d, d / 2)
    body = text.split("G04 Pad Start*")[1].split("G04 Pad End*")[0]
    for line in body.split():
        if select := re.fullmatch(r"G54D(\d+)\*", line):
            w, h, radius = sizes[select[1]]
        else:
            m = re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D03\*", line)
            _require(m, f"未知 GBS 焊盘指令 {line}")
            pads.append((int(m[1]) / 1e5 - 100, int(m[2]) / 1e5 + 100, w, h, radius))
    _require(len(pads) == text.count("D03*") == 421 and text.count("D01*") == 2
             and "G03X9091490Y-12678120I66250J0D01*" in text, "请复核阻焊开窗")
    return pads + [(-9.7476, -26.7812, 0, 0, .8125)]


def _rt2():
    # 导线外径 0.35，XY 偏移 0.15，折线简化和采样另留 0.025。
    def path(name):
        with (HERE / "rt2" / f"{name}-reduced.csv").open() as f:
            return [(float(x), float(y)) for x, y, _ in csv.reader(f)]

    pins = path("pins")
    _require(len(pins) == 8, "RT2 四处支点需复核")
    yield from ((x, y, 0, 0, .6) for x, y in pins[::2])
    yield (10, -23.8, 0, 0, math.hypot(1.6, .9) + .15)
    for name in ("J6", "J7"):
        points = path(name)
        _require(len(points) > 1, f"{name} 引线缺失")
        for (x, y), (u, v) in zip(points, points[1:]):
            # 每段长度最多 0.1，中心点外扩半段长覆盖整条折线。
            n = max(1, math.ceil(math.hypot(u - x, v - y) / .1))
            for i in range(n):
                t = (i + .5) / n
                yield (x + t * (u - x), y + t * (v - y), 0, 0, .35 + .05)


def _gap(sector, shapes):
    """同心扇区至矩形/圆盘的距离下界。细分误差 < 0.01 mm，向下保留三位。"""
    angle, half, ri, ro = sector
    heap = []

    def push(x, y, w, h, radius):
        # 点到扇区：角度截到扇区后向该射线投影，再截到内外半径。
        delta = abs(math.remainder(math.degrees(math.atan2(y, x)) - angle, 360))
        a = math.radians(max(0, delta - half))
        r = math.hypot(x, y)
        u, v = r * math.cos(a), r * math.sin(a)
        d = math.hypot(u - min(ro, max(ri, u)), v)
        # 中心距减去外接圆半径给出下界。只细分下界最小的矩形。
        lower = d - radius - math.hypot(w, h) / 2
        heapq.heappush(heap, (lower, x, y, w, h, radius))

    for shape in shapes:
        push(*shape)
    while True:
        lo, x, y, w, h, radius = heapq.heappop(heap)
        if max(w, h) <= .012:
            return math.floor(lo * 1000) / 1000
        for sign in (-1, 1):
            if w >= h:
                push(x + sign * w / 4, y, w / 2, h, radius)
            else:
                push(x, y + sign * h / 4, w, h / 2, radius)


def _obstacles(gerber=None):
    # (中心 X、Y、宽、高、外扩半径)。最大电池按仓内 ±0.50 和壳板 ±0.20 合计。
    return {
        "parts": list(_placements().values()), "solder_mask_openings": _openings(gerber),
        "rt2": list(_rt2()), "pack": [(-1.25, .4, 54.4, 35.4, 0)],
        "battery_wiring": [(-3.15, -18.825, 20.7, 4.15, 0), (16.75, -18, 21.9, 2.7, 0),
                           (26.35, -15.1, 2.7, 6.6, 0), (1.5, -17.9, 4.2, 2.6, .7),
                           (-6.9, -17.55, 3.4, 1.9, .7)],
        "usb": [(0, -35, 14, 10, 0)], "mic": [(-9.7476, -26.7812, 0, 0, 2.5)],
        "posts": [(x, y, 0, 0, 3.5) for x, y in POSTS],
        "rails": [(-29.05, .4, 1.6, 20, 0), (26.55, 4.4, 1.6, 14, 0),
                  (-1.25, 18.7, 20, 1.6, 0), (-14.75, -17.9, 3.5, 1.6, 0),
                  (12.25, -17.9, 3.5, 1.6, 0)],
        # 10–11 点侧壁及上方馈线路径的保守预留框，不是天线射频净空指标。
        "antenna_reserve": [(-25.5, 25, 29, 30, 0), (-7.5, 32, 19, 6, 0)],
    }


def _foot_check(feet):
    # Ø8.6 盲孔，外口单边倒角 0.15。与扬声器后盖的外导声槽也须错开。
    holes = [(x, y, 0, 0, 4.45) for x, y in feet]
    _require(len(holes) == 4, "脚位应有四处")
    margins = {
        "floor_remaining": 2.0 - .5,
        "outer_fillet": 37.4 - max(math.hypot(x, y) for x, y in feet) - 4.45,
        "screw_recess": min(math.dist(f, p) for f in feet for p in POSTS) - 2.3 - 4.45,
        "speaker_grooves": min(math.hypot(max(27.2-x, 0), max(abs(y)-5.85, 0))
                               for x, y in feet) - 4.45,
        "other_foot": min(math.dist(a, b) for i, a in enumerate(feet) for b in feet[:i]) - 8.9,
    }
    _require(min(margins.values()) > 0, f"脚垫沉孔干涉 {margins}")
    return holes, {k: round(v, 3) for k, v in margins.items()}


def check(vents, feet):
    """接受 rear.Vent 或 (角度, Z)；坐标和尺寸与 rear.py、原 parts.py 一起复核。"""
    groups = _obstacles()
    holes, foot_mm = _foot_check(list(feet))
    report = []
    for v in vents:
        if hasattr(v, "guard_top"):
            angle, z, top = v.angle, v.z, v.guard_top
        else:
            angle, z = v
            top = round(z + (1.2 if z > -5 else 1.3), 6)
        # 槽口按整段外框。通道覆盖 inspect_fit.check_rim 中的弧段及两端 ±10° 出口。
        zones = {"slot": (angle, math.degrees(math.asin(3 / 38)), 38, 40),
                 "guard": (angle, 7.5, 35.5, 36.7), "inlet": (angle, 11, 34, 38)}
        record = {"angle_deg": angle, "slot_z_mm": z, "guard_top_z_mm": top}
        for name, region in zones.items():
            gaps = {k: _gap(region, g) for k, g in groups.items()}
            # 后盖五处定位台阶在局部坐标为 [36.5,38.5] × [−3,3] 的子集。
            gaps["pcb_seats"] = min(_gap((angle - a, *region[1:]), [(37.5, 0, 2, 6, 0)])
                                     for a in (15, 78, 174, 215, 317))
            _require(min(gaps.values()) > XY_ALLOWANCE, f"{angle}° {name} 投影净距不足 {gaps}")
            record[name + "_xy_mm"] = gaps
        record["guard_to_foot_entry_xy_mm"] = _gap(zones["guard"], holes)
        vertical = {"guard_to_pcb": -1.6 - top, "slot_above_fillet": z - .6 + 8,
                    "slot_below_pcb": -1.6 - z - .6, "guard_overlap": top - z - .6}
        _require(min(vertical.values()) > Z_ALLOWANCE, f"{angle}° 轴向间距不足 {vertical}")
        record["vertical_mm"] = {k: round(v, 3) for k, v in vertical.items()}
        report.append(record)
    return {"placements": 250, "bottom_bodies": 97, "bottom_flashes": 421,
            "allowances_mm": {"xy": round(XY_ALLOWANCE, 4), "z": round(Z_ALLOWANCE, 4)},
            "feet_mm": foot_mm, "vents": report,
            "scope": "普通版侧槽 XY 包络与两版外底脚位。槽区各值为扣减 allowances 之前的投影净距。天线仅预留，须实测线束和粘接。"}


if __name__ == "__main__":
    print(json.dumps(check([(60, -3.8), (195, -6.9)], [(28, 16), (-28, 16), (-28, -16), (28, -16)]),
                     indent=2, ensure_ascii=False))
