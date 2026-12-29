# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2","trimesh==5.2.6","numpy<2.3","scipy"]
# ///
"""Optional service aids. These are never left inside a product.

All positions refer to the assembled part. Reimport the STEP tools, then
check against the three actual trays and the stepped cover. No tool loads
or tilted removal are inferred from this straight, synchronous path.
"""

from hashlib import sha256
from dataclasses import replace
from pathlib import Path
import json
import tempfile
import cadquery as cq
import mount as m
from mount import base, rear, shape, require, build
from inspect_fit import no_overlap

OUT = m.HERE / "output"
F = m.FLOOR


def fork():
    # The lower face rides the flat rear rim. The step outside the product
    # is the depth stop. Print on a side so the short taper is in the XY plane.
    return m.radial(
        [
            (41.08, 0.0),
            (42.0, 0.0),
            (42.0, -1.55),
            (43.5, -1.55),
            (44.75, -2.8),
            (55.4, -2.8),
            (56.4, -1.8),
            (56.4, 1.8),
            (55.4, 2.8),
            (44.75, 2.8),
            (43.67, 1.72),
            (41.88, 1.72),
            (41.08, 1.08),
        ],
        1.8,
    )


def cradle(b):
    # Do not install feet or films before using the auxiliary support.
    plate = m.ring(28.5, 4.25, F - 2.0, F)
    flat = m.box(10.0, 4.0, F - 2.1, F + 0.10, (0.0, -33.1))
    # Round Ø5 x Ø3 sleeves enter the wider recess below the anti-rotation hex.
    land = m.disc(m.CRADLE_OD / 2, F - 0.1, F + m.CRADLE)
    shaft = m.disc(m.CRADLE_ID / 2, F - 2.1, F + m.CRADLE + 0.15)
    return plate.cut(flat).union(m.at_holes(land, b)).cut(m.at_holes(shaft, b))


def write(folder, key, solid, deg):
    path = folder / (key + ".step")
    src = shape(solid)
    require(src.isValid() and len(src.Solids()) == 1, key)
    src.exportStep(str(path))
    steptest = build.step_check(path, src)
    solid = shape(cq.importers.importStep(str(path)))
    model = solid.rotate((0, 0, 0), (1, 0, 0), deg) if deg else solid
    bed = build.bounds_of(model)
    model = model.translate((-(bed.xmin + bed.xmax) / 2, -(bed.ymin + bed.ymax) / 2, 0))
    mesh = build.print_mesh(key, model, folder / (key + ".stl"))
    mesh["print_rotate_x_deg"] = deg
    return solid, dict(step=steptest, stl=mesh)


def clearance(tool, holder, p, b):
    raw = m.hardware(p, b)
    bolts, nuts = [shape(raw[k]) for k in ("screws", "nuts")]
    drop = round(m.NUT_Z - p.nut_h - F - m.CRADLE, 5)
    lower_nuts = nuts.translate((0, 0, -drop))
    trial = {}
    picks = shape(m.triple(cq.Workplane(obj=tool), m.PICKS))
    for variant in rear.VARIANTS:
        tray = shape(cq.importers.importStep(str(OUT / f"step/rear-{variant}.step")))
        require(tray.distance(holder) < 1.0e-6, "cradle does not sit on base")
        no_overlap(tray, holder, "holder and tray")
        no_overlap(tray, lower_nuts, "nut start fit")
        no_overlap(holder, nuts, "nut seat")
        no_overlap(holder, lower_nuts, "nut start")
        no_overlap(holder, bolts, "screw tip")
        no_overlap(tray, picks, "pry stop")
        gap = holder.distance(nuts)
        end = holder.distance(bolts)
        require(
            abs(gap - drop) < 1.0e-5
            and end > 0.499
            and holder.distance(lower_nuts) < 1e-6,
            "tool/screw witness",
        )
        # A 0.1 deeper tool must break the physical stop.
        too_far = shape(
            m.triple(cq.Workplane(obj=tool.translate((-0.1, 0, 0))), m.PICKS)
        )
        fail = too_far.intersect(tray).Volume()
        require(fail > 0.1, "missing stop")
        obstruction = holder.intersect(shape(raw["retainers"])).Volume()
        require(obstruction > 0.01, "fixture should be incompatible with film")
        # Both signs from the independent counterexample. All directions
        # can move a little. At ±0.2 the useful limit depends on nut yaw.
        adverse = []
        for offset in (-0.20, 0.20):
            sign = offset / abs(offset)
            fixture = holder.translate((offset, 0, 0))
            shank = bolts.translate((-0.12 * sign, 0, 0))
            nut = lower_nuts.translate((-0.12 * sign, 0, 0))
            for a, v in [
                (fixture, tray),
                (shank, tray),
                (nut, tray),
                (fixture, nut),
                (fixture, shank),
            ]:
                no_overlap(a, v, "opposed cradle offset")
            gap_now = fixture.distance(shank)
            require(gap_now > 0.1799, "driver bore at adverse alignment")
            adverse.append([offset, -0.12 * sign, round(gap_now, 6)])
        trial[variant] = dict(
            collar_od_mm=m.CRADLE_OD,
            relief_d_mm=m.CRADLE_ID,
            thinnest_collar_mm=(m.CRADLE_OD - m.CRADLE_ID) / 2,
            opposed_test_fixture_screw_gap_mm=adverse,
            projection_mm=m.CRADLE,
            seated_nut_end_gap_mm=round(gap, 5),
            radial_to_shank_mm=round(end, 5),
            forced_past_stop_mm3=round(fail, 5),
            holder_vs_film_mm3=round(obstruction, 5),
        )
    skin = m.front_blank(p, b)
    states = []
    # All 3 tools are advanced in small equal amounts. The 1.40 mm-deep
    # notch floor rides the ramp at the leading exterior edge. The rest
    # of the printed body never enters the device.
    for q in (
        1.1,
        0.92,
        0.8,
        0.70,
        0.6,
        0.53,
        0.52,
        0.5,
        0.45,
        0.4,
        0.35,
        0.30,
        0.25,
        0.20,
        0.15,
        0.12,
        0.10,
        0.05,
        0.0,
    ):
        h = max(0.0, min(0.32, 0.8 * (0.52 - q)))
        forks = shape(m.triple(cq.Workplane(obj=tool.translate((q, 0, 0))), m.PICKS))
        lid = shape(m.front(skin, m.lift(h))).translate((0, 0, h))
        no_overlap(lid, forks, "three-point lift")
        no_overlap(tray, forks, "sliding on rear")
        stop = lid.distance(forks)
        if h > 0:
            require(stop < 1.0e-6, "no contact on taper")
        states.append(
            dict(
                radial_in_mm=round(0.92 - q, 3),
                lift_mm=round(h, 4),
                cam_mm=round(m.lift(h), 4),
            )
        )
    bare = shape(m.front(skin, m.SET))
    force = bare.intersect(picks).Volume()
    require(force > 0.02, "tool should lift the front")
    return dict(
        variants=trial,
        strokes=states,
        full_travel_against_seated_lid_mm3=round(force, 6),
        tip_mm=[3.6, 1.08],
        max_reach_mm=0.92,
        nominal_raise_mm=0.32,
        limit="Parallel manual operation only. Three pieces. Fillet, pressure, damage and sliding friction are not modeled.",
    )


