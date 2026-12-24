"""Extract mechanical datums and build a lightweight populated-board reference.

All dimensions in mm. The front copper is z=0, the microphone is on the back,
and +Y points towards 12 o'clock. No KiCad installation or external models needed.
The proxies cover package envelopes, selected lands and drilled mechanical
features. Solder fillets, traces, vias, cables and DNP bodies are omitted.
"""
from dataclasses import dataclass, field
import math
from pathlib import Path
import re

import cadquery as cq


PCB = Path(__file__).resolve().parents[2] / "hardware" / "light-ring.kicad_pcb"
LED_IDS = range(101, 177)


def _read(path):
    # Same S-expression grammar as hardware/scripts/gen_sch.py, without
    # importing that script's generator or changing sys.path.
    stack = [[]]
    for token in re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', path.read_text(encoding="utf8")):
        if token == "(":
            stack.append([])
        elif token == ")":
            item = stack.pop()
            stack[-1].append(item)
        else:
            stack[-1].append(token.strip('"'))
    if len(stack) != 1 or not stack[0] or not stack[0][0] or stack[0][0][0] != "kicad_pcb":
        raise ValueError(f"Invalid KiCad board: {path}")
    return stack[0][0]


def _many(node, tag):
    return [x[1:] for x in node if isinstance(x, list) and x[0] == tag]


def _one(node, tag):
    return next((x[1:] for x in node if isinstance(x, list) and x[0] == tag), [])


def _xy(node, tag):
    return tuple(map(float, _one(node, tag)[:2]))


def _box(w, d, h, z):
    return cq.Workplane("XY", origin=(0, 0, z)).box(w, d, h, centered=(True, True, False))


def _group(items):
    return cq.Workplane(obj=cq.Compound.makeCompound([obj.val() for obj in items]))


@dataclass
class Footprint:
    x: float
    y: float
    angle: float
    data: list = field(repr=False)

    def place(self, shape):
        return shape.rotate((0, 0, 0), (0, 0, 1), self.angle).translate((self.x, self.y, 0))

    def pad_xy(self, pad):
        x, y = _xy(pad, "at")
        a = math.radians(self.angle)
        return (self.x + x * math.cos(a) + y * math.sin(a),
                self.y + x * math.sin(a) - y * math.cos(a))

    def fab_size(self):
        # Passive bodies use lines or rectangles, QFN and SOT bodies polygons.
        points = []
        for graphic in self.data:
            if isinstance(graphic, list) and graphic[0] in ("fp_line", "fp_rect", "fp_poly"):
                if _one(graphic, "layer") == ["B.Fab"]:
                    if graphic[0] == "fp_poly":
                        points.extend(tuple(map(float, p)) for p in _many(_one(graphic, "pts"), "xy"))
                    else:
                        points.extend(_xy(graphic, k) for k in ("start", "end"))
        if not points:
            raise ValueError(f"Missing B.Fab outline for {self.data[0]}")
        return tuple(max(a) - min(a) for a in zip(*points))


