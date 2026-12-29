"""CAD / optics adapter and pinhole camera for the v0.6.10 release film.

Scale is millimetres. The source STLs are already registered in board coordinates.
Use only the checked assembly scenes, NOT the STL trees reoriented for printing.
"""

import ctypes as ct
import hashlib
import json
from pathlib import Path
import math
import subprocess
from dataclasses import dataclass

import numpy as np
from PIL import Image

from fields import SOURCE, Fields
import desk

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MECH = ROOT / "enclosure/product/v0.6.10"

BOARD = "pcb leds lenses capacitors switch usb usb_tongue module electronics pads power_amp cell_terminations rt2 rt2_bond rt2_j6 rt2_j7 rt2_supports".split()
CELL = "battery ntc_10k ntc_100k insulator cell_bond lead_j2 lead_j3 lead_j4 lead_j5 lead_j13 lead_j14".split()
EDGE = "edge_1 edge_2 edge_3 edge_4".split()
REAR = "rear foot_1 foot_2 foot_3 foot_4 nuts retainers".split()
FRONT = "front button upper cushions tube baffle screws spacers".split()
STANDARD = FRONT + BOARD + CELL + EDGE + REAR
assert len(set(STANDARD)) == len(STANDARD) == 47

# shader index, metallic, roughness, studio finish override
SURFACES = {
    # JLC SLA reference finishes. Appearance proxies, not resin measurements.
    "front": (1, 0.00, 0.49, "E1E3E2"),  # 8001
    "button": (2, 0.00, 0.49, "E1E3E2"),  # 8001
    "rear": (3, 0.00, 0.42, "252D38"),  # JLC Black
    "pcb": (4, 0.21, 0.47, "10685D"),
    "lenses": (5, 0.05, 0.24, "FFF0BE"),
    "leds": (6, 0.07, 0.35, "F5F3EA"),
    "module": (7, 0.75, 0.39, None),
    "usb": (7, 0.74, 0.20, None),
    "battery": (8, 0.64, 0.38, None),
    **{edge: (10, 0.03, 0.55, "27CEB1") for edge in EDGE},
    "screws": (7, 0.86, 0.21, "FFC064"),
    "nuts": (7, 0.81, 0.24, "FFC064"),
    "pads": (7, 0.70, 0.26, "EBA347"),
    "spacers": (0, 0.02, 0.35, None),
    "retainers": (0, 0.34, 0.39, None),
    "cushions": (0, 0.00, 0.68, "262629"),
    "upper": (0, 0.00, 0.66, "F4F2EB"),  # matte 9600
    "baffle": (0, 0.00, 0.66, "F4F2EB"),  # matte 9600
    "tube": (0, 0.01, 0.55, "222831"),
    "power_amp": (0, 0.08, 0.53, "30373B"),
    "rt2_j6": (0, 0.11, 0.39, None),
    "electronics": (0, 0.15, 0.41, "272E37"),
}
IDENTITY = np.eye(4)


def translate(x=0, y=0, z=0):
    m = np.eye(4)
    m[:3, 3] = x, y, z
    return m


def scale(x, y=None, z=None):
    return np.diag((x, x if y is None else y, x if z is None else z, 1.0))


def rot(deg, axis=2):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    i, j = (axis + 1) % 3, (axis + 2) % 3
    m = np.eye(4)
    m[i, i] = m[j, j] = c
    m[i, j] = -s
    m[j, i] = s
    return m


def color(h):
    return np.array(list(bytes.fromhex(h.strip("#"))), np.float32) / 255


def unit(v):
    return v / np.linalg.norm(v)


def check(directory):
    data = json.loads((directory / "scene.json").read_text())
    assert data["mechanical_version"] == "0.6.10" and data["pcb_version"] == "0.6.10"
    assert data["variant"] == "closed" and not data["vents"]
    assert data["table_z_mm"] == -12.5 and data["params"]["foot_height_mm"] == 1
    manifest = json.loads((MECH / "output/checks.json").read_text())
    files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
             for f in [*directory.glob("*.stl"), directory / "scene.json"]}
    if manifest["scene_sha256"] != files:
        raise ValueError("Assembly does not match the v0.6.10 manufacturing manifest")
    assert set(files) == {name + ".stl" for name in STANDARD} | {"scene.json"}
    lock = data["lock"]
    assert lock["angles_deg"] == [100, 242, 343]
    assert (lock["arm_root_z_mm"], lock["arm_neck_z_mm"]) == (5.14, -5.6)
    assert (lock["arm_half_width_mm"], lock["window_r_mm"], lock["toe_r_mm"]) == (1.7, 40.5, 38)
    assert (lock["foam_thickness_mm"], lock["foam_compressed_mm"]) == (2, 1.65)
    assert (lock["button_air_mm"], lock["clip_peak_mm"]) == (.1, .4)
    return data


