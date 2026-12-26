"""Offline consistency checks for the released power study. Standard library only."""

from pathlib import Path
import csv
import hashlib
import json
import math
import sys

ROOT = Path(__file__).resolve().parent


def data(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def fingerprint(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def check():
    base = ROOT.parents[1]
    for filename, digest in data("firmware.json").items():
        assert fingerprint(base / "firmware" / filename) == digest, filename
    for filename, digest in data("hardware.json").items():
        assert fingerprint(base / "hardware/lceda" / filename) == digest, filename
    manifest = data("builds.json")
    assert set(manifest) == {"stock", "led-test", "speaker", "voice"}
    assert all(m["app"] == "v0.6.2" and m["idf"] == "v6.1.1" for m in manifest.values())
    budget = data("budget.json")
    medium = budget["battery"]["medium"]
    peak = budget["battery"]["boost"]
    assert (
        abs(peak["five_min_mah"] - (peak["total_ma"] + 4 * medium["total_ma"]) / 60)
        < 0.0001
    )
    assert abs(medium["total_ma"] * medium["equivalent_h"] - 850) < 0.03
    assert (
        abs(
            peak["equivalent_h"] * medium["total_ma"]
            + (peak["total_ma"] - medium["total_ma"]) / 60
            - 850
        )
        < 0.03
    )
    usb = budget["usb"]
    assert usb["rgb_ma"] <= 100 and 350 < usb["input_ma"] < 390
    assert (
        abs(usb["source_w"] - usb["into_battery_w"] - usb["system_and_loss_w"]) < 1e-6
    )
    with (ROOT / "thermal.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 78
    groups = {"reference", "open", "blocked"}
    loaded = {k: data("thermal-" + k + ".json") for k in groups}
    assert len({(r["case"], r["mode"], r["ambient_C"]) for r in rows}) == 78
    for row in rows:
        name = row["mode"]
        trace = loaded[row["case"]][name + "_" + row["ambient_C"]]
        usb_mode = name.startswith("usb")
        minutes = trace["minutes"]
        assert [line[0] for line in minutes] == list(range(0, 1801, 60))
        for i, (field, top) in enumerate(trace["peaks"].items()):
            assert math.isclose(float(row[field + "_30min_max_C"]), top)
            assert math.isclose(float(row[field + "_5min_C"]), minutes[5][i + 5])
            assert top >= max(m[i + 5] for m in minutes)
        events = trace["events"]
        sleep = trace["seconds_to_sleep"]
        if name.endswith("idle"):
            assert sleep == 300
        assert sleep == (int(row["sleep_s"]) if row["sleep_s"] else None)
        blank, prev, boost_exit = None, -1, -60
        for i, (t, cap, charge, rilim, asleep) in enumerate(events):
            assert prev < t <= 1800 and 0 <= charge <= 223
            assert cap in {0, 100, 250, 500}
            if usb_mode:
                assert cap <= 100 and (cap == 0 or rilim)
            else:
                assert not rilim and not charge
            if cap == 500:
                # A final boost can straddle the 30-minute observation boundary.
                end = events[i + 1][0] if i + 1 < len(events) else 1800
                assert 0 <= end - t <= 60 and t - boost_exit >= 60
                boost_exit = end
            if asleep:
                assert not cap and not rilim and sleep is not None and t >= sleep
            elif cap:
                blank = None
            elif blank is None:
                blank = t
            if blank is not None:
                end = events[i + 1][0] if i + 1 < len(events) else 1800
                assert sleep is not None and sleep <= blank + 300 or end <= blank + 300
            prev = t
    assert loaded["reference"]["boost_25"]["events"] == [
        [0, 500, 0.0, 0, 0],
        [60, 250, 0.0, 0, 0],
    ]
    print(
        "PASS: firmware and hardware hashes, four build records, power balances, 78 thermal cases."
    )


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run Python without -O")
    check()
