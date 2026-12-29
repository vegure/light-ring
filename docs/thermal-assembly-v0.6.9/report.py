"""Create a self-contained Chinese viewer from the audited second-by-second series."""

import argparse
import base64
import csv
import gzip
import io
import json
from pathlib import Path
import zipfile

import numpy as np

from catalogue import CASES, DETAIL
from verify import REF, HERE, checks, read_series, fingerprint, frames, norm, reference_signature


def arr(values):
    x = np.asarray(values)
    assert np.isfinite(x).all() and x.min() >= -32768 and x.max() <= 32767
    return base64.b64encode(x.astype("<i2").tobytes()).decode()


def rounded(v):
    if isinstance(v, (float, np.floating)):
        return round(float(v), 6)
    return v


def data(folder):
    sig = fingerprint() if folder is not None else reference_signature()
    bundle = None
    stats = {}
    if folder is None:
        bundle = zipfile.ZipFile(REF / "histories.zip")
        meta = json.loads(bundle.read("reports.json"))
        stats = json.loads((REF / "audit.json").read_text())
        assert stats["signature"] == sig and len(CASES) == stats["scenarios"]
    result = {}
    for key, c in CASES.items():
        if bundle:
            h = meta[key]
            with bundle.open(key + ".csv") as f:
                a = read_series(io.TextIOWrapper(f, newline=""))
            if key in DETAIL:
                raw = bundle.read(key + ".npz")
        else:
            q = folder / key
            if not (q / "run.json").exists():
                continue
            h = norm(json.loads((q / "run.json").read_text()))
            with gzip.open(q / "history.csv.gz", "rt", newline="") as f:
                a = read_series(f)
            if key in DETAIL:
                raw = (q / "fields.npz").read_bytes()
        s, _ = checks(h, a, sig)
        s = {k: rounded(v) for k, v in s.items()}
        assert s["grid"] == 84 and s["dt_s"] == 1
        offset = c["override"]
        m = np.maximum(
            a["RT1_C"] + offset.get("drive.rt1_offset_K", 0),
            a["RT2_C"] + offset.get("drive.rt2_offset_K", 0),
        )
        seq = {
            "cell": a["cell_C"],
            "shell": a["surface_C"],
            "board": a["pcb_C"],
            "probe": m,
            "rgb": a["rgb_mA"] / 10,
            "net": a["ibat_mA"] / 10,
            "heat": a["heat_W"] * 10,
            "soc": a["soc_pct"],
            "core": a["core_C"],
        }
        assert abs(s["cell_C"] - max(seq["cell"])) < 0.00001
        assert len(seq["cell"]) == s["duration_s"]
        # Save exact peak times before integer display rounding creates a plateau.
        s["peak_time_s"] = {
            key: int(h["peaks"][model]["t_s"])
            for key, model in (
                ("cell", "cell"),
                ("board", "pcb"),
                ("shell", "surface"),
                ("core", "core"),
            )
        }
        s["peak_time_s"]["probe"] = int(np.argmax(m)) + 1
        assert s["peak_time_s"]["cell"] == s["peak_s"]
        for channel, stamp in s["peak_time_s"].items():
            assert 1 <= stamp <= len(seq[channel])
            assert abs(seq[channel][stamp - 1] - np.max(seq[channel])) < 2e-6
        s["series"] = {k: arr(np.rint(v * 100)) for k, v in seq.items()}
        s["events"] = h["events"]
        s["schedule"] = c["stages"]
        s["options"] = offset
        s["maps"] = {}
        if key in DETAIL:
            frames(io.BytesIO(raw), key, h, a)
            with np.load(io.BytesIO(raw)) as z:
                for layer in (
                    "front",
                    "L1",
                    "L4",
                    "skinA",
                    "core",
                    "skinB",
                    "pcm",
                    "rear",
                ):
                    # mesh axis 0 goes from negative to positive Y, image rows the opposite.
                    s["maps"][layer] = arr(z[layer][::-1, :])
        result[key] = s
    if bundle:
        bundle.close()
    assert "desk" in result
    return {"cases": result, "audit": stats, "preview": folder is not None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = args.output or HERE / "index.html"
    if args.partial and target.resolve() == (HERE / "index.html").resolve():
        parser.error("For a partial study, point --output to a separate preview file.")
    if not __debug__:
        raise SystemExit("Do not disable assertions.")
    body = data(args.partial)
    src = (HERE / "index.html.in").read_text(encoding="utf-8")
    assert src.count("@@STUDY@@") == 1
    html = src.replace(
        "@@STUDY@@",
        json.dumps(
            body, separators=(",", ":"), allow_nan=False, ensure_ascii=False
        ).replace("</", "<\\/"),
    )
    if args.check:
        assert html.encode() == target.read_bytes()
    else:
        target.write_text(html, encoding="utf-8")
    print(
        len(body["cases"]),
        "scenarios",
        sum(bool(c["maps"]) for c in body["cases"].values()),
        "field sets",
        len(html.encode()),
        "bytes",
    )


if __name__ == "__main__":
    main()
