"""Inspect stock Vellum distance-constraint stress. No conversion to Newtons."""

import sys
from pathlib import Path

import numpy as np
from model import norm, table
from tee_motion import groups, rounded


def samples(g, folder):
    x = np.load(folder / "shirt_cm.npy") * 0.01
    for i in (30, 45, 72, 90, 99, 120):
        cache = folder / f"stress-{i}.npz"
        if not cache.exists():
            continue
        data = np.load(cache)
        edges = data["edges"]
        mid = g[edges].mean(1)
        stress = data["stress"].ravel()
        assert stress.shape == (len(edges),) and np.isfinite(stress).all()
        L = norm(x[i, edges[:, 1]] - x[i, edges[:, 0]])
        ratio = L / data["rest"]
        for band, sector, chosen in groups(mid):
            positive = chosen & (ratio > 1.0)
            if not chosen.any():
                continue
            yield rounded(
                {
                    "case": folder.name,
                    "i": i,
                    "band": band,
                    "sector": sector,
                    "n": int(chosen.sum()),
                    "elongated": int(positive.sum()),
                    "median_stress": np.median(stress[chosen]),
                    "stress95": np.percentile(stress[chosen], 95),
                    "median_stretched_stress": np.median(stress[positive]) if positive.any() else "",
                    "median_stretch": np.median(ratio[chosen]),
                }
            )


if __name__ == "__main__":
    p0, job = map(Path, sys.argv[1:3])
    pattern = np.load(p0 / "patterns/G1.npz")["form_cm"].astype(float)
    rows = [r for name in sys.argv[3:] for r in samples(pattern, job / name)]
    table(job / "load.csv", rows)
