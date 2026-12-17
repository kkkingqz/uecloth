"""SF5. Compare coverage at the same material locations, independent of the number of triangles."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from common import Metric, norm, table


def load(path):
    with path.open() as stream:
        rows = [{k: float(v) for k, v in row.items() if k != "body"} for row in csv.DictReader(stream)]
    assert [r["index"] for r in rows] == list(range(211))
    return rows


def rounded(row):
    return {k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v for k, v in row.items()}


def device(name):
    d = Path(name)
    meta, exit_info, tele = [
        json.loads((d / (stem + ".json")).read_text()) for stem in ("audit", "exit", "telemetry")
    ]
    assert exit_info["exit"] == 0 and meta["frames"] == 211
    sm = [r["sample"] for r in tele["data"] if r["sample"] and r["sample"][1] > 0]
    assert sm
    return meta, rounded(
        {
            "case": name,
            "mass_g": meta["mass_g"],
            "cook_s": meta["cook_s"],
            "elapsed_s": exit_info["elapsed_s"],
            "abc_bytes": (d / "tee.abc").stat().st_size,
            "gpu_mib": max(r["process_mib"] or 0 for r in tele["data"]),
            "active_samples": len(sm),
            "constraints": meta["constraints"],
            "rest_max_mm": meta["rest_max_mm"],
        }
    )


def summarize(name, base):
    d = Path(name)
    rows = load(d / "frames.csv")
    blender = load(d / "blender.csv")
    track = rows[30:]
    start, peak, end = track[0], track[90], track[-1]
    assert peak["angle"] == 113 and [r["phase"] for r in track] == list(range(181))
    path = np.load(d / "shirt_cm.npy", mmap_mode="r")
    g = Metric(d) if name == "dense" else base
    hits = [r for r in track if r["hits"]]
    folds = [r for r in track if r["folds"]]
    deepest = max(track, key=lambda r: r["sampled_mm"])
    stats = {
        "case": name,
        "points": len(g.form),
        "triangles": len(g.tri),
        "start_mm": start["hem_mm"],
        "top_mm": peak["hem_mm"],
        "rise_mm": peak["hem_mm"] - start["hem_mm"],
        "max_rise_mm": max(r["hem_mm"] for r in track) - start["hem_mm"],
        "cuff_mm": peak["cuff_mm"],
        "side_mm": peak["side_mm"],
        "end_mm": end["hem_mm"],
        "return95_mm": end["drift95_mm"],
        "hits": len(hits),
        "folds": len(folds),
        "both": sum(bool(r["hits"] and r["folds"]) for r in track),
        "first": hits[0]["phase"] if hits else "",
        "last": hits[-1]["phase"] if hits else "",
        "worst_phase": deepest["phase"] if hits else "",
        "depth_mm": deepest["sampled_mm"],
        "worst_parent": int(deepest["worst_face"]) // (4 if name == "dense" else 1) if hits else "",
        "settle_hits": sum(bool(r["hits"]) for r in rows[:30]),
        "settle_folds": sum(bool(r["folds"]) for r in rows[:30]),
        "top_gap_mm": peak["gap_median_mm"],
        "top_faces": peak["faces"],
        "over": sum(int(r["over"]) for r in track),
        "max_ratio": max(r["ratio"] for r in track),
        "speed_end_mm_s": end["speed_mm_s"],
        "blender_hits": sum(bool(r["hits"]) for r in blender[30:]),
        "blender_folds": sum(bool(r["folds"]) for r in blender[30:]),
        "unwrapped": sum(1 - int(r["wrapped"]) for r in blender),
        "disagree": sum(
            any(bool(a[k]) != bool(b[k]) for k in ("hits", "folds")) for a, b in zip(rows, blender)
        ),
        "abc_mm": max((r["error_mm"] for r in blender if "error_mm" in r), default=""),
        "uv_max_nm": max((r["uv_max"] * 1e9 for r in blender if "uv_max" in r), default=""),
    }
    area = np.linalg.det(g.uv[:, 1:]) * 0.5
    np.testing.assert_allclose(area.sum(), np.linalg.det(base.uv[:, 1:]).sum() * 0.5)
    centers = base.form[base.tri].mean(1)
    if name == "dense":
        # Inherit parent bands even when a subface crosses the material boundary.
        centers = centers.repeat(4, axis=0)
        np.testing.assert_allclose(area.reshape(-1, 4).sum(1), np.linalg.det(base.uv[:, 1:]) * 0.5)
    x, y, z = centers.T
    regions = {
        "all": z > 0,
        "armhole": (abs(x) >= 14) & (z >= 35),
        "front_chest": (abs(x) < 18) & (y < -9) & (z >= 33) & (z < 40),
        "hem": z < 20,
    }
    metrics = []
    for i in (30, 120, 153, 175, 210):
        stretch = g.stretch(path[i])
        ratio = (stretch / g.scale).max(1)
        assert (ratio > 1).sum() == rows[i]["faces"]
        for label, mask in regions.items():
            metrics.append(
                rounded(
                    {
                        "case": name,
                        "phase": i - 30,
                        "region": label,
                        "area_cm2": area[mask].sum(),
                        "over_area_pct": 100 * area[mask & (ratio > 1)].sum() / area[mask].sum(),
                        "ratio95": np.percentile(ratio[mask], 95),
                        "ratio_max": ratio[mask].max(),
                        "across": np.median(stretch[mask, 0]),
                        "along": np.median(stretch[mask, 1]),
                    }
                )
            )
    return rounded(stats), metrics, rows


def retention(base, fine, err):
    d = Path("retained")
    g = Metric(d)
    ids = np.load(d / "mapping.npz")["ids"]
    np.testing.assert_array_equal(ids[: len(base.form)], np.arange(len(base.form)))
    x = np.load(d / "shirt_cm.npy")
    np.testing.assert_array_equal(fine[:, ids], x)
    dropped = ~np.isin(np.arange(len(base.form), fine.shape[1]), ids)
    rows = load(d / "frames.csv")
    imported = load(d / "blender.csv")
    for a, b in zip(rows, imported):
        assert all(bool(a[key]) == bool(b[key]) for key in ("hits", "folds"))
    active = rows[30:]
    over = (g.stretch(x[120]) / g.scale).max(1) > 1
    area = np.linalg.det(g.uv[:, 1:])
    stats = rounded(
        {
            "points": len(ids),
            "faces": len(g.tri),
            "hits": sum(bool(r["hits"]) for r in active),
            "folds": sum(bool(r["folds"]) for r in active),
            "blender_hits": sum(bool(r["hits"]) for r in imported[30:]),
            "blender_folds": sum(bool(r["folds"]) for r in imported[30:]),
            "unwrapped": sum(1 - r["wrapped"] for r in imported),
            "top_over_pct": 100 * area[over].sum() / area.sum(),
            "over_frames": sum(r["over"] > 0 for r in active),
            "dropped_chord_max_mm": err[30:, dropped].max(initial=0),
            "dropped_chord_p95_mm": np.percentile(err[30:, dropped], 95) if dropped.any() else 0,
            "return95_mm": np.percentile(norm(x[-1] - x[30]) * 10, 95),
        }
    )
    table(Path("compact.csv"), [stats])


def compare(p0):
    base = Metric(p0)
    (old, a), (new, b) = map(device, ("original", "dense"))
    for key in ("material", "solver"):
        assert old[key] == new[key]
    np.testing.assert_allclose(old["mass_g"], new["mass_g"], rtol=1e-6)
    table(Path("devices.csv"), [a, b])
    groups = []
    runs = []
    frames = {}
    for name in ("original", "dense", "reduced"):
        stats, metrics, rows = summarize(name, base)
        groups.extend(metrics)
        runs.append(stats)
        frames[name] = rows
    table(Path("regions.csv"), groups)
    table(Path("summary.csv"), runs)
    fine = np.load("dense/shirt_cm.npy", mmap_mode="r")
    small = np.load("reduced/shirt_cm.npy", mmap_mode="r")
    np.testing.assert_array_equal(fine[:, :1615], small)
    np.testing.assert_array_equal(np.load("original/shirt_cm.npy", mmap_mode="r")[0], small[0])
    # The subdivision numbers the new points in lexicographic edge order.
    mid = small[:, base.edges].mean(2)
    err = norm(fine[:, 1615:] - mid) * 10
    assert err[0].max() < 0.001
    retention(base, fine, err)
    timeline = []
    for i in range(211):
        r = {
            "index": i,
            "phase": max(i - 30, 0),
            "angle": frames["dense"][i]["angle"],
            "chord95_mm": np.percentile(err[i], 95),
            "chord_max_mm": err[i].max(),
        }
        for name, rows in frames.items():
            for k in ("hits", "folds", "sampled_mm", "hem_mm", "ratio"):
                r[name + "_" + k] = rows[i][k]
        assert r["reduced_hem_mm"] == r["dense_hem_mm"]
        timeline.append(rounded(r))
    table(Path("timeline.csv"), timeline)


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
