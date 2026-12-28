"""Lossless offline Light Ring v0.6.7 thermal field pairs. Python 3.10+, NumPy."""

import csv
import gzip
import json
import re
import numpy as np

LAYERS = (
    "front front_in upper baffle L1 L2 L3 L4 skinA core skinB pcm rear_in rear".split()
)
COLUMNS = (
    "t_s ambient_C pcb_C cell_C surface_C RT1_C RT2_C U2_C led_C core_C "
    "heat_W rgb_mA soc_pct flow_L_min vent_W usb_mA ibat_mA cap_mA "
    "L1_C L2_C L3_C L4_C skinA_C skinB_C rear_C front_C front_in_C "
    "upper_C baffle_C pcm_C rear_in_C TS_C CE_C high awake hot overheat rilim"
).split()


def require(condition, description):
    if not condition:
        raise ValueError(description)


def read_case(folder, case, pose, variant):
    run = json.loads((folder / "run.json").read_text())
    mesh = run["mesh"]
    seconds = sum(s["seconds"] for s in case["stages"])
    require(
        (mesh["variant"], mesh["pose"], mesh["n_xy"], mesh["pitch_mm"])
        == (variant, pose, 84, 1),
        "mesh",
    )
    require(
        (run["id"], run["duration_s"], run["dt_s"]) == (case["id"], seconds, 1),
        "time base",
    )
    require(
        all(run["spec"][k] == case[k] for k in ("ambient", "soc", "stages")),
        "case mismatch",
    )
    with np.load(folder / "grid.npz", allow_pickle=False) as f:
        # 'rim' is a separate network, not in the 14 planar maps.
        require(f.files[:14] == LAYERS, "layer order")
        mask = np.stack([f[k] for k in LAYERS])
        require(mask.shape == (14, 84, 84) and mask.dtype == bool, "masks")
    with np.load(folder / "maps.npz", allow_pickle=False) as f:
        times, a = f["times_s"], f["centi_C"]
        require(
            times[0] == 0
            and times[-1] == seconds
            and (np.diff(times) > 0).all()
            and np.array_equal(times, times.astype(int)),
            "non-integer or non-monotone frames",
        )
        require(
            a.dtype == np.int16
            and a.shape == (len(times), mask.sum())
            and (a[0] == case["ambient"] * 100).all(),
            "temperature dimensions",
        )
    with (folder / "history.csv").open(newline="") as f:
        header = next(csv.reader(f))
        records = np.loadtxt(
            f, delimiter=",", usecols=[header.index(k) for k in COLUMNS]
        )
    require(
        records.shape == (seconds, len(COLUMNS))
        and np.isfinite(records).all()
        and np.array_equal(records[:, 0], np.arange(1, seconds + 1)),
        "history",
    )
    # Confirm the row-major, layer-concatenated node convention against
    # independent extrema from the time history at EVERY saved instant.
    offsets = np.r_[0, np.cumsum(mask.sum((1, 2)))]
    for k, start, end in zip(LAYERS, offsets, offsets[1:]):
        ref = records[times[1:].astype(int) - 1, COLUMNS.index(k + "_C")]
        require(
            np.allclose(a[1:, start:end].max(1) * 0.01, ref, rtol=0, atol=0.00501),
            k + " maxima",
        )
    init = [
        case["ambient"] if k.endswith("_C") else case["soc"] if k == "soc_pct" else 0
        for k in COLUMNS
    ]
    return mask, times.astype(int).tolist(), a, np.vstack((init, records)).T


def history(y):
    """Exact scaled 2nd differences, or IEEE 754 if a single scale cannot be lossless."""
    for scale in (1, 100_000_000, 10**10, 10**12, 10**14, 10**15):
        raw = np.rint(y * scale)
        if np.max(np.abs(raw)) < 2**50 and np.array_equal(raw / scale, y):
            b = np.diff(raw.astype("<i8"), 2, prepend=[0, 0]).astype("<i8")
            break
    else:
        scale, b = 0, np.ascontiguousarray(y, dtype="<f8")
    return scale, b.view("u1").reshape(-1, 8).T.tobytes()


def encode(a, reference, times, ref_times):
    """Two bits for -1,0,+1 and an escape into two separate byte planes."""
    x = a.astype(np.int32)
    if reference is None:
        # Time difference of the first spatial difference. Always node-major.
        x = np.diff(x, axis=1, prepend=np.int32(0))
    else:
        # Delta coding across the two variants at the exact same second.
        require(times == ref_times, "unpaired snapshots")
        x -= reference
    x = np.diff(x, axis=0, prepend=np.int32(0)).T.ravel()
    require(x.min() >= -32768 and x.max() <= 32767, "delta out of range")
    z = ((x << 1) ^ (x >> 31)).astype("<u2")
    extra = z[z >= 3]
    q = np.minimum(z, 3).astype("u1")
    q = np.pad(q, (0, -len(q) % 4)).reshape(-1, 4)
    codes = q[:, 0] | (q[:, 1] << 2) | (q[:, 2] << 4) | (q[:, 3] << 6)
    return len(extra), codes.tobytes() + extra.view("u1").reshape(-1, 2).T.tobytes()


def pair(case, pose, paths):
    cid = case["id"]
    require(re.fullmatch("[a-z0-9_]+", cid), "case ID")
    meta = dict(
        format="LR67",
        id=cid,
        pose=pose,
        layers=LAYERS,
        columns=COLUMNS,
        times=[],
        scales=[],
        escapes=[],
    )
    data = bytearray()
    vent = None
    for variant in ("vent", "closed"):
        folder = paths[variant]
        mask, times, a, traces = read_case(folder, case, pose, variant)
        if vent is None:
            base_mask = mask
            meta["nodes"] = int(mask.sum())
            data.extend(np.packbits(mask, bitorder="little").tobytes())
        require(np.array_equal(mask, base_mask), "incompatible grids")
        meta["times"].append(times)
        scales = []
        for y in traces:
            scale, b = history(y)
            scales.append(scale)
            data.extend(b)
        meta["scales"].append(scales)
        count, packed = encode(a, vent, times, meta["times"][0])
        meta["escapes"].append(count)
        data.extend(packed)
        if vent is None:
            vent = a
    header = json.dumps(meta, ensure_ascii=True, separators=(",", ":")).encode()
    return gzip.compress(header + b"\n" + data, compresslevel=6, mtime=0), meta
