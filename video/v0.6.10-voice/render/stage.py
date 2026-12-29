"""Silent product stage for the optional voice interaction, in assembly mm."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[3]
ORIGINAL = ROOT / "video/v0.6.10"
sys.path.insert(0, str(ORIGINAL))

import fields
from direction import ease, light, smoother, sweep
from studio import STANDARD, SURFACES, Studio, check, read_stl

SCENE = ROOT / "assembly-mesh/scene"
if not (SCENE / "scene.json").is_file():
    SCENE = ROOT / "enclosure/product/v0.6.10/assembly-mesh/scene"


def compose_camera(c, t, duration, top):
    vertical = c.height > c.width
    p = t / duration
    drift = smoother(p, 0.0, 1.0)
    span = (110.0 if vertical else 182.0) - (6 if vertical else 11) * ease(p)
    center = (0.50, 0.44) if vertical else (0.674, 0.423)
    sweep(c, -102 + 21 * p, 46 + 11 * drift, span, center,
          aim=(0, 0, top), roll=-2.0 + 3.0 * drift, d=264.0 + 20 * p)
    c.studio = 0.082
    light(c, "0088C8", "6A62F8", (0.052, 0.062), 1, 0.23)


class Optics(fields.Fields):
    """Use only the film's transport kernel. No soundtrack or film cue cache."""

    def __init__(self):
        src = fields.DATA / "nominal.npz"
        if fields._sha(src) != "d98df9646de01cd4e766554fbabf1397c2f85d02458a63ef5fb840006d7c3eef":
            raise ValueError("Recheck nominal ray transport for this hardware revision")
        with np.load(src, allow_pickle=False) as data:
            n, counts = data["emitted"], data["cone"]
            assert counts.shape == (76, 336, 336) and np.all(n == 192000)
            assert np.all(counts <= data["face"]) and np.all(counts.sum((1, 2)) > 0)
            self.xy_mm = data["xy_mm"]
        self.kernels = counts.astype(np.float32)
        self.kernels /= n[:, None, None]
        gaussian_filter(self.kernels, (0, 2.4, 2.4), output=self.kernels)
        self._matrix = self.kernels.reshape(76, -1)


class Product(Studio):
    """Initialize just the 47 verified assembly parts and the two PCB maps.

    The release Studio also prepares titles, musical metering and props. A
    dedicated initializer keeps this shot free of any media dependencies.
    """

    def __init__(self, work, width, height):
        self.work, self.width, self.height, self.ss = work, width, height, 1
        self.field, self.data = Optics(), check(SCENE)
        assert np.allclose(self.field.xy_mm, self.data["leds"], atol=1e-4)
        self.lib = ct.CDLL(str(work / "obj/stage.dylib"))
        ptr = ct.c_void_p
        self.lib.openStudio.argtypes = [ct.c_char_p, ct.c_int, ct.c_int, ct.c_int]
        self.lib.addModel.argtypes = [ct.c_int, ptr, ptr]
        self.lib.boardTexture.argtypes = [ct.c_int, ct.c_size_t, ptr]
        self.lib.boardTexture.restype = None
        self.lib.shoot.argtypes = [ptr] * 5
        code = self.lib.openStudio((ORIGINAL / "studio.metal").read_bytes(), width, height, 1)
        if code:
            raise RuntimeError(f"Metal initialization {code}")
        for side, label in enumerate(("top", "bottom")):
            with Image.open(work / f"maps/board_{label}.png") as im:
                mask = np.ascontiguousarray(im, dtype="u1")
                assert mask.shape == (3072, 3072, 4)
                self.lib.boardTexture(side, mask.shape[0], mask.ctypes.data)
        self.idx, self.mat, self.center_of, self.material = {}, {}, {}, []
        for name in STANDARD:
            vertices = read_stl(SCENE / (name + ".stl"))
            indices = None
            if name == "button":
                self.top = float(vertices[:, :, 2].max())
            if name in ("lenses", "leds"):
                delta = vertices.mean(1)[:, None, :2] - self.field.xy_mm[None, :, :]
                dist = np.linalg.norm(delta, axis=2)
                indices = np.ascontiguousarray(dist.argmin(1), dtype="f4")
                assert dist.min(1).max() < 2 and len(np.unique(indices)) == 76
            kind, metal, rough, color = SURFACES.get(name, (0, 0.055, 0.47, None))
            self.add(name, vertices, color or self.data["colors"][name],
                     metal, rough, 0, kind, indices)
        self.models = np.zeros((len(self.idx), 24), np.float32)
        self.models[:, 12:19] = np.array(self.material)
        self.map = np.zeros((336, 336, 4), np.float32)
        self.led = np.zeros((76, 4), np.float32)
        self.output = np.empty((height, width, 4), np.uint8)

    def compose(self, t, duration, rgb, travel, samples=7):
        c = self.reset(t)
        self.place(button=travel)
        self.mode = "voice_demo"
        self.map[:, :, :3] = self.field.project(rgb)
        self.led[:, :3] = rgb / 46.0
        self.bounce = np.mean(self.led[:, :3], axis=0)
        compose_camera(c, t, duration, self.top)
        c.samples = samples
        return self.project("button", (0, 0, self.top))
