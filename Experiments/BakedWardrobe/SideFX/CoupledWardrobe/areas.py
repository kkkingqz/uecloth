"""Locate additional self-crossings relative to the matching skinned pose."""

import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "RepeatedMotion"))
from evaluate import contacts

# isort: split
from diagnose import table

case = Path(sys.argv[1])
pose = np.load("targets.npz" if case.name == "skirt" else "lift_targets.npz")
data = np.load(case / "trajectory.npz")
p, c, ix = pose["p"], pose["c"], pose["index"]
x, ids = data["x"], data["ids"]
rows = []
for i in range(0, len(ix), 16):
    sl = slice(i, i + 16)
    skin = p[ix[sl]].astype(float) * 1000
    core = c[ix[sl]].astype(float) * 1000
    surface = skin.copy()
    surface[:, ids] = x[sl, : len(ids)].astype(float) * 1000
    for j, r in enumerate(contacts(skin, core, surface)):
        rows.append({"frame": i + j, "other": r[6], "knee": r[7], "arm": r[8]})
if (case / "frames.csv").exists():
    counts = np.genfromtxt(case / "frames.csv", names=True, delimiter=",")["new_self"]
    np.testing.assert_array_equal(
        counts, [sum(row[k] for k in ("arm", "knee", "other")) for row in rows]
    )
table(case / "areas.csv", rows)
for k in ("arm", "knee", "other"):
    print(k, sum(row[k] > 0 for row in rows), sum(row[k] for row in rows))
