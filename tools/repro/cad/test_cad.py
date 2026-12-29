"""Negative controls for the CAD release gates. No CAD files are created."""

from pathlib import Path
import runpy
import sys
import unittest
from types import SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CLI = runpy.run_path(str(HERE / "build.py"))
sys.path[:0] = [str(CLI["DESIGN"]), str(CLI["PRODUCT"])]
import verify  # noqa: E402


def sample_step(x="0.0", sequence="21", palette="1.0", second="2", ref="1"):
    # Minimal entity stream for testing the comparator independently from OCCT.
    body = f"""ISO-10303-21;
HEADER;
FILE_NAME('unit','{sequence}');
ENDSEC;
DATA;
#1 = CARTESIAN_POINT('',({x},0.,0.));
#2 = CARTESIAN_POINT('',(1.,0.,0.));
#3 = NEXT_ASSEMBLY_USAGE_OCCURRENCE('{sequence}','','',#1,#{second},$);
#4 = MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(#5),#3);
#5 = STYLED_ITEM('color',(#6),#{ref});
#6 = COLOUR_RGB('',{palette},0.,0.);
ENDSEC;
END-ISO-10303-21;
"""
    return SimpleNamespace(name="unit.step", read_bytes=lambda: body.encode())


class ComparatorTest(unittest.TestCase):
    def test_output_isolation(self):
        for unsafe in (Path("local"), HERE, HERE / "new-run", HERE / "../cad/build.py"):
            with self.subTest(str(unsafe)), self.assertRaises(ValueError):
                CLI["destination"](unsafe)

    def test_numeric_counter_and_roundoff(self):
        result = verify.step_equivalence(sample_step("2.E-17", "4"), sample_step())
        self.assertEqual(result["colour_groups"], 1)
        self.assertLessEqual(result["max_abs_scalar_delta"], 2.1e-17)

    def test_step_mutations(self):
        for changed in (
            dict(x="0.001"),
            dict(second="1"),
            dict(palette="0.5"),
            dict(ref="2"),
        ):
            with self.subTest(changed), self.assertRaises(ValueError):
                verify.step_equivalence(sample_step(**changed), sample_step())

    def test_history(self):
        meta = verify.read(verify.FROZEN / "checks.json")
        self.assertEqual(verify.history(meta)["unchanged"], 46)
        for key in ("upper.stl", "copper.stl"):
            with self.subTest(key), self.assertRaises(ValueError):
                altered = dict(meta["scene_sha256"])
                altered[key] = "0" * 64
                verify.history(dict(meta, scene_sha256=altered))
        with self.assertRaises(ValueError):
            verify.history(dict(meta, cell_leads={}))

    def test_all_42_inherited_parts_map_to_original_bytes(self):
        frozen = verify.read(verify.FROZEN / "checks.json")
        inventory = frozen["unchanged_from_v067_sha256"]
        self.assertEqual(len(inventory), 42)
        for key, expected in inventory.items():
            original = verify.PREV / verify.legacy_path(key)
            self.assertEqual(verify.legacy.sha(original), expected, key)

    def test_numeric_report(self):
        with self.assertRaises(ValueError):
            verify.numerical({"blocks": 1}, {"blocks": 0}, "motion")
        with self.assertRaises(ValueError):
            verify.numerical([1.003], [1.0], "housing")


if __name__ == "__main__":
    unittest.main()