@dataclass
class Board:
    radius: float
    thickness: float
    holes: list
    hole_d: float
    mic: tuple
    mic_d: float
    usb: tuple
    leds: list
    footprints: dict = field(repr=False)

    def substrate(self):
        plate = cq.Workplane("XY").circle(self.radius).extrude(-self.thickness)
        bores = cq.Workplane("XY").pushPoints(self.holes).circle(self.hole_d / 2).extrude(-self.thickness)
        plate = plate.cut(bores).cut(cq.Workplane("XY").center(*self.mic).circle(self.mic_d / 2)
                                     .extrude(-self.thickness))
        jack = self.footprints["J1"]
        for pad in _many(jack.data, "pad"):
            drill = _one(pad, "drill")
            if drill:
                x, y = jack.pad_xy(pad)
                cut = cq.Workplane("XY").center(x, y)
                if drill[0] == "oval":
                    w, h = map(float, drill[1:])
                    cut = cut.slot2D(max(w, h), min(w, h), 90 if h > w else 0)
                else:
                    cut = cut.circle(float(drill[0]) / 2)
                plate = plate.cut(cut.extrude(-self.thickness))
        return plate

    def switch(self, press=0.0):
        if not 0 <= press <= 0.25:
            raise ValueError("Switch travel must be within 0…0.25 mm")
        case = _box(5.1, 5.1, 1.2, 0).edges("|Z").chamfer(0.55)
        plunger = cq.Workplane("XY", origin=(0, 0, 1.2)).circle(1).extrude(0.30 - press)
        return self.footprints["SW1"].place(case.union(plunger))

    def connector(self):
        # At Y=-34.65 the Fab outline reaches -38.30. Extend to -38.50
        # to also cover the v0.4 front face. The tongue is illustrative.
        jack = self.footprints["J1"]
        z = -self.thickness - 1.63
        shell = cq.Workplane("XY").box(8.94, 7.5, 3.26).edges("|Y").fillet(1.5)
        pocket = cq.Workplane("XY").box(8.34, 6.8, 2.66).edges("|Y").fillet(1.26)
        shell = shell.translate((0, 0.10, z)).cut(pocket.translate((0, 0.6, z)))
        tongue = cq.Workplane("XY").box(6.65, 5.9, 0.66).edges("|Z").fillet(0.25)
        return jack.place(shell), jack.place(tongue.translate((0, .15, z)))

    def parts(self, press=0.0):
        """Return component groups in assembly coordinates. Press is in mm."""
        fp = self.footprints
        led = _box(2, 2, .78, 0).edges("|Z").fillet(.10)
        lens = cq.Workplane("XY", origin=(0, 0, .78)).circle(.82).extrude(.06)
        cap = _box(1.0, .50, .55, 0)
        usb, tongue = self.connector()
        # The exposed portions of LED and capacitor lands clear the bodies.
        pads, back = [], []
        for ref, part in fp.items():
            if ref.startswith(("J", "TP")) and ref != "J1":
                for p in _many(part.data, "pad"):
                    w, h = _xy(p, "size")
                    land = (cq.Workplane("XY").circle(w / 2).extrude(.04) if p[2] == "circle"
                            else _box(w, h, .04, 0))
                    pads.append(land.translate((*part.pad_xy(p), -self.thickness - .04)))
            elif _one(part.data, "layer") == ["F.Cu"]:
                if ref.startswith(("D1", "C1")) and len(ref) == 4:
                    half = 1 if ref[0] == "D" else .5
                    for p in _many(part.data, "pad"):
                        x, y = _xy(p, "at")
                        w, h = _xy(p, "size")
                        exposed = abs(x) + w / 2 - half
                        tip = math.copysign(half + exposed / 2, x)
                        pads.append(part.place(_box(exposed, h, .04, 0).translate((tip, -y, 0))))
            elif ref not in ("J1", "U6") and "dnp" not in _one(part.data, "attr"):
                w, h = part.fab_size()
                # Estimated heights, with the microphone at its documented height.
                height = {"U7": .98, "U9": .55}.get(ref, 1.5 if ref[0] in "UQD" else min(h, 1.3))
                body = part.place(_box(w, h, height, -self.thickness - height))
                if ref == "U7":
                    port = cq.Workplane("XY").center(*self.mic).circle(self.mic_d / 2)
                    body = body.cut(port.extrude(-self.thickness - .3))
                back.append(body)
        module = _box(*fp["U6"].fab_size(), 3.3, -self.thickness - 3.3).edges("<Z").fillet(.3)
        return {
            "pcb": self.substrate(),
            "leds": _group(fp[f"D{i}"].place(led) for i in LED_IDS),
            "lenses": _group(fp[f"D{i}"].place(lens) for i in LED_IDS),
            "capacitors": _group(fp[f"C{i}"].place(cap) for i in LED_IDS),
            "switch": self.switch(press), "usb": usb, "usb_tongue": tongue,
            "module": fp["U6"].place(module), "electronics": _group(back), "pads": _group(pads),
        }


def load_board(path=PCB):
    tree = _read(Path(path))
    edges = [e for e in _many(tree, "gr_circle") if _one(e, "layer") == ["Edge.Cuts"]]
    if len(edges) != 1:
        raise ValueError("Expected one circular PCB outline")
    cx, cy = _xy(edges[0], "center")
    radius = math.dist((cx, cy), _xy(edges[0], "end"))
    thickness = float(_one(_one(tree, "general"), "thickness")[0])
    fp = {}
    for node in _many(tree, "footprint"):
        ref = next(v for k, v, *_ in _many(node, "property") if k == "Reference")
        x, y, *rotation = map(float, _one(node, "at"))
        if ref in fp:
            raise ValueError(f"Duplicate reference {ref}")
        fp[ref] = Footprint(x - cx, cy - y, rotation[0] if rotation else 0, node)
    front = {ref for ref, part in fp.items() if _one(part.data, "layer") == ["F.Cu"]
             and "dnp" not in _one(part.data, "attr")}
    expected = {"SW1", "H1", "H2", "H3", "H4"} | {f"{prefix}{i}" for prefix in "DC" for i in LED_IDS}
    if front != expected:
        raise ValueError(f"Review changed front population: {sorted(front ^ expected)}")
    if fp["J1"].angle % 360 != 180 or (fp["SW1"].x, fp["SW1"].y) != (0, 0):
        raise ValueError("The enclosure requires a south-facing J1 and a centred SW1")
    mounting = [fp[f"H{i}"] for i in range(1, 5)]
    holes = [h.pad_xy(_one(h.data, "pad")) for h in mounting]
    diameters = {float(_one(_one(h.data, "pad"), "drill")[0]) for h in mounting}
    if len(diameters) != 1:
        raise ValueError("Expected equal mounting-hole diameters")
    mic = fp["U7"]
    bore, = [p for p in _many(mic.data, "pad") if p[1] == "np_thru_hole"]
    leds = [(fp[f"D{i}"].x, fp[f"D{i}"].y) for i in LED_IDS]
    for point, ring in zip(leds, [34] * 36 + [24] * 24 + [15] * 16):
        if abs(math.hypot(*point) - ring) > .01:
            raise ValueError("LED rings changed since v0.4, review baffle positions")
    return Board(radius, thickness, holes, diameters.pop(), mic.pad_xy(bore),
                 float(_one(bore, "drill")[0]), (fp["J1"].x, fp["J1"].y), leds, fp)
