"""Diagnostic export only. Leave the physical trajectory untouched."""

import json
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(d / p) for p in ("DenseCompression", "RepeatedMotion")]
from audit_press import FIELDS
from diagnose import check, table
from joints import bake_arms

case = Path(sys.argv[1])
track = np.load("targets.npz" if case.name == "skirt" else "lift_targets.npz")
src = np.load(case / "trajectory.npz")
gear = np.load(case / "garment.npz")
cfg = json.loads(Path(sys.argv[2]).read_text())
assert cfg["cap"]
ids = src["ids"].astype("i")
p, c, ix = track["p"], track["c"], track["index"]
tri = np.ascontiguousarray(gear["f"], "i")
x = src["x"]
rows = []
for i in range(0, len(ix), 16):
    sl = slice(i, i + 16)
    pose = p[ix[sl]].astype(float) * 1000
    q = c[ix[sl]].astype(float) * 1000
    nominal = pose[:, ids]
    raw = x[sl, : len(ids)].astype(float) * 1000
    moved = np.ascontiguousarray(nominal + bake_arms(ids, raw - nominal, cfg["limit"]))
    tool = np.ascontiguousarray(x[sl, int(gear["n"]) :], float) * 1000
    counts = check(pose, q, ids, moved, (tool, tri))
    for j, hit in enumerate(counts):
        rows.append(
            dict(
                frame=i + j,
                change_mm=np.linalg.norm(raw[j] - moved[j], axis=1).max(),
                **dict(zip(FIELDS, hit)),
            )
        )
table(case / "arm_check.csv", rows)
for k in ["new_self", "contact", "cloth_self", "core"]:
    print(k, sum(int(row[k] > 0) for row in rows), int(sum(row[k] for row in rows)))