@dataclass
class Camera:
    width: int
    height: int
    ss: int
    seconds: float
    # View and illumination in board space
    span: float = 151.0
    az: float = -74.0
    el: float = 46.0
    distance: float = 250.0
    center: tuple = (0.675, 0.48)
    aim: tuple = (0, 0, 0)
    roll: float = 0.0
    lamp: tuple = (-0.62, 0.94, 0.98)
    shadow_extent: float = 72.0
    shadow_origin: tuple = (0, 0, 0)
    # Linear HDR settings; view and light are independent
    studio: float = 0.065
    gain: float = 1.0
    bloom: float = 0.72
    exposure: float = 1.0
    key: str = "3582E8"
    fill: str = "AB4AF8"
    power: tuple = (0.043, 0.033)
    floor: float = -12.5
    contact: float = 1.0
    style: int = 1
    reflect: float = 0.22
    fade: float = 1.0
    raw: float = 0.0
    rms: float = 0.0
    blur: float = 0.0
    edge_gain: float = 0.0
    aperture: float = 0.0
    samples: int = 1

    def axes(self):
        ca, ce, cr = np.radians([self.az, self.el, self.roll])
        e = np.array([math.cos(ca) * math.cos(ce), math.sin(ca) * math.cos(ce), math.sin(ce)])
        r = np.array([-math.sin(ca), math.cos(ca), 0])
        u = np.cross(e, r)
        return math.cos(cr) * r + math.sin(cr) * u, math.cos(cr) * u - math.sin(cr) * r, e

    def frame(self, bounce):
        r, u, e = self.axes()
        x, y, z = self.lamp
        light = unit(r * x + u * y + e * z)
        lx = unit(np.cross(u, light))
        ly = unit(np.cross(light, lx))
        return np.ascontiguousarray(
            [
                (*r, self.center[0] * 2 - 1),
                (*u, 1 - self.center[1] * 2),
                (*e, self.distance),
                (*self.aim, self.span),
                (*light, self.span * self.height / self.width),
                (*lx, self.shadow_extent),
                (*ly, self.floor),
                (self.studio, self.gain, self.bloom, self.exposure),
                (*color(self.key), self.power[0]),
                (*color(self.fill), self.power[1]),
                (self.width, self.height, self.ss, self.seconds),
                (self.style, self.aperture, self.samples, self.reflect),
                (*self.shadow_origin, self.contact),
                (*bounce, 0),
                (self.fade, self.raw, self.rms, self.blur),
                (0, 0, self.edge_gain, 0),
            ],
            dtype="f4",
        )

    def project(self, xyz):
        r, u, e = self.axes()
        p = np.asarray(xyz)[:3] - self.aim
        k = (self.width / self.span) / (1.0 - np.dot(p, e) / self.distance)
        return np.array(
            [
                self.center[0] * self.width + k * np.dot(p, r),
                self.center[1] * self.height - k * np.dot(p, u),
            ]
        )


def read_stl(path):
    a = np.fromfile(path, dtype="3f4,(3,3)f4,u2", offset=84)["f1"]
    assert len(a) * 50 + 84 == path.stat().st_size
    return np.ascontiguousarray(a, dtype=np.float32)


