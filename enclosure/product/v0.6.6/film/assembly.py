"""All rigid and compliant poses use the LED-side PCB datum, in millimetres."""

from hashlib import sha256
from math import atan2, hypot, radians, pi
from pathlib import Path
import json

from gfx import Studio, PACK, FEET, LID, TOOL, radial, smooth

LOCK_ORDER = (0, 3, 1, 2)  # Quadrants, in diagonal sequence when USB-C is down
PAD_ORDER = (0, 1, 3, 2)
PITCH = 0.40
FLOAT = 0.40
FIRST = 2.40
TRAVEL = 0.16
TIP = 0.48
LIMIT = 0.92
RAISE = 0.32
PICKS = (91, 233, 334)
TABS = (100, 242, 343)
FOAM = 19.93
FASTENER = -50
SOUND = -110
CUTS = {
    "bolt": (
        FASTENER,
        0.071,
        2.92,
        {"rear", "pcb", "baffle", "upper", "spacers", "nuts", "screws", "retainers", "front"},
    ),
    "foam": (FOAM, 0.049, 2.22, {"front", "pcb", "baffle", "upper", "cushions"}),
    "hook": (TABS[0], 0.103, 3.5, {"rear", "front", "pcb"}),
    "slot": (PICKS[0], 0.053, 1.63, {"rear", "front", "pcb"}),
    "sound": (SOUND, 0.021, 1.5, {"baffle", "upper", "front", "tube", "pcb"}),
}


def deflect(gap):
    return max(0.0, min(0.26 + gap, 0.43, 1.28 - gap))


def opening(insertion):
    return min(RAISE, max(0.0, 0.8 * (insertion - 0.40)))


def bolt_pose(turns):
    # Ideal lead only. First take up 2.4 mm to head contact, then draw
    # the still-loose nut back up the remaining 0.4 to its shoulder.
    feed = turns * PITCH
    return max(0.0, FIRST - feed), min(0.0, feed - FIRST - FLOAT) if feed >= FIRST else -FLOAT


def check(src, fixtures):
    root = Path(__file__).resolve().parents[1] / "output"

    def data(k):
        return json.loads((root / (k + ".json")).read_text())

    meta = json.loads((src / "scene.json").read_text())
    lock, static, motion, aids = meta["lock"], data("checks"), data("motion"), data("aids")
    hashes = {p.stem: sha256(p.read_bytes()).hexdigest() for p in src.glob("*.stl")}
    assert (
        meta["mechanical_version"] == "0.6.6"
        and meta["pcb_version"] == "0.6.2"
        and meta["variant"] == "vent"
    )
    assert len(hashes) == 35 and hashes == motion["scene_hashes"]["vent"] and static["lock"] == lock
    assert motion["variants"]["vent"]["blocks"] == 0
    assert len(meta["holes"]) == 4 and len(meta["leds"]) == 76 and meta["thickness"] == 1.6
    assert all(
        abs(hypot(x, y) - (34 if i < 36 else 24 if i < 60 else 15)) < 0.003
        for i, (x, y) in enumerate(meta["leds"])
    )
    assert lock["angles_deg"] == list(TABS) and lock["pry_angles_deg"] == list(PICKS)
    assert lock["tie_angles_deg"] == [19.93, 109.93, 199.93, 289.93]
    assert (
        lock["screw_pitch_mm"] == PITCH and lock["screw_tip_z_mm"] == -10.70 and lock["nut_z_mm"] == -7.90
    )
    assert lock["washer_od_id_t_mm"] == [5.0, 2.5, 0.5] and lock["screw_length_mm"] == 12.0
    assert lock["foam_compressed_mm"] == 0.84 and lock["foam_thickness_mm"] == 1.0
    assert (
        motion["contact"]["upper_travel_mm"] == TRAVEL
        and motion["contact"]["driver"]["gap_to_baffle_mm"] > 0
    )
    assert aids["variants"]["vent"]["seated_nut_end_gap_mm"] == FLOAT
    assert (
        aids["tip_mm"] == [3.6, TIP] and aids["max_reach_mm"] == LIMIT and aids["nominal_raise_mm"] == RAISE
    )
    for e in aids["strokes"]:
        assert abs(e["lift_mm"] - opening(e["radial_in_mm"])) < 1e-5
        assert abs(e["cam_mm"] - deflect(e["lift_mm"])) < 1e-5
    for e in motion["contact"]["states"]:
        assert abs(e["deflection_mm"] - deflect(e["cover_lift_mm"])) < 1e-5
    for i in range(701):
        turns = i / 100
        top, nut = bolt_pose(turns)
        assert 0 <= top <= FIRST and -FLOAT - 1e-6 <= nut <= 0
        assert abs(lock["nut_z_mm"] + nut - (lock["screw_tip_z_mm"] + top) - turns * PITCH) < 1e-6
    # These are the in-situ fixture STLs, not the printing-bed transforms.
    for name, digest in [
        ("cradle", "501296dd48587e8af215a65543abe6bd62ff8c3d978d59f839dea17ce2ff147d"),
        ("lift", "ca397d046b99e7eb4652ed17d0b1fef1b7c2d854f4f9fe056194d5390744f144"),
    ]:
        assert sha256((fixtures / (name + ".stl")).read_bytes()).hexdigest() == digest, name
    print(
        f"Validated {len(hashes)} CAD groups, 2 tools, {len(aids['strokes'])} wedge and "
        f"{len(motion['contact']['states'])} flex poses, 701 screw states",
        flush=True,
    )
    return meta


