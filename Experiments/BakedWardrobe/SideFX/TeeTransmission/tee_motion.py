"""Localise garment motion in fixed P0 material regions. Coordinates in cm, output in mm."""

import json
import sys
from pathlib import Path

import numpy as np
import torch
from model import Model, norm, table
from shape import Probe
from variants import offset

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "PPFTee"))
from analyze import Checker

bands = [
    ("hem", 0, 20),
    ("waist", 20, 27),
    ("lower_chest", 27, 33),
    ("chest", 33, 40),
    ("armhole", 40, 47),
]


def groups(x):
    a, b, z = x.T
    for label, lo, hi in bands:
        mask = (z >= lo) & (z < hi)
        for sector, ids in [("front", b < -9), ("back", b > 0), ("side", (b >= -9) & (b <= 0))]:
            yield label, sector, mask & ids & (abs(a) < 18)


def gap(probe, skin, shirt):
    p, n = probe.planes(skin, torch.from_numpy(shirt))
    return ((shirt - p.numpy()) * n.numpy()).sum(1) * 10


def rounded(row):
    return {k: round(float(v), 5) if isinstance(v, (float, np.floating)) else v for k, v in row.items()}


def analyze(p0, p1, p3, base, job, case):
    k = "B" if case == "refB" else "S"
    m = Model(p0, p1, k)
    g = m.g
    d = job / case
    x = np.load(d / "shirt_cm.npy")
    assert x.shape == (121, 1615, 3)
    audit = json.loads((d / "audit.json").read_text())
    assert audit["trial"] == case and audit["frames"] == 121
    assert audit["material"]["stretchstiffnessexp"] == ("6" if case == "stiff" else "4")
    data = dict(np.load(p3 / k / "input.npz"))
    np.testing.assert_array_equal(x[0], data["start"].astype("f").astype(float) * 100)
    poses = np.load(p0 / k / "arms_up.npz")["transform_cm"]
    delta = np.load(d / "collider_delta_m.npy")
    np.testing.assert_array_equal(delta, offset(data["body"], case))
    target = (data["body"] + delta).astype("f").astype(float) * 100
    if case in ("refS", "refB"):
        old = np.load(base / "baseline" / k / "shirt_cm.npy")[:121]
        np.testing.assert_allclose(old, x, rtol=0, atol=0.0001)
        print(case, "max difference SF4 mm", norm(old - x).max() * 10)
    probe = Probe(job, m)
    checker = Checker(job, g, m.tri)
    frames = []

    # Reject local face reversals caused by the offset. This is not a global intersection test.
    def normals(pts):
        a, b, c = pts[m.tri].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    if delta.any():
        for j in range(91):
            before = normals(data["body"][j])
            after = normals(data["body"][j] + delta)
            assert np.all((before * after).sum(1) > 0)
    for i, shirt in enumerate(x):
        j = max(0, i - 30)
        y = np.ascontiguousarray(target[j])
        hits, self_hits, _ = checker.check(np.ascontiguousarray(shirt), y, y)
        # Original P1 reference stays fixed when the diagnostic collider changes.
        cuff, side, hem = m.shifts(poses[j], data["body"][j] * 100, shirt)
        frames.append(
            rounded(
                {
                    "case": case,
                    "i": i,
                    "phase": j,
                    "cuff": cuff,
                    "side": side,
                    "hem": hem,
                    "world_hem": np.median(shirt[m.hem, 2]) * 10,
                    "hits": int(hits),
                    "self_hits": int(self_hits),
                    "speed": norm(shirt - x[max(0, i - 1)]).mean() * 600,
                }
            )
        )
    checker.close()
    table(d / "motion.csv", frames)
    regions = []
    for i in (30, 45, 72, 90, 99, 120):
        shirt = x[i]
        sep = gap(probe, np.ascontiguousarray(target[i - 30]), shirt)
        strain = g.stretch(shirt)
        center = g.form[g.tri].mean(1)
        for (label, sector, idx), (_, _, faces) in zip(groups(g.form), groups(center)):
            if not idx.any() or not faces.any():
                continue
            regions.append(
                rounded(
                    {
                        "case": case,
                        "i": i,
                        "band": label,
                        "sector": sector,
                        "n": int(idx.sum()),
                        "rise": np.median((shirt - x[30])[idx, 2]) * 10,
                        "median_gap": np.median(sep[idx]),
                        "within_4mm": (sep[idx] <= 4).mean(),
                        "across": np.median(strain[faces, 0]),
                        "along": np.median(strain[faces, 1]),
                        "along95": np.percentile(strain[faces, 1], 95),
                    }
                )
            )
    table(d / "regions.csv", regions)
    # Virtual rigid lift isolates collision geometry. This does not simulate draping.
    sweep = []
    for mm in (0, 10, 30, 60):
        shifted = x[30] + [0, 0, mm / 10]
        sep = gap(probe, np.ascontiguousarray(target[0]), shifted)
        for label, sector, idx in groups(g.form):
            if idx.any():
                sweep.append(
                    rounded(
                        {
                            "case": case,
                            "lift": mm,
                            "band": label,
                            "sector": sector,
                            "n": int(idx.sum()),
                            "inside": int((sep[idx] < 0).sum()),
                            "depth95": np.percentile(np.maximum(0, -sep[idx]), 95),
                            "deepest": max(0, -sep[idx].min()),
                        }
                    )
                )
    table(d / "clearance.csv", sweep)
    a, b = frames[30], frames[-1]
    return rounded(
        {
            "case": case,
            "collider_change_max_mm": norm(delta).max() * 1000,
            "settled": a["hem"],
            "top": b["hem"],
            "rise": b["hem"] - a["hem"],
            "rise_from45": b["hem"] - frames[45]["hem"],
            "world_rise": b["world_hem"] - a["world_hem"],
            "cuff": b["cuff"],
            "side": b["side"],
            "settle_speed": a["speed"],
            "top_speed": b["speed"],
            "hits": sum(f["hits"] > 0 for f in frames),
            "self_hits": sum(f["self_hits"] > 0 for f in frames),
            "top_over": g.limits(x[-1])[1],
            "ratio": g.limits(x[-1])[0],
        }
    )


if __name__ == "__main__":
    args = list(map(Path, sys.argv[1:6]))
    rows = []
    for case in sys.argv[6:]:
        row = analyze(*args, case)
        print(row, flush=True)
        rows.append(row)
    table(args[-1] / "summary.csv", rows)
