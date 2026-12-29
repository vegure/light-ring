"""Offline checks. All synthetic inputs stay in memory."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import memory  # noqa: E402


class Resources(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(memory.SNAPSHOT.read_text())
        self.profiles = self.snapshot["profiles"]

    def test_release_and_partitions(self):
        rows = memory.verify(self.snapshot)
        self.assertFalse(self.snapshot["runtime_measured"])
        self.assertEqual(set(rows), {"stock", "led-test", "speaker", "voice"})
        self.assertEqual(rows["stock"]["app_free_bytes"], 721280)
        self.assertEqual(rows["voice"]["app_free_bytes"], 402240)
        self.assertGreater(rows["voice"]["app_bytes"], rows["stock"]["app_partition_bytes"])

    def test_separate_iram_and_shared_diram(self):
        # Independent esp-idf-size 2.4.0 results from the released link maps.
        expected = {
            "stock": (69611, 272149),
            "led-test": (69611, 272149),
            "speaker": (69627, 272133),
            "voice": (185739, 156021),
        }
        for name, item in self.profiles.items():
            with self.subTest(name):
                self.assertEqual((item["diram_used_bytes"], item["diram_free_bytes"]), expected[name])
                self.assertEqual(
                    item["diram_used_bytes"], item["dram_static_bytes"] + item["iram_shared_bytes"]
                )
                self.assertEqual(item["iram_dedicated_bytes"], 16384)
                self.assertEqual(item["diram_used_bytes"] + item["diram_free_bytes"], 341760)

    def test_dma_and_stacks(self):
        for stream in ("i2s_rx", "i2s_tx"):
            cfg = self.snapshot[stream]
            self.assertEqual(
                cfg["dma_descriptors"]
                * cfg["frames_per_descriptor"]
                * cfg["channels"]
                * cfg["bits"]
                // 8,
                cfg["payload_bytes"],
            )
        for name, row in self.profiles.items():
            with self.subTest(name):
                self.assertEqual(row["rmt_dma_payload_bytes"], 1024 * 4)
                self.assertEqual(row["dma_payload_bytes"], row["i2s_dma_payload_bytes"] + 4096)
                self.assertEqual(
                    row["task_stack_request_bytes"],
                    8704 + 3072 + {"speaker": 4096, "voice": 10240}.get(name, 0),
                )
                self.assertEqual(row["recording_bytes"], 64000 if name == "voice" else 0)
                self.assertLessEqual(row["recording_bytes"], row["dram_bss_bytes"])

    def test_snapshot_rejects_drift(self):
        for field in ("app_bytes", "diram_used_bytes", "recording_bytes"):
            sample = deepcopy(self.snapshot)
            sample["profiles"]["voice"][field] += 1
            with self.subTest(field), self.assertRaises(ValueError):
                memory.verify(sample)

    def test_unknown_config_is_rejected_before_parsing(self):
        fake = Mock()
        fake.read_bytes.return_value = b"unrecognised mock input"
        with self.assertRaisesRegex(ValueError, "^sdkconfig is not the public clean profile$"):
            memory.configuration(fake, "0" * 64)
        fake.read_text.assert_not_called()

    def test_reject_malformed_binary_and_missing_sections(self):
        with self.assertRaises(ValueError):
            memory.elf_info(b"not an ELF")
        with self.assertRaisesRegex(ValueError, "map/ELF disagreement"):
            memory.map_check(Mock(read_text=lambda **kw: ""), {".iram0.text": 240})


if __name__ == "__main__":
    unittest.main()
