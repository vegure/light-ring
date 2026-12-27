# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Second pass over final STEP files, with no reliance on the scene view for Z datums."""

import json
import math
from hashlib import sha256
import cadquery as cq
import mount as m
from mount import shape, require, build
from interfaces import readback
from inspect_fit import no_overlap


def volume(obj):
    return sum(abs(s.Volume()) for s in obj.Solids())


def equal_cells(tray, variant, b):
    path = m.ORIGINAL / "output/step" / f"rear-{variant}.step"
    require(
        sha256(path.read_bytes()).hexdigest()
        == json.loads((m.ORIGINAL / "output/checks.json").read_text())["files_sha256"][
            "step/" + path.name
        ],
        "comparison file mismatch",
    )
    old = shape(cq.importers.importStep(str(path)))
    zones = {
        "above_both_nut_stops": shape(m.disc(42, -7.4999, 0.2)),
        "internal_to_cell_floor_except_bosses": shape(m.disc(37, -8.60, 0.2)).cut(
            shape(m.at_holes(m.disc(3.52, -9, 1), b))
        ),
    }
    # A 0.40 mm portion of each old hex recess is now solid around
    # the through-bore. Check the difference, do not ignore this slice.
    span = shape(m.disc(42, -7.90, -7.50))
    a, z = old.intersect(span), tray.intersect(span)
    added, removed = volume(z.cut(a)), volume(a.cut(z))
    expected = (math.sqrt(3) * 4.30**2 / 2 - math.pi * 1.35**2) * 0.40 * 4
    print(variant, "nut shoulders", added, removed, expected, flush=True)
    require(
        abs(added - expected) < 1.0e-5 and removed < 1.0e-5,
        "unexpected change in hex seat",
    )
    out = {"nut_shoulder_added_removed": [round(added, 6), round(removed, 6)]}
    for label, mask in zones.items():
        a, z = old.intersect(mask), tray.intersect(mask)
        require(min(volume(a), volume(z)) > 100, "empty selection")
        err = [volume(a.cut(z)), volume(z.cut(a))]
        print(label, err, flush=True)
        require(max(err) < 1.0e-5, variant + " " + label)
        out[label] = [round(x, 7) for x in err]
    return out


def read_assembly(variant, b):
    assembly = readback("light-ring-" + variant)
    parts = assembly.Solids()
    require(
        len(parts) == (873 if variant == "speaker" else 867), "wrong top-level assembly"
    )
    # Classify real re-imported hardware by the full axial signature, then
    # verify count, X/Y, shape volume and parallel support faces independently.
    sig = {
        "screws": (-10.70, 2.95),
        "spacers": (0.0, 0.50),
        "nuts": (-9.50, -7.90),
        "retainers": (-12.15, -12.00),
        "cushions": (3.00, 3.84),
    }
    targets = {key: [] for key in sig}
    for s in parts:
        box = s.BoundingBox()
        for k, (lo, hi) in sig.items():
            if max(abs(box.zmin - lo), abs(box.zmax - hi)) < 0.0001:
                targets[k].append(s)
    result = {}
    rebuilt = m.hardware(m.params(), b)
    for k, group in targets.items():
        require(len(group) == 4, k + " count: " + str(len(group)))
        centers = m.CENTERS if k == "cushions" else b.holes
        reference = shape(rebuilt[k]).Volume() / 4
        for pt in centers:
            member = min(group, key=lambda s: math.dist(s.Center().toTuple()[:2], pt))
            require(
                math.dist(member.Center().toTuple()[:2], pt) < 1.0e-4
                and member.isValid(),
                k + " axis",
            )
            require(abs(member.Volume() - reference) < 1.0e-4, "volume mismatch " + k)
        result[k] = dict(
            bodies=len(group),
            z_endpoints_mm=sig[k],
            one_volume_mm3=round(group[0].Volume(), 5),
        )
    actual = {k: cq.Compound.makeCompound(v) for k, v in targets.items()}
    for a, c, g in (
        ("screws", "retainers", 1.30),
        ("screws", "spacers", 0.25),
        ("screws", "nuts", 0.01),
    ):
        require(abs(actual[a].distance(actual[c]) - g) < 1.0e-4, "incorrect spacing")
    # The Ø2.02 internal nut bore is a no-thread visualization convention.
    return dict(
        solids=len(parts),
        groups=result,
        tip_to_seal_mm=1.3,
        nominal_gross_extension_mm=1.2,
    )