class Studio:
    def __init__(self, work, raw, w, h, ss=1):
        self.work = Path(work)
        self.width = w
        self.height = h
        self.ss = ss
        self.field = Fields(self.work / "fields/fields.npz")
        self.data = check(raw)
        assert np.allclose(self.field.xy_mm, self.data["leds"], atol=1.0e-4)
        self.lib = ct.CDLL(str(self.work / "obj/stage.dylib"))
        ptr = ct.c_void_p
        self.lib.openStudio.argtypes = [ct.c_char_p, ct.c_int, ct.c_int, ct.c_int]
        self.lib.addModel.argtypes = [ct.c_int, ptr, ptr]
        self.lib.boardTexture.argtypes = [ct.c_int, ct.c_size_t, ptr]
        self.lib.boardTexture.restype = None
        self.lib.shoot.argtypes = [ptr] * 5
        code = self.lib.openStudio((HERE / "studio.metal").read_bytes(), w, h, ss)
        if code:
            raise RuntimeError(f"Metal initialization {code}")
        for side, k in enumerate(("top", "bottom")):
            mask = np.ascontiguousarray(Image.open(self.work / f"maps/board_{k}.png"), dtype="u1")
            assert mask.shape == (3072, 3072, 4)
            self.lib.boardTexture(side, mask.shape[0], mask.ctypes.data)
        self.idx = {}
        self.mat = {}
        self.center_of = {}
        self.material = []
        for k in STANDARD:
            name = k
            v = read_stl(raw / (name + ".stl"))
            if k in ("rear", "foot_1", "foot_4", "foot_2", "foot_3"):
                if k == "rear":
                    self.contact_profile = []
                self.contact_profile.append(v.reshape(-1, 3)[:, [0, 2]])
                if k == "foot_4":
                    self.contact_profile = np.unique(np.concatenate(self.contact_profile), axis=0)
                    x, z = self.contact_profile.T
                    self.contact_profile = self.contact_profile[(x >= 23.0) & (z < -7.0)]
            led = None
            if k in ("lenses", "leds"):
                dist = np.linalg.norm(v.mean(1)[:, None, :2] - self.field.xy_mm[None, :, :], axis=2)
                led = np.ascontiguousarray(dist.argmin(1), dtype="f4")
                assert dist.min(1).max() < 2 and len(np.unique(led)) == 76
            kind, m, r, hx = SURFACES.get(name, (0, 0.055, 0.47, None))
            self.add(k, v, hx or self.data["colors"][name], m, r, 0, kind, led)
        self.extras()
        self.models = np.zeros((len(self.idx), 24), np.float32)
        self.models[:, 12:19] = np.array(self.material)
        self.map = np.zeros((336, 336, 4), np.float32)
        self.led = np.zeros((76, 4), np.float32)
        self.output = np.empty((h, w, 4), np.uint8)
        self.reset(0)
        # Waveform derives from the user project's existing local mix.
        audio = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(SOURCE),
                "-map",
                "0:a:0",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-t",
                "48",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        pcm = np.frombuffer(audio, "<f4")[: 48 * 24000].reshape((2400, -1))
        amp = np.sqrt(np.mean(pcm**2, axis=1))
        self.amplitude = np.clip(amp / np.quantile(amp[1100:1500], 0.98), 0.0, 1.0)

    def extras(self):
        for key, v, hx, m, r, kind in desk.scene(self.field.xy_mm):
            self.add(":" + key, v, hx, m, r, 0, kind or 15)

    def add(self, name, v, hx, m, r, bright, kind=0, channels=None):
        v = np.ascontiguousarray(v, dtype="f4")
        assert v.ndim == 3 and v.shape[1:] == (3, 3) and name not in self.idx
        self.center_of[name] = (v.min((0, 1)) + v.max((0, 1))) * 0.5
        idx = self.lib.addModel(
            len(v), v.ctypes.data, channels.ctypes.data if channels is not None else None
        )
        assert idx == len(self.idx)
        self.idx[name] = idx
        self.material.append((*color(hx) ** 2.2, m, r, bright, kind))

    def reset(self, t):
        self.camera = Camera(self.width, self.height, self.ss, t)
        self.models[:, 19:] = 0
        self.mat.clear()
        self.mode = "off"
        self.local = 0.0
        self.bounce = np.zeros(3)
        self.pins = []
        return self.camera

    def light(self, mode, time):
        self.mode = mode
        self.local = time
        rgb = self.field.rgb(mode, time)
        self.map[:, :, :3] = self.field.linear(mode, time)
        self.led[:, :3] = rgb / 46.0
        self.bounce = np.mean(self.led[:, :3], axis=0)
        return self.field.pose(mode, time)

    def set(self, name, m=IDENTITY, flex=0.0, nocast=False):
        if not isinstance(name, str):
            for k in name:
                self.set(k, m, flex, nocast)
            return
        i = self.idx[name]
        self.models[i, :12] = m[:3, :].ravel()
        self.models[i, 19:22] = (1.0, flex, float(nocast))
        self.mat[name] = m

    def place(self, root=IDENTITY, button=0.0):
        self.set(STANDARD, root)
        if button:
            self.set("button", root @ translate(z=-button))
            # First 0.10 mm takes up free play. Then depress just the actuator.
            self.models[self.idx["switch"], 22] = max(0, button - self.data["lock"]["button_air_mm"])

    def project(self, name, pt=None):
        p = self.center_of[name] if pt is None else pt
        return self.camera.project(self.mat[name] @ np.array([*p, 1.0]))

    def frame(self):
        if self.mode == "off":
            self.map.fill(0)
            self.led.fill(0)
        view = self.camera.frame(self.bounce)
        code = self.lib.shoot(
            *(x.ctypes.data for x in (view, self.models, self.map, self.led, self.output))
        )
        if code:
            raise RuntimeError(f"GPU failure {code}")
        return Image.fromarray(self.output)