def try_button(tmp, p, b, short):
    """Optional reversible trim sizes. Never modelled as a change to the switch."""
    name = "button-long10" if short == 0.0 else "button-short10"
    knob = m.parts._button(replace(p, cap_delta=-short))
    part, data = write(tmp, name, knob, 180)
    ref = shape(m.hardware(p, b)["screws"])
    down = shape(b.switch(press=0.25))
    cover = shape(cq.importers.importStep(str(OUT / "step/front.step")))
    envelope = shape(m.lower(b))
    require(
        abs(part.distance(shape(b.switch(press=0.0))) - short) < 1.0e-5, "stem trim"
    )
    for q in (0.0, 0.15):
        for h in (0.0, short, short + 0.125, short + 0.25):
            k = part.translate((q, 0, -h))
            sw = shape(b.switch(press=max(0.0, h - short)))
            for other in (cover, ref, envelope, sw):
                no_overlap(k, other, "alternate button")
        require(
            part.translate((q, 0, -(0.25 + short))).distance(down) < 1.0e-6,
            "switch not reached",
        )
    data["shorter_stem_mm"] = short
    data["nominal_travel_with_gap_mm"] = round(0.25 + short, 2)
    data["offset_check_mm"] = 0.15
    return name, data


def fixtures(folder, b):
    folder.mkdir(parents=True, exist_ok=False)
    for name, tool in [("cradle", cradle(b)), ("lift", fork())]:
        build.save_mesh(shape(tool), folder / f"{name}.stl")


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--fixtures",
        type=Path,
        help="also save unrotated tool meshes at the assembly datum",
    )
    args = ap.parse_args()
    p = m.params()
    b, _ = base.load_board()
    if args.fixtures:
        fixtures(args.fixtures, b)
    with tempfile.TemporaryDirectory(dir=OUT) as dr:
        tmp = Path(dr)
        wedge, first = write(tmp, "lift", fork(), 90)
        rest, second = write(tmp, "cradle", cradle(b), 0)
        audit = clearance(wedge, rest, p, b)
        audit["pieces"] = {"lift": first, "cradle": second}
        audit["optional_buttons"] = dict(
            try_button(tmp, p, b, short) for short in (0.0, 0.20)
        )
        audit["files_sha256"] = {
            f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(tmp.glob("*"))
        }
        target = OUT / "tools"
        target.mkdir(exist_ok=True)
        for f in sorted(tmp.glob("*")):
            f.replace(target / f.name)
        (OUT / "aids.json").write_text(
            json.dumps(audit, indent=2, allow_nan=False) + "\n"
        )
        print(audit["variants"], audit["strokes"][-1])


if __name__ == "__main__":
    main()
