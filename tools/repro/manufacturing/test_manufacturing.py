"""Fast local regression and rejection tests. No GUI, archived originals or git history."""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import native


class Manufacturing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_pinned_receipts(self):
        lock = build.read_json(build.HERE / "lock.json")
        self.assertEqual(set(native.EXPORTS), set(lock["originals"]))
        for name, digest in lock["fixtures"].items():
            self.assertEqual(build.file_sha(build.FIXTURES / name), digest)
        self.assertEqual(len(lock["payloads"]), 4)
        for kind in ("raw", "repour"):
            self.assertEqual(len(lock["layers"][kind]), 14)
        for stem, (_, count) in native.TABLES.items():
            data = (build.FIXTURES / f"{stem}.review.csv").read_bytes()
            self.assertEqual(len(native.check_table(stem, data)), count)

    def test_drop_unneeded_columns_and_metadata(self):
        stem = "pcb-bom"
        data = (build.FIXTURES / f"{stem}.review.csv").read_bytes()
        wb = openpyxl.Workbook()
        wb.properties.creator = "unused-test-owner"
        ws = wb.active
        ws.append(["No.", *native.BOM, "Not requested"])
        for index, row in enumerate(native.check_table(stem, data), 1):
            ws.append([index, *row.values(), "discard-this-field"])
        path = self.root / "dummy.xlsx"
        wb.save(path)
        wb.close()
        self.assertEqual(native.project_table(stem, path), data)

    def test_bad_column_or_formula_rejected(self):
        data = (build.FIXTURES / "pcb-bom.review.csv").read_bytes()
        for before, after in ((b"Name", b"Wrong"), (b"4.7uF/25V", b"=2+2"),
                              (b"4.7uF/25V", b"../local"), (b",C1,", b",C2,")):
            with self.subTest(after=after), self.assertRaises(ValueError):
                native.check_table("pcb-bom", data.replace(before, after, 1))

    def test_cam_round_trip_and_rejections(self):
        reference = {str(i): b"G36*\nG37*\n" for i in range(13)}
        modified = {**reference, "0": b"G36*\nG01X14Y-55D03*\nG37*\n"}
        changes = native.edits(reference, modified)
        self.assertEqual(native.replay(reference, changes), modified)
        for replacement in ([[1, 1, ["G04 free-text*"]]], [[1, 3, []]], [[1, 2, []], [1, 1, []]]):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                native.replay(reference, {**changes, "0": replacement})
        with self.assertRaises(ValueError):
            native.replay(reference, {})

    def test_locked_source_before_import(self):
        (self.root / "mock.py").write_bytes(b"raise AssertionError")
        expected = {"mock.py": native.sha(b"")}
        with self.assertRaisesRegex(ValueError, "input drift"):
            build.stage_files(self.root, self.root / "stage", expected)
        self.assertFalse((self.root / "stage/mock.py").exists())

    def test_zip_payloads_and_duplicate_names(self):
        rel = "release/fixture.zip"
        path = self.root / rel
        path.parent.mkdir()
        native.write_cam(path, {"Layer": b"G37*"})
        canonical = build.file_sha(path)
        lock = {"output": {rel: canonical},
                "payloads": {rel: {"Layer": native.sha(b"G37*")}}}
        self.assertEqual(build.verify_outputs(self.root, lock), [])
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as z:
            z.writestr("Layer", b"G37*")
        self.assertEqual(build.verify_outputs(self.root, lock), [rel])
        for files in ({"Layer": b"G36*"}, {"Layer": b"G37*", "extra": b"content"}):
            native.write_cam(path, files)
            with self.assertRaisesRegex(ValueError, "payload mismatch"):
                build.verify_outputs(self.root, lock)
        native.write_cam(path, {"a/Layer": b"G37*", "b/Layer": b"G37*"})
        with self.assertRaisesRegex(ValueError, "ambiguous CAM"):
            native.members(path)

    def test_cli_existing_output(self):
        sentinel = self.root / "sentinel"
        sentinel.write_bytes(b"preserve")
        run = subprocess.run([sys.executable, "-B", str(build.HERE / "build.py"),
                              "--out", str(self.root)], capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b"output must be a new directory", run.stderr)
        self.assertEqual(sentinel.read_bytes(), b"preserve")


if __name__ == "__main__":
    unittest.main()
