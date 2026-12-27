"""The film's camera, STL scene graph and annotation layer. Target size 1920×1080."""

from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import json
from math import cos, sin, radians, hypot, atan2
from pathlib import Path
import struct
import subprocess
import tempfile

from PIL import Image, ImageFont

W, H = 1920, 1080
HERE = Path(__file__).resolve().parent
MINT = "#6AE2CA"
ICE = "#EBF4F8"
SUB = "#ACC6D4"
GOLD = "#FFC16D"
INK = "#0E2334"
CYAN = "#82D5F7"
BLUE = "#327984"
METALS = {"screws", "nuts", "battery", "module", "usb", "pads", "cell_terminations", "_driver"}
TOOL = ("_driver", "_stripe")
PACK = {"battery", "ntc_10k", "ntc_100k"}
FEET = {f"foot_{n}" for n in range(1, 5)}
LID = {"front", "button"}
HARDWARE = {"nuts", "screws", "spacers", "retainers", "cushions"}
ACCESSORIES = {"tube", *LID, "baffle", "rear", "upper", "cushions", *HARDWARE, *PACK, *FEET}
PALETTE = {
    "rear": "4F6578",
    "baffle": "4ECBBE",
    "upper": "FFB459",
    "spacers": "E4E3FE",
    "retainers": "92BDFF",
    "cushions": "61B9FF",
    "cradle": "AC95EE",
    **{f"pick{i}": "FF8561" for i in range(3)},
    "button": "D6E0E7",
    "tube": "92CEF6",
    "nuts": "EEB059",
    "screws": "DDA44E",
    "rt2": "F16C37",
    "ntc_100k": "CA5354",
    "_driver": "7F9FB2",
    "_stripe": "57D4C7",
}
SECTION = {
    "front": "E9F5F7",
    "rear": "6D8BA7",
    "pcb": "22987C",
    "baffle": "63DCCA",
    "upper": "FFB960",
    "screws": "FFE09C",
    "nuts": "EC9C3C",
    "spacers": "E4E3FE",
    "retainers": "9ACBFF",
    "tube": "91D6FF",
    "cushions": "66BEFF",
    "cradle": "BEA5FF",
    "pick0": "FF8154",
}


def smooth(t, start=0, end=1):
    u = min(1.0, max(0.0, (t - start) / (end - start)))
    return u * u * (3 - 2 * u)


def mix(a, b, u):
    return a + (b - a) * u


def radial(angle, r, z):
    return r * cos(radians(angle)), r * sin(radians(angle)), z


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def combine(x, a, y, b):
    return tuple(x * u + y * v for u, v in zip(a, b))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y * k - z * j, z * i - x * k, x * j - y * i


def unit(a):
    return tuple(t / hypot(*a) for t in a)


def compile_dylib(folder):
    lib = Path(folder) / "studio.dylib"
    subprocess.run(
        [
            "clang++",
            "-O3",
            "-dynamiclib",
            "-std=c++17",
            "-fobjc-arc",
            "-framework",
            "Metal",
            "-framework",
            "Foundation",
            str(HERE / "studio.mm"),
            "-o",
            str(lib),
        ],
        check=True,
    )
    return lib


