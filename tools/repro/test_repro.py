"""Fail-closed tests for the cross-stage checks and the export boundary."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import audit
import build
from firmware import build as firmware


def fixtures():
    """Small test-only dictionaries, deliberately omit all build artifacts."""
    return [
        dict(
            inputs="review-only",
            release_byte_identical=True,
            byte_identical_files=22,
            verified_files=22,
            parts=46,
            fitted=250,
            nets=150,
            opens=0,
            shorts=0,
            repour="PASS",
        ),
        dict(
            variant="closed",
            metrics=dict(
                step_files=31,
                stl_files=23,
                drawings=3,
                leds=76,
                fixtures=4,
                scene_stl=47,
                interferences=0,
                motion_blocks=0,
            ),
        ),
        dict(
            inputs=45,
            profiles={
                k: {name: {"matches_outside_build_metadata": True} for name in ("app", "bootloader")}
                for k in ("stock", "speaker", "led-test", "voice")
            },
            stock_sha256="sample",
        ),
        dict(paths=131328000, cases=32, arrays=70, same_chart_pixels=4),
        dict(frames=5000, rendered_movies=3),
        dict(
            comparison=dict(
                rows=361200,
                columns=73,
                layer_images=128,
                replays=16,
                audit=dict(scenarios=60, checks=30, fields=16),
            ),
            geometry=dict(arrays_per_grid={"70": 61, "84": 61, "112": 61}),
        ),
        dict(sheets=6, image_rms_8bit=dict.fromkeys(range(5), 0.0), html_sha256="sample"),
        dict(pages_files=105, files=dict.fromkeys(audit.EXPECTED, "sample")),
    ]


class Contracts(unittest.TestCase):
    def test_partial_results_cannot_pass(self):
        build.gate(fixtures())
        values = [
            (0, "verified_files", 21),
            (0, "release_byte_identical", False),
            (1, "variant", "open"),
            (2, "profiles", ["stock"]),
            (3, "cases", 31),
            (3, "same_chart_pixels", 3),
            (4, "frames", 4999),
            (6, "sheets", 5),
            (7, "pages_files", 89),
            (7, "pages_files", 98),
            (7, "pages_files", 99),
            (7, "pages_files", 100),
            (7, "pages_files", 101),
            (7, "pages_files", 104),
            (7, "pages_files", 106),
        ]
        for stage, key, bad in values:
            reports = fixtures()
            reports[stage][key] = bad
            with self.subTest(field=key), self.assertRaises(ValueError):
                build.gate(reports)

    def test_need_all_thermal_comparisons(self):
        for key in ("rows", "columns", "layer_images", "replays"):
            reports = fixtures()
            reports[5]["comparison"][key] -= 1
            with self.subTest(field=key), self.assertRaises(ValueError):
                build.gate(reports)
        reports = fixtures()
        reports[5]["comparison"]["audit"]["checks"] -= 1
        with self.assertRaises(ValueError):
            build.gate(reports)

    def test_firmware_identity(self):
        reports = fixtures()
        reports[2]["profiles"]["voice"]["bootloader"]["matches_outside_build_metadata"] = False
        with self.assertRaises(ValueError):
            build.gate(reports)

    def test_unknown_or_extra_asset(self):
        reports = fixtures()
        reports[7]["files"]["extra.log"] = "not-for-download"
        with self.assertRaises(ValueError):
            build.gate(reports)

    def test_exact_presentation_scope(self):
        self.assertEqual(len(audit.PRESENTATION), 69)
        self.assertEqual(sum(name.startswith("video/v0.6.10-agent/") for name in audit.PRESENTATION), 13)
        for name in ("hardware/lceda/README.md", "firmware/main/main.c", "video/v0.6.10/edit.py",
                     "docs/industrial-design/site/figure.py", "tools/repro/manufacturing/build.py",
                     "docs/compute-v0.6.10/extra.html", "video/v0.6.10-voice/extra.mp4",
                     "video/v0.6.10-agent/extra.mp4", "video/v0.6.10-agent/raw/score.wav"):
            with self.subTest(source=name), self.assertRaisesRegex(ValueError, "outside presentation"):
                audit.check_presentation([name])

    def test_agent_media_constraints(self):
        for name in audit.PRESENTATION:
            limit = 40_000_000 if name.endswith(".mp4") else 2_000_000
            if name == "video/v0.6.10-agent/score.wav":
                limit = 8_000_000
            self.assertEqual(audit.presentation_limit(name), limit, name)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            name = "video/v0.6.10-agent/Agent-Sync.jpg"
            poster = root / name
            poster.parent.mkdir(parents=True)
            with patch.object(audit, "ROOT", root), patch.object(audit, "PRESENTATION", {name}):
                poster.write_bytes(b"not a JPEG")
                with self.assertRaises(ValueError):
                    audit.presentation()
                poster.write_bytes(b"\xff\xd8\xff\xe0test\xff\xd9")
                info = json.loads(audit.presentation())
                self.assertEqual(info["sha256"], {name: audit.sha(poster)})
                self.assertEqual(info["reference"], audit.DEMO_BASE)

    def test_presentation_rejects_drift_and_extra_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "README.md"
            manifest = root / audit.MANIFEST
            manifest.parent.mkdir(parents=True)
            with patch.object(audit, "ROOT", root), patch.object(audit, "PRESENTATION", {"README.md"}):
                source.write_bytes(b"Reviewed")
                manifest.write_bytes(audit.presentation())
                audit.check_presentation(["README.md", audit.MANIFEST])
                source.write_bytes(b"Changed")
                with self.assertRaisesRegex(ValueError, "differs"):
                    audit.check_presentation([])
                candidate = json.loads(audit.presentation())
                candidate["sha256"]["firmware/main/main.c"] = "0" * 64
                manifest.write_text(json.dumps(candidate, indent=2) + "\n")
                with self.assertRaisesRegex(ValueError, "differs"):
                    audit.check_presentation([])
                source.write_bytes(b"alice" + b"@" + b"example.org")
                with self.assertRaisesRegex(ValueError, "review account"):
                    audit.presentation()

    def test_path_escape(self):
        for name in ("../test", "/file", "X:/temp/", "dir/../file", ".env", "x\\y", "a//b"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                audit.check_name(name)

    def test_nested_private_input(self):
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as z:
            z.writestr("files/" + sorted(audit.RAW)[0], b"unlisted")
        with self.assertRaises(ValueError):
            audit.inspect_data("nested.zip", body.getvalue())

    def test_strings_are_never_echoed(self):
        for sample in (
            b"alice" + b"@" + b"example.org",
            b"/home/" + b"machine/a.txt",
            b"Bearer " + b"X" * 24,
            b"https://example.org/?" + b"signature=" + b"1" * 9,
        ):
            with self.assertRaises(ValueError) as error:
                audit.inspect_data("a.txt", sample)
            self.assertNotIn(sample.decode(), str(error.exception))

    def test_firmware_corruption(self):
        with tempfile.TemporaryDirectory() as scratch:
            binary = Path(scratch) / "app.bin"
            binary.write_bytes(bytes(256))
            with self.assertRaises(ValueError):
                firmware.image(binary, "", True)

    def test_reject_output_in_source_tree(self):
        for area in ("cad", "thermal", "manufacturing", "firmware", "media", "viewer", "optics"):
            args = [sys.executable, "-B", audit.HERE / area / "build.py", "--out", audit.ROOT]
            if area in {"media", "optics"}:
                args += ["--scene", audit.ROOT / "assembly-mesh/scene"]
            if area == "viewer":
                args += ["--cad", audit.ROOT]
            result = subprocess.run(args, capture_output=True, text=True, timeout=90)
            with self.subTest(stage=area):
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("ModuleNotFoundError", result.stderr)


if __name__ == "__main__":
    unittest.main()
