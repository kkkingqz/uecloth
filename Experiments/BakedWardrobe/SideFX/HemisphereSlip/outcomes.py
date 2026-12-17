"""Matched controls and selected time samples from the saved, full-length measurements."""

import csv

import numpy as np
from metrics import save

with open("timeline.csv") as f:
    rows = list(csv.DictReader(f))
keys = [0, 36, 48, 54, 60, 63, 64, 65, 66, 68, 70, 72, 78, 84, 90, 96, 114, 138, 164]
save("poses.csv", [r for r in rows if int(r["frame"]) in keys])
pairs = []
for test, base in [
    ("gravity", "gravity_still"),
    ("yield_weight", "yield_weight_still"),
    ("light", "light_still"),
    ("high", "repeat"),
    ("yielding", "yield_repeat"),
]:
    a, b = [[r for r in rows if r["case"] == c] for c in (test, base)]

    def geo(c):
        return np.load(c + "/trajectory.npz")["positions"]

    delta = np.linalg.norm(geo(test) - geo(base), axis=2) * 1000
    for i, (u, v) in enumerate(zip(a, b, strict=True)):
        assert u["frame"] == v["frame"] == str(i)
        values = {k: float(u[k]) - float(v[k]) for k in ("apex_y", "mark_y", "center_y", "upper_ml")}
        pairs.append(dict(case=test, base=base, frame=i, **values, max_point_mm=delta[i].max()))
save("pairs.csv", pairs)
