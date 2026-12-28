"""Compare every value in the browser API with the original model files. No HTTP."""

import csv
import hashlib
import json
import numpy as np

LAYERS = (
    "front front_in upper baffle L1 L2 L3 L4 skinA core skinB pcm rear_in rear".split()
)
NAMES = (
    "t_s ambient_C pcb_C cell_C surface_C RT1_C RT2_C U2_C led_C core_C "
    "heat_W rgb_mA soc_pct flow_L_min vent_W usb_mA ibat_mA cap_mA "
    "L1_C L2_C L3_C L4_C skinA_C skinB_C rear_C front_C front_in_C "
    "upper_C baffle_C pcm_C rear_in_C TS_C CE_C high awake hot overheat rilim"
).split()


def original(d, case):
    with np.load(d / "maps.npz", allow_pickle=False) as f:
        times, compact = f["times_s"].tolist(), f["centi_C"]
    h = hashlib.sha256()
    with np.load(d / "grid.npz", allow_pickle=False) as f:
        # Hash one planar layer at a time, each with its original time axis.
        pos = peaks = 0
        run = json.loads((d / "run.json").read_text())
        for name in LAYERS:
            mask = f[name]
            a = np.full((len(times), 84, 84), -32768, dtype="<i2")
            end = pos + np.count_nonzero(mask)
            a[:, mask] = compact[:, pos:end]
            pos = end
            h.update(a)
            for q in run["peaks"].values():
                if q.get("layer") == name and q["t_s"] in times:
                    row, col = int(q["y_mm"] + 42), int(q["x_mm"] + 42)
                    v = int(a[times.index(q["t_s"]), row, col])
                    if abs(v - q["C"] * 100) > 0.5001:
                        raise AssertionError((d, q, row, col, v))
                    peaks += 1
        assert compact.shape[1] == pos
    with (d / "history.csv").open(newline="") as f:
        records = list(csv.DictReader(f))
    histories = {}
    for name in NAMES:
        init = (
            case["ambient"]
            if name.endswith("_C")
            else case["soc"]
            if name == "soc_pct"
            else 0
        )
        y = np.array([init] + [float(row[name]) for row in records], dtype="<f8")
        y[y == 0] = 0  # +0 and -0 are the same measurement.
        histories[name] = hashlib.sha256(y).hexdigest()
    return dict(
        times=times,
        seconds=len(records),
        grid=h.hexdigest(),
        histories=histories,
        peaks=peaks,
    )
