"""Use an checked static fit at frame one, without changing the pattern."""

import csv
import sys
from pathlib import Path

import numpy as np

src, folder = map(Path, sys.argv[1:])
row = list(csv.DictReader((folder / "fit.csv").open()))[-1]
assert all(int(row[k]) == 0 for k in ("hits", "folds", "added", "over", "rotated"))
assert float(row["depth_excess_mm"]) < 0.02
fit = np.load(folder / "fit_9.npz")
d = dict(np.load(src / "S/input.npz"))
d["preload_m"] = fit["skin"] * 0.01
d["start"] = fit["shirt"] * 0.01
np.savez("input/S/input.npz", **d)
