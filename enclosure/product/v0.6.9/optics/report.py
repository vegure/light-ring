# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25", "pillow>=10"]
# ///
"""Audit archived raw maps and counters. Recreate the tables, figures and offline bench."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from simulate import DIMENSIONS, FULL, HIGH, OPTICAL, TEST_B, SCANS, N_SCAN, parameters
from slab import coupon
from transport import (BASE, BLOCK, FIELDS, HERE, REFS, RINGS, SEED, SIDE, sha)

RID = ("outer", "middle", "inner")
BANDS = {"edge": (30, 32), "outer": (32.5, 35.5), "middle": (22.5, 25.5), "inner": (13.5, 16.5)}
AXIS = (np.arange(SIDE)+.5-SIDE/2)/4
X, Y = np.meshgrid(AXIS, -AXIS)
R = np.hypot(X, Y)
SECTORS = ((np.degrees(np.arctan2(Y, X))%360+2.5)//5).astype(int)%72
FRAMES = ("rainbow", "bands", "middle", "spot")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def table(path, names, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(names)
        for row in rows:
            writer.writerow([round(v, 7) if isinstance(v, (float, np.floating)) else v for v in row])


def frames(folder):
    with (folder/"frames.csv").open() as f:
        rows = list(csv.DictReader(f))
    out = {}
    for name in FRAMES:
        block = [r for r in rows if r["frame"] == name]
        require([r["reference"] for r in block] == REFS, "Firmware LED ordering")
        v = np.array([[int(r[k]) for k in ("r", "g", "b")] for r in block])
        require(v.min() >= 0 and v.max() <= 255 and v.sum()*12/255 <= 250, "Firmware limits")
        out[name] = v
    require(out["spot"][36, 1] == out["spot"].sum() == 16, "Unexpected test frame")
    return out


def checked_maps(counts, maps, samples):
    require(counts.shape == (76, samples//BLOCK, len(FIELDS)), "Counter dimensions")
    require(np.all(counts[:, :, :10].sum(2) == BLOCK), "Photon budget")
    require(counts[:, :, 8:10].sum() < 76*samples*.0001, "Unresolved paths")
    require(np.all(counts[:, :, 12] <= counts[:, :, 0]), "Contour boundaries")
    require(maps.shape == (3, 2, SIDE, SIDE), "Map dimensions")
    require((maps[:, 0] >= maps[:, 1]).all(), "Cone exceeds full face")
    require(not np.any(maps[:, 0, R>42+np.sqrt(2)/8+1.e-5]), "Field clipped")
    for i, s in enumerate(RINGS):
        totals = counts[s].sum((0, 1))
        require(np.array_equal(maps[i].sum((1, 2)), [totals[:4].sum(), totals[10]]), "Map sums")
        require(abs(float(maps[i, 0, R>=28.5].sum())-totals[0]) < totals[:4].sum()*.002,
                "Receiver mismatch in image")


def load(folder):
    meta = json.loads((folder/"inputs.json").read_text())
    require(meta["mechanical_version"] == "0.6.9" and meta["variant"] == "closed", "Assembly")
    require(meta["inputs"] == BASE and meta["counts"] == FIELDS and meta["block_size"] == BLOCK,
            "Inputs or counter schema")
    require(meta["scan_seed"] == SEED and meta["scan_samples"] == N_SCAN and meta["optical"] == OPTICAL
            and meta["high_transmission"] == HIGH and meta["high_b_variants"] == TEST_B
            and meta["dimensions_mm"] == {k: list(v) for k, v in DIMENSIONS.items()}, "Scan plan")
    # Keep the recorded solver and result hashes intact. For the original
    # dataset only, verify the D placement reader against its reviewed hash.
    assembly = json.loads((HERE.parent/"assembly-D.json").read_text())
    archived = sha(folder/"inputs.json") == assembly["optics_archive_sha256"]
    for root, key in ((HERE, "script_sha256"), (folder, "results_sha256")):
        for name, h in meta[key].items():
            if archived and key == "script_sha256" and name == "transport.py":
                h = assembly["optics_transport_sha256"]
            require(sha(root/name) == h, f"Archive mismatch in {name}")
    with (folder/"leds.csv").open() as f:
        rows = list(csv.DictReader(f))
    require([r["reference"] for r in rows] == REFS, "LED ordering")
    xy = np.array([[float(r[k]) for k in ("x_mm", "y_mm")] for r in rows])
    batch, maps = {}, {}
    for name, (seed, n) in FULL.items():
        require(meta["full_seed_and_samples"][name] == [seed, n], "Nominal sample count")
        with np.load(folder/f"{name}.npz") as f:
            require(np.allclose(xy, f["xy_mm"], rtol=0, atol=.000001), "LED centres")
            require(np.all(f["emitted"] == n), "Per-LED sampling")
            face, cone, counts = f["face"], f["cone"], f["batches"]
        require(np.array_equal(face.sum((1, 2)), counts[:, :, :4].sum((1, 2))), "Full map")
        require(np.array_equal(cone.sum((1, 2)), counts[:, :, 10].sum(1)), "Cone map")
        require(np.all(cone <= face), "Per-LED cone")
        if name == "nominal":
            per_led = cone
        batch[name] = counts
        maps[name] = np.array([[face[s].sum(0), cone[s].sum(0)] for s in RINGS], dtype=np.uint32)
        checked_maps(counts, maps[name], n)
    with np.load(folder/"scans.npz") as f:
        require(set(f.files) == set(SCANS) | {s+"_batches" for s in SCANS}, "Scan completeness")
        for key in SCANS:
            batch[key], maps[key] = f[key+"_batches"], f[key]
            checked_maps(batch[key], maps[key], N_SCAN)
    return dict(leds=xy, frames=frames(folder), cone=per_led, batch=batch, maps=maps)


def jackknife(counts):
    """Full estimate then leave-one-matched-batch-out ratios, in percent."""
    total = counts.sum(1, dtype=np.int64)
    x = np.concatenate([total[:, None, :], total[:, None, :]-counts], axis=1)
    values = [x[:, :, :4].sum((0, 2))/x[:, :, :10].sum((0, 2))]
    for j, s in enumerate(RINGS):
        row = x[s].sum(0)
        cross = row[:, 0]+row[:, 2] if j == 1 else row[:, 1]
        values.append(cross / row[:, :4].sum(1))
    return 100*np.array(values)


def estimate(values):
    return np.stack([values[:, 0], np.sqrt(values.shape[1]-2)*np.std(values[:, 1:], axis=1)], axis=1)


def window_ratio(points, image):
    """Unsmooth 30 degree output density over LED centres and angular midpoints."""
    phases = np.sort(np.arctan2(points[:, 1], points[:, 0]))
    radius = np.hypot(*points.T).mean()
    between = phases+.5*np.diff(np.r_[phases, phases[0]+2*np.pi])
    def windows(angles):
        use = np.zeros_like(R, dtype=bool)
        for a in angles:
            use |= (X-radius*np.cos(a))**2+(Y-radius*np.sin(a))**2 <= .9**2
        return image[use].mean()
    return windows(phases)/windows(between)


def analyse(d, folder):
    folder.mkdir(exist_ok=True, parents=True)
    summary, transfer, ledger, paired, profiles = {}, [], [], [], {}
    baseline = jackknife(d["batch"]["nominal"][:, :N_SCAN//BLOCK])
    base_b = jackknife(d["batch"]["pass_b"])
    for name, samples in d["batch"].items():
        maps = d["maps"][name]
        n = BLOCK * samples.shape[1]
        counts = samples.sum(1, dtype=np.int64)
        metrics = jackknife(samples)
        main = estimate(metrics)
        item = dict(paths=76*n, unresolved=counts[:, 8:10].sum())
        for metric, (value, se) in zip(("front", *RID), main, strict=True):
            label = metric if metric == "front" else metric+"_adjacent"
            item[label+"_pct"], item[label+"_se_pp"] = value, se
        item["middle_on_between"] = window_ratio(d["leds"][RINGS[1]], maps[1, 1])
        summary[name] = item
        if name in SCANS:
            paired_base = base_b if name in TEST_B else baseline
            origin = "pass_b" if name in TEST_B else "nominal_subset"
            delta = estimate(metrics-paired_base)
            for k, metric in enumerate(("front", *RID)):
                paired.append([name, metric, origin, paired_base[k, 0], main[k, 0], *delta[k]])
        for ref, row in zip(REFS, counts, strict=True):
            ledger.append([name, ref, n, *row])
        for i, s in enumerate(RINGS):
            total = counts[s].sum(0)
            face, sent = total[:4].sum(), total[:10].sum()
            nominal = 100*total[:4]/face
            contour = 100*(total[12]+total[2] if i == 1 else total[0]+total[1]-total[12])/face
            transfer.append([name, RID[i], 100*face/sent, 100*total[10]/sent,
                             *nominal, main[i+1, 0], contour])
        if name in FULL:
            for label, (r0, r1) in BANDS.items():
                use = (R>=r0)&(R<r1)
                field = maps[0 if label == "edge" else RID.index(label), 0]
                pixels = np.bincount(SECTORS[use], minlength=72)
                flux = np.bincount(SECTORS[use], weights=field[use], minlength=72)
                profiles[name, label] = np.c_[np.arange(72)*5, pixels, flux,
                                               100*(flux/pixels)/(flux.sum()/pixels.sum())]
    d.update(summary=summary, transfer=transfer, profiles=profiles)
    table(folder/"summary.csv", ["case", *summary["nominal"]],
          ([k, *row.values()] for k, row in summary.items()))
    table(folder/"paired.csv", "case metric reference reference_pct case_pct delta_pp paired_se_pp".split(), paired)
    table(folder/"transfer.csv", ("case source front_pct cone30_pct to_outer_pct to_middle_pct to_inner_pct "
                                  "to_centre_pct adjacent_pct contour_adjacent_pct").split(), transfer)
    table(folder/"ledger.csv", ["case", "reference", "emitted", *FIELDS], ledger)
    table(folder/"profile.csv", "case band angle_deg pixel_count face_count relative_density_pct".split(),
          ([case, band, int(angle), int(pix), int(flux), pct] for (case, band), values in profiles.items()
           for angle, pix, flux, pct in values))
    coupons = {}
    for name in ("nominal", *HIGH):
        for t in (.8, 1.5):
            row = coupon(t, parameters(name))
            coupons[name, t] = [*row, 100*row[1]/row[0], 100*row[4]/row[0]]
    d["coupons"] = coupons
    table(folder/"coupons.csv", ("case thickness_mm sent transmitted reflected absorbed cone30 "
                                  "ballistic ballistic_theory_pct total_pct cone30_pct").split(),
          ([name, t, *v] for (name, t), v in coupons.items()))
    return d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE/"data")
    parser.add_argument("--out", type=Path, required=True, help="Directory for data/, images/ and bench.html")
    args = parser.parse_args()
    d = analyse(load(args.data), args.out/"data")
    from charts import charts
    from bench import build
    charts(d, args.out/"images")
    build(d, args.out/"bench.html")
    for name, row in d["summary"].items():
        print(f"{name:18}  front {row['front_pct']:.3f}%  middle spill {row['middle_adjacent_pct']:.3f}%")


if __name__ == "__main__":
    main()
