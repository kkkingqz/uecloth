"""Distance to the nearest sampled body vertex, by pattern row (mm)."""

from pathlib import Path
import sys
import numpy as np
from scipy.spatial import cKDTree
from prepare import frames


def rows(g):
    h = np.full(len(g["start"]), np.inf)
    panel = g["panel"] != "waistband"
    np.minimum.at(h, g["labels"][panel], g["uv"][panel, 1])
    h[np.unique(g["labels"][~panel])] = -20
    return h


if __name__ == "__main__":
    src = Path(sys.argv[1])
    g = np.load(src / "W49.npz")
    h = rows(g)
    print("row_mm,points,median_mm,near8_pct,p90_mm")
    sample = []
    for name, _, _, b, x in frames(src):
        for k in np.linspace(0, len(x) - 1, 9, dtype=int):
            sample.append(cKDTree(b[k]).query(x[k])[0] * 1000)
    dist = np.array(sample)
    for i in range(-20, 400, 20):
        mask = (h >= i) & (h < i + 20)
        r = dist[:, mask]
        print(
            i,
            mask.sum(),
            round(np.median(r), 2),
            round(100 * np.mean(r < 8), 2),
            round(np.percentile(r, 90), 2),
            sep=",",
        )