def driver(folder):
    """Match motion.py's tool envelope at the origin, with a stripe to make rotation visible.

    1.25 across flats is a clearance proxy for the 1.30 socket, not a tool specification.
    Recreate the surface in two colours, with the stripe flush to the shaft.
    """
    n = 96
    triangles = [bytearray(), bytearray()]
    step = 360 / n

    def tri(p, q, r, stripe=False):
        triangles[int(stripe)].extend(struct.pack("<12fH", 0, 0, 0, *p, *q, *r, 0))

    def profile(i):
        angle = step * i
        # Start each 60-degree sector on a hex corner, matching CadQuery polygon().
        radius = 0.625 / cos(radians(angle % 60 - 30))
        return (
            radial(angle, radius, 2.45),
            radial(angle, radius, 2.95),
            radial(angle, 1.99, 2.95),
            radial(angle, 1.99, 14.95),
        )

    for i in range(n):
        a, b = profile(i), profile((i + 1) % n)
        tri((0, 0, 2.45), b[0], a[0])
        tri((0, 0, 14.95), a[-1], b[-1])
        for j in range(3):
            stripe = j == 2 and 44 <= i < 51
            tri(a[j], b[j], b[j + 1], stripe)
            tri(a[j], b[j + 1], a[j + 1], stripe)
    for name, faces in zip(TOOL, triangles, strict=True):
        file = Path(folder) / (name + ".stl")
        file.write_bytes(struct.pack("<80xI", len(faces) // 50) + faces)
        yield file


class Studio:
    def __init__(self, src, fixtures, sections, joints, ss=2, lib=None):
        self.src = Path(src)
        self.data = json.loads((self.src / "scene.json").read_text())
        self.colors = self.data["colors"] | PALETTE
        self.sections = sections
        self.joints = {name: (ct.c_float * 24)(*values) for name, values in joints.items()}
        self.board = set()
        self.ss = ss
        with tempfile.TemporaryDirectory() as tmp:
            self.lib = ct.CDLL(str(lib or compile_dylib(tmp)))
        self.lib.mesh.argtypes = (
            ct.c_char_p,
            ct.c_int,
            ct.c_bool,
            ct.c_double,
            ct.c_double,
            ct.POINTER(ct.c_float),
        )
        status = self.lib.studio(W, H, ss)
        if status:
            raise RuntimeError(f"Metal initialization failed ({status}). Use a local Mac with GPU access.")
        self.fb = (ct.c_ubyte * (W * H * 4))()
        self.holes = {int(x < 0) + 2 * int(y < 0): (x, y) for x, y in self.data["holes"]}
        self.parts = []
        self.triangles = 0
        # Separate the individual nuts/screws using the sign of the coordinates.
        for file in sorted(self.src.glob("*.stl")):
            name = file.stem
            if name in {"front_free", "front_peak", "front-free", "front-peak"}:
                continue
            if name not in self.colors:
                raise ValueError(f"Missing color for {file.name}")
            if name not in ACCESSORIES:
                self.board.add(name)
            with file.open("rb") as f:
                f.seek(80)
                (expected,) = struct.unpack("<I", f.read(4))
            tris = 0
            ids = range(4) if name in HARDWARE else [-1]
            for i in ids:
                tris += self.load(file, i)
            if expected != tris:
                raise ValueError(f"Incomplete mesh {file.name}, expected {expected} but got {tris}")
            self.triangles += tris
            for key, (_, _, _, include) in sections.items():
                if name in include:
                    # Moving the cut surface with its own part matters during
                    # individual insertions. Only retain the near-side quadrant.
                    a = radians(sections[key][0])
                    q = int(cos(a) < 0) + 2 * int(sin(a) < 0) if name in HARDWARE else -1
                    self.load(file, q, key)
        holder = Path(fixtures) / "cradle.stl"
        self.load(holder, -1)
        self.load(holder, -1, "bolt")
        for i in range(3):
            self.load(Path(fixtures) / "lift.stl", -1, alias=f"pick{i}")
        # The single lift mesh is aimed along local +X. Its motion and the
        # corresponding section cap rotate to slot 1 together.
        self.load(Path(fixtures) / "lift.stl", -1, "slot", alias="pick0")
        with tempfile.TemporaryDirectory() as scratch:
            for file in driver(scratch):
                self.load(file, -1)
        self.float_data = ct.c_float * (len(self.parts) * 20)
        self.reset()

    def load(self, file, quadrant, section=None, alias=None):
        angle, plane = self.sections[section][:2] if section else (0.0, 0.0)
        tris = self.lib.mesh(
            bytes(file),
            quadrant,
            bool(section),
            0.0 if alias else radians(angle),
            plane,
            self.joints.get(file.stem),
        )
        if tris <= 0:
            raise RuntimeError(f"Bad mesh or section {file.name} {section}, code {tris}")
        self.parts.append((alias or file.stem, quadrant, section))
        return tris

    def reset(self):
        self.poses = {}
        self.colors_override = {}
        self.cuts = None
        self.flex = (0.0, 0.0, 0.0)
        self.pad_scale = 1.0
        self.opacity = 1
        self.cam(-90, 90, 10)

    def cam(self, az, el, scale, aim=(0, 0, 0), center=(1204, 495), roll=0):
        """Azimuth around +Z, elevation from the XY plane, then camera roll."""
        az, el, roll = map(radians, (az, el, roll))
        a, b = cos(az), sin(az)
        self.eye = a * cos(el), b * cos(el), sin(el)
        r = -b, a, 0
        u = cross(self.eye, r)
        self.r = combine(cos(roll), r, sin(roll), u)
        self.u = cross(self.eye, self.r)
        self.aim, self.center, self.scale = aim, center, scale

    def project(self, point):
        rel = combine(1, point, -1, self.aim)
        return (
            self.center[0] + dot(rel, self.r) * self.scale,
            self.center[1] - dot(rel, self.u) * self.scale,
        )

    def add(self, names, z=0, dx=0, dy=0, quadrant=-1, rotate=0, tint=None):
        for name in [names] if isinstance(names, str) else names:
            self.poses[name, quadrant] = (dx, dy, z, rotate)
            if tint:
                self.colors_override[name] = tint

    def move_data(self, name, quadrant, cap):
        pose = self.poses.get((name, quadrant), self.poses.get((name, -1)))
        if pose is None or (cap and self.cuts != cap):
            return [0.0] * 20
        dx, dy, dz, angle = pose
        pivot = self.holes[quadrant] if quadrant >= 0 else (0.0, 0.0)
        tint = self.colors_override.get(name, self.colors[name])
        metal = 0.83 if name in METALS else 0.06
        cut = (0.0, 0.0, 0.0, 0.0)
        depth = 0.0
        if self.cuts:
            az, plane, depth, _ = self.sections[self.cuts]
            if cap:
                tint = SECTION.get(name, tint)
                cut = (0.0, 0.0, 0.0, 1.0)
                metal = 0.08
            else:
                cut = (*radial(az + 90, 1.0, 0.0), -plane - 0.002)
        return (
            dx,
            dy,
            dz,
            self.pad_scale if name == "cushions" else 1.0,
            *pivot,
            cos(angle),
            sin(angle),
            *(v / 255 for v in bytes.fromhex(tint)),
            metal,
            *cut,
            *((self.data["lock"]["upper_base_mm"], 0.0, 0.0) if name == "cushions" else self.flex),
            depth,
        )

    def image(self):
        def row(axis, gain, bias, center):
            return *(v * gain for v in axis), bias - dot(center, axis) * gain

        # Shadow-map axes are relative to the camera so highlights and shadows
        # remain stable across complete flips and during sub-millimetre tracking.
        light = unit(combine(1, combine(-0.48, self.r, 0.55, self.u), 1.48, self.eye))
        sx = unit(cross(self.u, light))
        sy = cross(light, sx)
        cx, cy = self.center
        s = self.scale
        px, py = W / (2 * s), H / (2 * s)
        view = (ct.c_float * 32)(
            *row(self.r, 1 / px, 2 * cx / W - 1, self.aim),
            *row(self.u, 1 / py, 1 - 2 * cy / H, self.aim),
            *row(self.eye, -1 / 384, 0.5, self.aim),
            *row(sx, 1 / 83, 0, (0, 0, 0)),
            *row(sy, 1 / 83, 0, (0, 0, 0)),
            *row(light, -1 / 384, 0.5, (0, 0, 0)),
            px,
            py,
            s,
            self.ss,
            self.opacity,
            0.0,
            0.0,
            0.0,
        )
        moves = self.float_data(*(x for k in self.parts for x in self.move_data(*k)))
        if self.lib.render(view, moves, self.fb):
            raise RuntimeError("Render failed")
        return Image.frombuffer("RGBA", (W, H), self.fb, "raw", "RGBA", 0, 1).copy()


@lru_cache(None)
def font(size, face="regular"):
    path = "/System/Library/Fonts/"
    custom = {
        "din": "Supplemental/DIN Alternate Bold.ttf",
        "roman": "Supplemental/Arial.ttf",
        "caps": "Supplemental/Arial Bold.ttf",
        "mono": "SFNSMono.ttf",
    }
    return ImageFont.truetype(
        path + custom.get(face, "Hiragino Sans GB.ttc"), size, index=2 if face == "bold" else 0
    )


def txt(d, xy, text, size, color=ICE, face="regular", anchor="lm"):
    d.text(xy, str(text), fill=color, font=font(size, face), anchor=anchor)


def tick(d, p, size, color=MINT, width=3):
    x, y = p
    d.ellipse((x - size, y - size, x + size, y + size), outline=color, width=width)


def arrow(d, p, q, color=GOLD, width=4, head=15):
    x, y = q
    a = atan2(y - p[1], x - p[0])
    d.line((p, q), fill=color, width=width)
    d.polygon(
        [q, *((x - head * cos(a + angle), y - head * sin(a + angle)) for angle in (-0.49, 0.49))], color
    )


def label(d, p, text, xy, color=MINT, side="left"):
    """Leaders are reprojected from the underlying 3D position on every frame."""
    x, y = xy
    face = font(26, "bold")
    w = round(d.textlength(text, font=face)) + 36
    if side == "right":
        x -= w
    q = ((x + w if side == "right" else x), y)
    joint = (q[0] + (21 if side == "right" else -21), y)
    for stroke, line in ((6, INK), (2, color)):
        d.line((p, joint, q), fill=line, width=stroke, joint="curve")
        tick(d, p, 10, line, stroke)
    d.ellipse((p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5), fill=color)
    d.rounded_rectangle((x, y - 25, x + w, y + 25), radius=12, fill=INK, outline=color, width=2)
    txt(d, (x + w / 2, y - 1), text, 26, ICE, "bold", "mm")