def studio(src, fixtures, ss, lib=None):
    meta = check(src, fixtures)
    lock = meta["lock"]
    half = 0.5 * lock["clip_width_mm"] + 0.001
    pivots = {
        "front": tuple(
            v
            for a in TABS
            for v in (
                radians(a),
                37.0,
                39.0,
                -half,
                half,
                -5.63,
                lock["arm_root_z_mm"],
                lock["arm_neck_z_mm"],
            )
        )
    }
    obj = Studio(src, fixtures, CUTS, pivots, ss, lib)
    if obj.triangles != 474122 or len(obj.board) != 17:
        raise ValueError((obj.triangles, obj.board))
    return obj


def lid(s, gap):
    s.flex = (0.26 - deflect(gap),) * 3
    s.add(LID, gap)


def top(s, gap=0.0, loose=0.0, tube=True):
    rise = min(TRAVEL, gap)
    s.pad_scale = (0.84 + rise) / 0.84
    s.add(("upper", "cushions"), rise + loose)
    if tube:
        s.add("tube")


def base(s, supported=True, drop=-FLOAT):
    s.add("rear")
    s.add("nuts", drop)
    if supported:
        s.add("cradle")


def lower(s):
    s.add("rear")
    s.add(PACK)
    s.add(s.board)
    s.add(("spacers", "baffle"))


def locked(s, sealed=True):
    lower(s)
    s.add(("nuts", "screws"))
    if sealed:
        s.add("retainers")
        s.add(FEET)


def complete(s, gap=0.0):
    locked(s)
    top(s, gap)
    lid(s, gap)


def explode(s, f=1.0):
    """Display spacing. No fastener goes through the upper ring."""
    s.add(("rear", "nuts"), -23 * f)
    s.add(PACK, -10 * f)
    s.add(s.board)
    s.add("spacers", 5 * f)
    s.add("baffle", 10 * f)
    s.add("screws", 16 * f)
    top(s, 29 * f, 21 * f, False)
    s.add("tube", 21 * f)
    lid(s, 38 * f)


def screw(s, q, turns, raise_by=0.0, tool=None, sliced=False):
    height, nut = bolt_pose(turns)
    a = -2 * pi * turns if not sliced else 0.0
    s.add("screws", height + raise_by, quadrant=q, rotate=a)
    s.add("nuts", nut, quadrant=q)
    if tool is not None:
        x, y = s.holes[q]
        s.add(TOOL, height + raise_by + tool, x, y, rotate=a + atan2(y, x))
    return height + raise_by, nut


def tools(s, insertion):
    for i, deg in enumerate(PICKS):
        x, y, _ = radial(deg, LIMIT - insertion, 0)
        s.add(f"pick{i}", 0, x, y, rotate=radians(deg))


def stagger(u, i, delay=0.125):
    return smooth(u, i * delay, 1 - (3 - i) * delay)
