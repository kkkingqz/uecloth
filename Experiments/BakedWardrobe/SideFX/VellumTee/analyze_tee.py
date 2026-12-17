"""SF4. Apply the P1.3 predicates to the recorded 60 Hz surfaces only."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from model import Model, norm, table
from shape import Probe

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "PPFTee"))
from analyze import Checker


def analyze(p0, p1, p3, job, dest, k, *, dense=False):
    m = Model(p0, p1, k)
    g = m.g
    data = dict(np.load(p3 / k / "input.npz"))
    motion = dict(np.load(p0 / k / "arms_up.npz"))
    np.testing.assert_array_equal(g.tri, data["tri"])
    np.testing.assert_array_equal(m.tri, data["faces"])
    np.testing.assert_array_equal(data["rest"], np.load(p1 / "soft/shared_rest_m.npy"))
    if dense:
        from common import Metric

        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Style3DTee"))
        from subdivide import split

        data, pattern = split(data, dict(np.load(p0 / "patterns/G1.npz")))
        (dest / "patterns").mkdir(exist_ok=True)
        np.savez(dest / "patterns/G1.npz", **pattern)
        g = Metric(dest)
        np.testing.assert_array_equal(g.tri, data["tri"])
    probe = Probe(job, SimpleNamespace(g=g, shirt=g.form, tri=m.tri))
    checker = Checker(job, g, m.tri)
    path = np.load(dest / "shirt_cm.npy")
    assert path.shape == (211, 6263 if dense else 1615, 3)
    assert np.isfinite(path).all()
    np.testing.assert_array_equal(path[0], data["start"].astype("f").astype(float) * 100)
    body = data["body"]
    rows = []
    for i, x in enumerate(path):
        j = max(i - 30, 0)
        skin = np.ascontiguousarray(body[j].astype("f").astype(float) * 100)
        target = np.ascontiguousarray(body[j] * 100)
        x = np.ascontiguousarray(x)
        hits, folds, nominal = checker.check(x, skin, target)
        depth, face = 0.0, -1
        if hits or nominal:
            _, _, depth, face = probe.test(skin, x)[0]
        pts, n = probe.planes(skin, torch.from_numpy(x))
        gap = ((x - pts.numpy()) * n.numpy()).sum(1) * 10
        ratio, faces, edges = g.limits(x)
        cuff, side, hem = m.shifts(motion["transform_cm"][j], target, x[: len(m.shirt)])
        grad = g.inv @ (x[g.tri[:, 1:]] - x[g.tri[:, :1]])
        stretches = norm(grad)
        shear = (grad[:, 0] * grad[:, 1]).sum(1) / np.maximum(stretches.prod(1), 1.0e-12)
        shear = np.degrees(np.arcsin(abs(shear).clip(0, 1)))
        speed = norm(x - path[max(i - 1, 0)]) * 600
        rows.append(
            {
                "body": k,
                "index": i,
                "phase": j,
                "angle": round(float(motion["envelope"][j] * 113), 4),
                "hits": hits,
                "folds": folds,
                "target_hits": nominal,
                "sampled_mm": round(depth, 6),
                "worst_face": int(face),
                "gap_min_mm": round(gap.min(), 5),
                "gap_median_mm": round(np.median(gap), 5),
                "inside": int((gap < 0).sum()),
                "ratio": round(ratio, 7),
                "over": int(ratio > 1),
                "faces": faces,
                "edges": edges,
                "across": round(stretches[:, 0].max(), 6),
                "along": round(stretches[:, 1].max(), 6),
                "shear95": round(np.percentile(shear, 95), 5),
                "cuff_mm": round(cuff, 3),
                "side_mm": round(side, 3),
                "hem_mm": round(hem, 3),
                "drift95_mm": round(np.percentile(norm(x - path[30]) * 10, 95), 3),
                "speed_mm_s": round(speed.mean(), 4),
                "hem_speed_mm_s": round(speed[m.hem].mean(), 4),
            }
        )
    checker.close()
    table(dest / "frames.csv", rows)
    for i in (30, 120, 210):
        print(rows[i])
    print("Hits,folds,over", *[sum(r[key] > 0 for r in rows[30:]) for key in ("hits", "folds", "over")])


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:6]), sys.argv[6])
