"""Produce four optional SLA trim sizes of the lower frame, one used at a time.

Only the four horizontal support lands change. The screws, adhesive side
of the pads, upper ring and board stay at the nominal assembly datums.
"""

from hashlib import sha256
import cadquery as cq
import trimesh
import mount as m
from mount import build, shape, require
from inspect_fit import no_overlap


def volume(obj):
    return sum(abs(s.Volume()) for s in obj.Solids())


def variant(folder, b, delta, reference, upper, hard, lid):
    name = "baffle-" + ("up" if delta > 0 else "down") + str(round(100 * abs(delta)))
    z = round(m.PAD_Z + delta, 4)
    model = shape(m.lower(b, z))
    require(model.isValid() and len(model.Solids()) == 1, name)
    step = folder / (name + ".step")
    stl = step.with_suffix(".stl")
    model.exportStep(str(step))
    data = dict(
        delta_mm=delta,
        land_z_mm=z,
        height_from_bed_mm=round(z - m.PLANE, 4),
        step=build.step_check(step, model),
        stl=build.print_mesh(name, model, stl),
    )
    trial = shape(cq.importers.importStep(str(step)))
    # Compare against the newly exported nominal STEP rather than another
    # in-memory shape. Only the neighbourhood of the four saddles can differ.
    outer = shape(m.at_pads(2.401, min(m.PAD_Z, z) - 0.001, max(m.PAD_Z, z) + 0.001))
    extra = trial.cut(reference) if delta > 0 else reference.cut(trial)
    inverse = reference.cut(trial) if delta > 0 else trial.cut(reference)
    require(
        volume(extra) > 4 * 12 * abs(delta) and volume(inverse) < 1.0e-5,
        "direction of trim",
    )
    leftover = volume(extra.cut(outer))
    require(leftover < 1.0e-5, "trim changed more than four seats")
    data.update(
        changed_mm3=round(volume(extra), 6), outside_four_seats_mm3=round(leftover, 8)
    )
    for obj in (upper, hard, lid):
        no_overlap(trial, obj, name)
    gauge = shape(m.at_pads(2.0, z, m.TOP_BASE))
    for obj, dz in [(upper, 0.05), (trial, -0.05)]:
        no_overlap(obj, gauge, "pad seat")
        require(
            abs(
                volume(gauge.translate((0, 0, dz)).intersect(obj))
                - 4 * 3.141592653589793 * 2.0**2 * 0.05
            )
            < 0.0001,
            "seat area",
        )
    data["space_at_nominal_closure_mm"] = round(m.TOP_BASE - z, 5)
    data["unchanged_gap_to_upper_mm"] = round(upper.distance(trial), 5)
    require(data["unchanged_gap_to_upper_mm"] == 0.50, "lost interlock window")
    mesh = trimesh.load_mesh(stl)
    require(mesh.is_volume and mesh.body_count == 1, "trim mesh")
    data["pad_compression_at_2_mm_pct"] = round(100 * (1 - (m.TOP_BASE - z) / 2.0), 4)
    return name, data


def generate(out, b):
    def readback(key):
        path = out / "step" / (key + ".step")
        return shape(cq.importers.importStep(str(path)))

    nominal, upper, front = map(readback, ["baffle", "upper", "front"])
    hard = shape(
        m.at_holes(
            m.disc(1.9, m.EAR, m.EAR + 1.80).union(m.disc(1, m.EAR - m.SCREW, m.EAR)), b
        )
    )
    folder = out / "adjust"
    result = {
        "variants": {},
        "note": "One trim per assembly. Each requires a new measurement of the assembled part.",
    }
    for delta in (-0.20, -0.10, 0.10, 0.20):
        key, meta = variant(folder, b, delta, nominal, upper, hard, front)
        result["variants"][key] = meta
    result["files_sha256"] = {
        f.name: sha256(f.read_bytes()).hexdigest()
        for f in sorted(folder.glob("baffle-*"))
    }
    return result
