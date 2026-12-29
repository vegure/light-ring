"""Offline checks for workload replay, timing arithmetic and exported evidence."""
import copy
import csv
import io
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import model
import probes
import replay
import xtensa


class ComputeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = replay.replay()
        cls.tables = model.generate(cls.log)
        cls.report = json.loads(cls.tables["model.json"])
        cls.leds = json.loads(cls.tables["leds.json"])
        cls.modes = {m["id"]:m for m in cls.report["modes"]}
        cls.windows = {k:v for k,v,_ in replay.windows(cls.log)}

    def test_committed_results(self):
        self.assertEqual(set(self.tables), {"model.json", "ticks.csv", "leds.json"})
        for name, data in self.tables.items():
            self.assertEqual(data, (model.HERE / "results" / name).read_bytes(), name)
        self.assertEqual(self.report["evidence"]["ticks"], 2600)
        self.assertTrue(self.report["evidence"]["plain_and_probed_match"])
        self.assertFalse(self.report["evidence"]["cpu_measured"])
        self.assertFalse(self.report["evidence"]["heap_measured"])
        self.assertEqual(tuple(self.modes), replay.MODES)

    def test_normal_cadence_and_physical_limits(self):
        for name, rows in self.windows.items():
            with self.subTest(mode=name):
                m = self.modes[name]
                self.assertEqual(m["ticks"], 200)
                self.assertEqual(m["led_hz"], 50)
                self.assertEqual(m["imu_hz"], 100)
                self.assertEqual(m["mag_hz"], 50 if name == "compass" else 0)
                self.assertEqual(m["mean_busy_delay_us"], 1750)
                self.assertEqual([r["adc"] for r in rows], ([10]*9 + [25])*20)
                self.assertEqual([r["cal"] for r in rows], ([8]*9 + [20])*20)
                for r in rows:
                    self.assertEqual(r["cc"], 1600)
                    clocks = 135 + 144*r["mag"] + 27*r["trigger"]
                    nominal = 1600 + clocks*2.5 + r["led"]*(76*24*1.25+300)
                    self.assertEqual(model.time_terms(r)["floor_us"], nominal)
                self.assertEqual(m["peak"]["floor_us"], 4877.5 if name=="compass" else 4517.5)
                self.assertEqual(m["budget"]["available_cycles"], 819600 if name=="compass" else 877200)

    def test_real_trigger_and_recording(self):
        voice = self.log[5]
        actions = [(t["ms"], t["action"], t["recorded"]) for t in voice if t["action"]]
        self.assertEqual(actions, [(830, 3, 0), (4220, 4, 26112)])
        self.assertEqual(sum(r["rx"] for r in voice), 211)
        self.assertEqual(sum(r["rms"] for r in voice), 205)
        self.assertEqual(voice[-1]["recorded"], (211-7)*128)
        self.assertEqual(self.report["audio"]["received_ms"], 3264)
        self.assertEqual(self.modes["play"]["speaker_hz"], 200)
        self.assertEqual(self.modes["wait"]["algorithm"]["worker_ops"], 0)
        self.assertEqual(sum(r["tx"] for r in self.windows["play"]), 400)
        self.assertEqual({r["tx"] for r in self.windows["play"]}, {0,4})

    def test_probe_counts_on_known_loops(self):
        category = probes.CATEGORIES.index
        for r in self.windows["ambient"]:
            # One reduction in lr_led_angle and two in lr_hsv per LED.
            self.assertEqual(r["main"][category("mod")], 3*76)
        for name in ("sound", "record"):
            for r in self.windows[name]:
                self.assertEqual(r["worker"][category("double")], 4*512*r["rx"])
                self.assertEqual(r["worker"][category("sqrt")], r["rx"])
                self.assertEqual(r["worker"][category("call")], 128*r["rx"] if name=="record" else 0)
        self.assertEqual(self.modes["ambient"]["algorithm"]["relative"], 1)
        self.assertGreater(self.modes["record"]["algorithm"]["worker_ops"],
                           self.modes["sound"]["algorithm"]["worker_ops"])

    def test_pixels_come_from_the_physical_latch(self):
        self.assertEqual([(r["first"], r["count"]) for r in self.leds["rings"]],
                         [(0,36), (36,24), (60,16)])
        for mode, frames in self.leds["frames"].items():
            self.assertEqual(len(frames),20)
            for j, frame in enumerate(frames):
                data = bytes(value for rgb in frame for value in rgb)
                self.assertEqual(len(data), 228)
                self.assertEqual(data.hex(), self.windows[mode][10*j+9]["pixels"])
            self.assertGreater(len(set(map(str,frames))),1)

    def test_startup_and_steady_are_separate(self):
        for idx in range(5):
            pulse, = [r for r in self.log[idx] if r["settle"]]
            self.assertEqual((pulse["settle"],pulse["led"]), (5000,2))
            us = self.modes[replay.MODES[idx]]["startup_us"]
            self.assertEqual(us, 12457.5 if idx==4 else 12097.5)
            self.assertGreater(us-1000, model.PERIOD)
        self.assertEqual(len(self.report["stress"]), 5)
        for row in self.report["stress"]:
            self.assertEqual(row["us"] + row["slack_us"], row["limit_us"])

    def test_recompute_every_conditional_charge_from_csv(self):
        records = list(csv.DictReader(io.StringIO(self.tables["ticks.csv"].decode("utf-8"))))
        self.assertEqual(len(records), 1600)
        for m in self.modes.values():
            data = [r for r in records if r["mode"]==m["id"]]
            self.assertEqual(len(data), 200)
            for estimate, scenario in zip(m["scenarios"], self.report["scenarios"], strict=True):
                values = []
                for row in data:
                    expected = float(row["floor_us"]) + int(row["adc"])*scenario["adc_us"]
                    expected += scenario["background_us"]
                    if m["id"] in ("wait","play"):
                        expected += scenario["radio_us"]
                    for kind, share in (("main",1), ("worker",scenario["worker_share"])):
                        cycles = sum(int(row[kind+"_"+c])*weight for c,weight in scenario["cycles"].items())
                        expected += share * cycles / self.report["cpu_mhz"]
                    self.assertAlmostEqual(expected, float(row[scenario["id"]+"_us"]), places=5)
                    values.append(expected)
                self.assertAlmostEqual(max(values), estimate["peak_us"], places=5)
                self.assertEqual(sum(v>10000 for v in values), estimate["misses"])
                self.assertGreaterEqual(estimate["queue_misses"], estimate["misses"])
            self.assertEqual(m["increment"][0]["slack_us"],m["scenarios"][1]["slack_us"])
            self.assertEqual([v["misses"] for v in m["increment"]],
                             sorted(v["misses"] for v in m["increment"]))

    def test_playback_phase_holds_work_and_shifts_only_tx(self):
        original = self.modes["play"]
        shifted = self.report["offset"]
        self.assertEqual(shifted["phase_ms"],10)
        self.assertEqual(self.report["audio"]["playback_ms"],7200)
        self.assertTrue(self.report["audio"]["playing_at_end"])
        rows = self.windows["play"]
        for scenario, base, offset in zip(self.report["scenarios"], original["scenarios"],
                                          shifted["scenarios"], strict=True):
            self.assertEqual(base["mean_us"], offset["mean_us"])
            self.assertEqual(base["max_worker_us"], offset["max_worker_us"])
            values = shifted["ticks_us"][scenario["id"]]
            self.assertEqual(len(values), 200)
            for i, row in enumerate(rows):
                aligned = model.charge(row, "play", scenario)
                previous = model.charge(rows[i-1], "play", scenario)
                expected = aligned["peak_us"] - aligned["worker_us"] + previous["worker_us"]
                self.assertAlmostEqual(values[i], expected, places=5)
            self.assertEqual(max(values), offset["peak_us"])
            self.assertEqual(sum(x>10000 for x in values), offset["misses"])
        self.assertEqual((base["misses"],offset["misses"]), (100,20))
        self.assertEqual(shifted["increment"][0]["slack_us"],shifted["scenarios"][1]["slack_us"])

    def test_instruction_paths(self):
        elf = self.report["xtensa"]
        stock = elf["stock.lr_audio_rms"]
        self.assertEqual(stock["min"], 43+(14+22)*512)
        self.assertEqual(elf["voice.lr_audio_rms"]["min"], 44+(14+22)*512)
        self.assertEqual(sum(stock["calls"].values()), 3078)
        self.assertEqual(stock["calls"]["__floatsidf"], 1024)
        record = elf["voice.lr_voice_sample"]
        self.assertEqual((record["min"],record["max"]), (548,549))
        self.assertEqual(elf["voice.lr_speaker_frames"]["max"], 5+27*120)
        with self.assertRaises(ValueError):
            xtensa.path({"1":["repeat",0], "2":["return"]}, [])

    def test_memory_scope_and_rejections(self):
        mem = self.report["memory"]
        self.assertEqual(mem["hardware"]["cpu_mhz"],160)
        self.assertEqual(mem["profiles"]["voice"]["recording_bytes"],64000)
        self.assertFalse(mem["runtime_measured"])
        damaged = copy.deepcopy(mem)
        damaged["hardware"]["cpu_mhz"] = 240
        with self.assertRaises(ValueError):
            model.verify_parameters(damaged)
        bad = {**self.log, 0:[dict(r, adc=0) for r in self.log[0]]}
        with self.assertRaises(ValueError):
            model.validate_windows(bad)
        with self.assertRaises(ValueError):
            probes.instrument(b"hi", [[1, 3, 0]])


if __name__ == "__main__":
    unittest.main()