def responses():
    # Only a sensitivity calculation: four independent simply supported
    # strips spanning the pitch circle, no hoop load, link or inner-wall help.
    forces = []
    for pos, left, right in [
        (19.93, -50.0, 50.0),
        (109.93, 50.0, 130.0),
        (199.93, 130.0, 230.0),
        (289.93, 230.0, 310.0),
    ]:
        a, b = math.radians(pos - left) * 28.50, math.radians(right - pos) * 28.50
        inertia = 0.8 * 2.50**3 / 12.0

        def deflection(E):
            return round(0.0141 * a * a * b * b / (3 * E * inertia * (a + b)), 6)

        forces.append(
            dict(
                at_deg=pos,
                span_mm=round(a + b, 5),
                sag_1700_MPa_mm=deflection(1700.0),
                sag_600_MPa_mm=deflection(600.0),
            )
        )
    return dict(
        model="Simply supported unwrapped strips 0.8 by 2.5 at constant 14.1 mN per pad. Sensitivity only, ignores torsion, frame, adhesive and nonlinear foam.",
        cases=forces,
    )


def cradle_tests(b):
    tool = readback_tool("cradle")
    tray = readback("rear-vent")
    pack = m.hardware(m.params(), b)
    pcb = m.base.board_items(b)["pcb"]
    # Nominal and adverse combinations include the screw-to-board path.
    out = []
    for ax, sx, px in [
        (0.0, 0.0, 0.0),
        (0.20, -0.12, -0.04),
        (-0.20, 0.12, 0.04),
        (0.23, -0.14, -0.06),
    ]:
        holder = tool.translate((ax, 0, 0))
        screws = shape(pack["screws"]).translate((sx, 0, 0))
        nuts = shape(pack["nuts"]).translate((sx, 0, -0.40))
        board = pcb.translate((px, 0, 0))
        for x, y in (
            (screws, tray),
            (screws, board),
            (screws, holder),
            (nuts, tray),
            (nuts, holder),
        ):
            no_overlap(x, y, "offset reference")
        clash = volume(holder.intersect(tray))
        require((clash > 1.0e-5) == (abs(ax) > 0.20), "negative control")
        out.append(
            dict(
                shift_mm=[ax, sx, px],
                tool_to_shank_mm=round(screws.distance(holder), 6),
                board_to_shank_mm=round(screws.distance(board), 6),
                holder_tray_clash_mm3=round(clash, 7),
            )
        )
    return out


def readback_tool(key):
    file = m.HERE / "output/tools" / (key + ".step")
    h = json.loads((m.HERE / "output/aids.json").read_text())["files_sha256"][file.name]
    require(sha256(file.read_bytes()).hexdigest() == h, "tool changed")
    return shape(cq.importers.importStep(str(file)))


def main():
    b, _ = m.base.load_board()
    report = dict(variants={}, cradle=cradle_tests(b), pad_sag=responses())
    for k in m.rear.VARIANTS:
        tray = readback("rear-" + k)
        out = report["variants"][k] = read_assembly(k, b)
        out["symmetric_difference_vs_065_mm3"] = equal_cells(tray, k, b)
        print(k, out["solids"], out["symmetric_difference_vs_065_mm3"], flush=True)
    build.write_json(m.HERE / "output/proof.json", report)


if __name__ == "__main__":
    main()
