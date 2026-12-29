"""Fast local checks. The full transients always run in the public build entry point."""

from __future__ import annotations

from contextlib import redirect_stderr
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

from build import parse
from check_cli import inspect
from common import HW, PLACEMENTS, POWER, ROOT, SCENE, arrays_equal
from compare import compare_csv, compare_json
from reconstruct import by_reference, check_placements, spots
from fields import field


class InputTests(unittest.TestCase):
    def test_output_must_be_new_and_absolute(self):
        with TemporaryDirectory() as d:
            work = Path(d)
            marker = work / "marker"
            marker.write_text("keep", encoding="utf-8")
            for name in (str(work), str(marker), "relative"):
                with (
                    self.subTest(name=name),
                    self.assertRaises(SystemExit),
                    redirect_stderr(StringIO()),
                ):
                    parse(["--out", name])
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
            args = parse(["--out", str(work / "new")])
            self.assertEqual(args.scene, ROOT / SCENE)
            self.assertFalse(args.out.exists())

    def test_rebuild_spots_and_reject_shift(self):
        cpl = check_placements(ROOT / PLACEMENTS)
        comp = by_reference(ROOT / HW / "verification/independent-d/components.csv", "reference")
        result = spots(cpl, comp)
        self.assertEqual(len(result), 105)
        self.assertEqual(json.dumps(result).encode(), (ROOT / POWER / "spots.json").read_bytes())
        cpl["U2"]["X_mm"] = "110.001"
        with self.assertRaisesRegex(ValueError, "U2"):
            spots(cpl, comp)

    def test_duplicate_reference(self):
        with TemporaryDirectory() as d:
            table = Path(d) / "bad.csv"
            table.write_text("Reference\nU2\nU2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                by_reference(table, "Reference")


class ComparisonTests(unittest.TestCase):
    def test_grid_mask_and_type(self):
        def bundle(x):
            f = BytesIO()
            np.savez(f, core=x)
            f.seek(0)
            return f

        original = np.full((84, 84), -32768, dtype=np.int16)
        changed = original.copy()
        changed[3, 5] = 3412
        self.assertEqual(arrays_equal(bundle(original), bundle(original), "peak", ("core",)), 1)
        for other in (changed, original.astype(float), original.T[:83]):
            with self.assertRaises(ValueError):
                arrays_equal(bundle(original), bundle(other), "peak", ("core",))

    def test_intermediate_values_and_events(self):
        old = b"t_s,core_C,level\n1,27,low\n2,28,high\n3,29,high\n"
        self.assertEqual(compare_csv(old, old, "series", 3), (3, 0))
        for new in (
            old.replace(b"28", b"28.01"),
            old.replace(b"low", b"high"),
            old.replace(b"2,", b"2.00000001,"),
            old.split(b"3,")[0],
        ):
            with self.assertRaises(ValueError):
                compare_csv(new, old, "series", 3)
        compare_csv(old.replace(b"28", b"28.00000001"), old, "series", 3)
        with self.assertRaises(ValueError):
            compare_json({"events": [[60.00000001, "hot"]]}, {"events": [[60.0, "hot"]]}, "events")

    def test_replay_rejects_node_reordering_and_peak_drift(self):
        mesh = SimpleNamespace(
            idx={"core": np.array([0, 1])}, grids={"core": np.array([[-1, 0], [1, -1]])}
        )
        temp = np.array([32.25, 32.48])
        mask, values = field(mesh, temp, "core", 32.48)
        self.assertEqual(mask.sum(), 2)
        np.testing.assert_array_equal(values, temp)
        with self.assertRaisesRegex(ValueError, "peak"):
            field(mesh, temp, "core", 32.49)
        mesh.idx["core"] = np.array([1, 0])
        with self.assertRaisesRegex(ValueError, "node indexing"):
            field(mesh, temp, "core", 32.48)

    def test_cli_rejects_stale_state_and_bad_balance(self):
        with TemporaryDirectory() as d:
            a, b = Path(d) / "a.csv", Path(d) / "b.csv"
            header = "t_s,pcb_C,cell_C,rear_C,energy_error_J,rad_W,edge_W\n"
            data = header + "".join(f"{t},26,25,25,0,0,0\n" for t in range(1, 31))
            for path in (a, b):
                path.write_text(data, encoding="utf-8")
            self.assertEqual(inspect(a, b)["pcb_C"], 26)
            b.write_text(data.replace(",26,", ",27,"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "leaked"):
                inspect(a, b)
            for path in (a, b):
                path.write_text(data.replace(",0,0,0", ",0.1,0,0"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "imbalance"):
                inspect(a, b)


if __name__ == "__main__":
    unittest.main()
