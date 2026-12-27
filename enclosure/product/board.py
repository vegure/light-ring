"""Extract mechanical datums and build a lightweight populated-board reference.

All dimensions in mm. The front copper is z=0, the microphone is on the back,
and +Y points towards 12 o'clock. No KiCad installation or external models needed.
The proxies cover package envelopes, selected lands and drilled mechanical
features. Solder fillets, traces, vias, cables and DNP bodies are omitted.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import math
from pathlib import Path
import re

import cadquery as cq


PCB = Path(__file__).resolve().parents[2] / "hardware" / "light-ring.kicad_pcb"
LED_IDS = range(101, 177)
PASSIVE_HEIGHTS = {"0402": .60, "0603": .90, "0805": 1.45}
CELL_LANDS = ("J2", "J3", "J4", "J5", "J13", "J14")
TERMINATION_HEIGHT = 1.50  # Trial limit above the battery and sensor pads
SPEAKER_OUTPUTS = (("J15", "9", "SPK_P"), ("J16", "10", "SPK_N"))
AMP_HEIGHT = .80  # ADI 21-0136, T1633-4 maximum package height


def _read(data, name):
    # Same S-expression grammar as hardware/scripts/gen_sch.py, without
    # importing that script's generator or changing sys.path.
    stack = [[]]
    for token in re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', data.decode("utf8")):
        if token == "(":
            stack.append([])
        elif token == ")":
            item = stack.pop()
            stack[-1].append(item)
        else:
            stack[-1].append(token.strip('"'))
    if len(stack) != 1 or not stack[0] or not stack[0][0] or stack[0][0][0] != "kicad_pcb":
        raise ValueError(f"Invalid KiCad board: {name}")
    return stack[0][0], sha256(data).hexdigest()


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

    def pad_bounds(self):
        """Axis-aligned pad extents. KiCad stores pad angles in board coordinates."""
        for pad in _many(self.data, "pad"):
            x, y = self.pad_xy(pad)
            w, h = _xy(pad, "size")
            angle = _one(pad, "at")[2:]
            a = math.radians(float(angle[0]) if angle else 0)
            c, s = abs(math.cos(a)), abs(math.sin(a))
            yield pad[0], x, y, (c * w + s * h) / 2, (s * w + c * h) / 2

    def height(self, ref, depth):
        """Body height before solder. Use estimates for unidentified packages."""
        for code, max_h in PASSIVE_HEIGHTS.items():
            if f"_{code}_" in self.data[0]:
                return max_h
        if self.data[0].endswith(":D_SOD-882"):
            return .50
        return {"U7": .98, "U9": .55}.get(ref, 1.5 if ref[0] in "UQD" else min(depth, 1.3))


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
    sha256: str

    def rear_land_gaps(self, area):
        """Conservative XY clearance to fitted parts, test points and wire lands."""
        for ref, fp in self.footprints.items():
            if _one(fp.data, "layer") != ["B.Cu"] or "dnp" in _one(fp.data, "attr"):
                continue
            for pin, x, y, dx, dy in fp.pad_bounds():
                gap_x = max(x - dx - area.xmax, area.xmin - x - dx, 0)
                gap_y = max(y - dy - area.ymax, area.ymin - y - dy, 0)
                yield math.hypot(gap_x, gap_y), f"{ref}.{pin}"

    def cell_lands(self):
        for ref in CELL_LANDS:
            fp = self.footprints.get(ref)
            if not fp or _one(fp.data, "layer") != ["B.Cu"]:
                raise ValueError(f"Expected rear {ref} for the battery and two cell probes")
            (_, x, y, dx, dy), = fp.pad_bounds()
            yield ref, x, y, dx, dy

    def speaker_lands(self):
        """Locate the rear wire terminations and verify their polarity against U15."""
        amp = self.footprints.get("U15")
        if (not amp or _one(amp.data, "layer") != ["B.Cu"] or "dnp" in _one(amp.data, "attr")
                or amp.fab_size() != (3, 3)):
            raise ValueError("Expected fitted rear 3 × 3 mm U15 on the integrated board")
        nets = {p[0]: _one(p, "net") for p in _many(amp.data, "pad") if p[0]}
        for ref, pin, net in SPEAKER_OUTPUTS:
            fp = self.footprints.get(ref)
            if not fp or _one(fp.data, "layer") != ["B.Cu"]:
                raise ValueError(f"Expected rear {ref} for the speaker pair")
            pad, = _many(fp.data, "pad")
            if (nets.get(pin) != [net] or _one(pad, "net") != [net]
                    or set(_one(pad, "layers")) != {"B.Cu", "B.Mask"}
                    or pad[1:3] != ["smd", "rect"] or _xy(pad, "size") != (2, 2)):
                raise ValueError(f"Review {ref} wire pad and polarity against U15.{pin} ({net})")
            (_, x, y, dx, dy), = fp.pad_bounds()
            yield ref, x, y, dx, dy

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
        # to also cover the nominal front face. The tongue is illustrative.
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
        cap = _box(1.0, .50, PASSIVE_HEIGHTS["0402"], 0)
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
            elif ref not in ("J1", "U6", "U15") and "dnp" not in _one(part.data, "attr"):
                w, h = part.fab_size()
                height = part.height(ref, h)
                body = part.place(_box(w, h, height, -self.thickness - height))
                if ref == "U7":
                    port = cq.Workplane("XY").center(*self.mic).circle(self.mic_d / 2)
                    body = body.cut(port.extrude(-self.thickness - .3))
                back.append(body)
        module = _box(*fp["U6"].fab_size(), 3.3, -self.thickness - 3.3).edges("<Z").fillet(.3)
        amp = _box(*fp["U15"].fab_size(), AMP_HEIGHT, -self.thickness - AMP_HEIGHT)
        joint_z = -self.thickness - .04 - TERMINATION_HEIGHT
        joints = _group(_box(2 * dx, 2 * dy, TERMINATION_HEIGHT, joint_z).translate((x, y, 0))
                        for _, x, y, dx, dy in self.cell_lands())
        return {
            "pcb": self.substrate(),
            "leds": _group(fp[f"D{i}"].place(led) for i in LED_IDS),
            "lenses": _group(fp[f"D{i}"].place(lens) for i in LED_IDS),
            "capacitors": _group(fp[f"C{i}"].place(cap) for i in LED_IDS),
            "switch": self.switch(press), "usb": usb, "usb_tongue": tongue,
            "module": fp["U6"].place(module), "electronics": _group(back), "pads": _group(pads),
            "power_amp": fp["U15"].place(amp),
            "cell_terminations": joints,
        }


def load_board(path=PCB):
    return board_from_bytes(Path(path).read_bytes(), str(path))


def board_from_bytes(data, name="light-ring.kicad_pcb"):
    """Parse an in-memory board, including a verified member of a ZIP archive."""
    tree, digest = _read(data, name)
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
            raise ValueError("Review baffle positions after a change to the LED rings")
    board = Board(radius, thickness, holes, diameters.pop(), mic.pad_xy(bore),
                  float(_one(bore, "drill")[0]), (fp["J1"].x, fp["J1"].y), leds, fp,
                  digest)
    list(board.speaker_lands())
    return board
