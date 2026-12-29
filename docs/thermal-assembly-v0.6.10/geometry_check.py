"""Check that the thermal mesh is the released sealed assembly and four-layer PCB."""

import csv
from zipfile import ZipFile
from hashlib import sha256
import json
from math import isclose
import numpy as np
from config import HERE, MODEL
from prepare import check_inputs


def check():
    root = HERE.parents[1]
    out = root / "enclosure/product/v0.6.10/output"
    cad = json.loads((out / "checks.json").read_text())
    geo = json.loads((HERE / "inputs/geometry.json").read_text())
    assert cad["variant"] == MODEL["case"]["variant"] == "closed" and geo["vents"] == []
    assert (
        cad["mechanical_version"] == geo["version"] == "0.6.10"
        and cad["pcb_version"] == "0.6.10"
    )
    names = cad["scene_sha256"]
    assert not any(
        x + ".stl" in names
        for x in ("copper", "rim_seat", "rim_bond", "cu_finish", "cu_barrier")
    )
    for k, v in geo["assembly_sha256"].items():
        assert names[("rear" if k == "rear-closed" else k) + ".stl"] == v, k
    for key in (
        "stl/rear-closed.stl",
        "step/rear-closed.step",
        "step/light-ring-closed.step",
        "step/pcb-v0.6.10.step",
    ):
        assert (
            sha256((out / key).read_bytes()).hexdigest() == cad["files_sha256"][key]
        ), key
    assembly = json.loads((out.parent / "assembly-D.json").read_text())
    assert sha256((out / "checks.json").read_bytes()).hexdigest() == assembly["cad_checks_sha256"]
    locked = assembly["locked_sources"]
    pcb = "hardware/light-ring.kicad_pcb"
    assert assembly["variant"] == "v0.6.10-D"
    assert locked == cad["locked_sources"] and pcb in locked
    assert len(locked) == 4
    # The historical tag is provenance only. Qualify the same measured spot
    # locations under the current path, D placements and versioned core.
    tags = HERE / "inputs"
    prior, current = tags / "tag-archive.json", tags / "tag.json"
    assert sha256(prior.read_bytes()).hexdigest() == assembly["original_tag_sha256"]
    assert sha256(current.read_bytes()).hexdigest() == assembly["current_tag_sha256"]
    allowed = json.loads(prior.read_text())
    cpl = "hardware/lceda/verification/placements.csv"
    assert cad["source"]["placements_sha256"] == locked[cpl]
    allowed[cpl] = locked[cpl]
    allowed["docs/power-v0.6.10/spots.json"] = allowed.pop(
        "docs/power-v0.6.2/spots.json"
    )
    assert assembly["core_sha256"].keys() == {
        "src/power.c", "src/sense.c", "include/lr/sense.h"
    }
    for name, expected in assembly["core_sha256"].items():
        allowed["firmware/components/core/" + name] = expected
    assert json.loads(current.read_text()) == allowed
    for k, tag in locked.items():
        # The public repository retains the early KiCad prototype at the root.
        # Verify the exact CAD datum inside the frozen pre-migration archive.
        archive = root / "hardware/lceda/baseline/LightRing-v0.6-KiCad.zip"
        if k == pcb:
            assert archive.is_file() and not archive.is_symlink()
            with ZipFile(archive) as z:
                assert sha256(z.read("light-ring.kicad_pcb")).hexdigest() == tag, k
        else:
            assert (root / k).is_file() and not (root / k).is_symlink(), k
            assert sha256((root / k).read_bytes()).hexdigest() == tag, k
    assert cad["printed"]["rear-closed"]["stl"]["watertight"]
    assert cad["assemblies"]["light-ring-closed"]["valid"]
    assert geo["floor_mm"] == 3.4 and MODEL["mount"]["floor_z_mm"] == -8.6
    assert geo["geometry"]["edge_angles_deg"] == MODEL["mount"]["arcs"]
    assert MODEL["desk"]["gap"] == 0.5 and MODEL["desk"]["foot_mm"] == 1.0
    assert geo["geometry"]["table_z_mm"] == -12.5
    assert (
        sorted([abs(x), abs(y)] for x, y in geo["geometry"]["feet"])
        == [[28.0, 16.0]] * 4
    )
    for k in range(1, 5):
        a, b = geo["bounds_mm"][f"foot_{k}"]
        assert np.allclose(np.subtract(b, a), [8, 8, 1], atol=0.015) and a[-1] == -12.5
    b = MODEL["pack"]
    lo, hi = np.array(geo["bounds_mm"]["battery"])
    assert np.allclose(hi - lo, [b["length_mm"], b["width_mm"], b["thickness_mm"]])
    assert np.allclose((lo + hi) / 2, geo["geometry"]["cell_center_xyz_mm"])
    assert isclose(hi[-1] + b["film_mm"] + 0.65, -1.6, abs_tol=1e-6)
    assert isclose(lo[-1] - MODEL["mount"]["base"], -8.6)
    assert all(
        name in geo["assembly_sha256"]
        for name in (
            "cell_bond",
            "insulator",
            "ntc_10k",
            "ntc_100k",
            "edge_1",
            "edge_2",
            "edge_3",
            "edge_4",
        )
    )
    assert MODEL["pcb"]["copper_um"] == [35, 17.5, 17.5, 35]
    with (HERE / "reference/edge.csv").open() as f:
        links = list(csv.DictReader(f))
    ref = next(r for r in links if r["id"].endswith("-ref") and r["lap"] == "True")
    assert isclose(
        float(ref["extra_mW_K"]) / 1000, MODEL["mount"]["extra_edge"], abs_tol=1e-9
    )
    for n in (70, 84, 112):
        with np.load(HERE / f"inputs/thermal-{n}.npz") as q:
            assert q["frac"].shape == (5, n, n) and int(q["sub"]) == 6
            assert not any(
                k.startswith(("cu_", "rim_bond", "rim_seat", "copper_"))
                for k in q.files
            )
            a = (84 / n) ** 2
            rear = q["rear-closed_mm"]
            assert isclose(
                rear.sum() * a, geo["volume_mm3"]["rear-closed"], rel_tol=1e-8
            )
            assert isclose(
                q["cell_bond_mm"].sum() * a,
                geo["volume_mm3"]["cell_bond"],
                rel_tol=1e-8,
            )
            assert np.min(q["closed_face"][q["bond"] > 0]) == 1
            assert isclose(q["frac"][0].sum() * a, 4237.15375, rel_tol=1e-6)
            print(
                n,
                "grid • rear mm³",
                round(rear.sum() * a, 2),
                "• tape mm²",
                round(q["bond"].sum() * a, 2),
            )
    print(
        len(geo["assembly_sha256"]),
        "registered meshes. Closed resin floor, four edge links, low feet and PCB consistent.",
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    check_inputs()
    check()
