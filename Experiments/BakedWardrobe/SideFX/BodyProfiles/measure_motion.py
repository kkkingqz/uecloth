"""Audit the Vellum surface, the moving core and an optional export limit separately."""

import json
import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "RepeatedMotion"))
from evaluate import contacts, rig

# isort: split
from diagnose import table, volume
from joints import bake_arms

key = str(rig["body_id"])
assert Path.cwd().name == key
assert json.loads(Path("free/exit.json").read_text())["exit"] == 0
info = json.loads(Path("free/audit.json").read_text())
assert info["counts"]["pressure"] == 1
preset = json.loads(Path(os.environ["SF7_PRESET"]).read_text())
targets = np.load("targets.npz")
p, c, ix = targets["p"], targets["c"], targets["index"]
run = np.load("free/trajectory.npz")
x = run["x"].astype(float) * 1000
ids = run["ids"]
f = run["faces"]
assert len(x) == len(ix) == 318 and np.isfinite(x).all()
active = run["mobility"] > 0
np.testing.assert_array_equal(run["mobility"][: len(ids)], rig["mobility"][ids])
mass = run["mass"]
assert (mass[active] > 0).all() and (mass[~active] == 0).all()
np.testing.assert_allclose(
    run["stiffness"],
    mass * 9.81 / np.maximum(0.00001, info["scale"] * run["mobility"] ** 1.5),
    rtol=1.0e-5,
)
# Integrate the rig independently of the mass attributes on the simulated shell. A fixed edge can have zero mass.
faces = rig["faces"]
a, b, e = rig["vertices_cm"][faces].transpose(1, 0, 2) * 0.01
area = 0.5 * np.linalg.norm(np.cross(b - a, e - a), axis=1)
weight = rig["mobility"] > 0
estimate = 4 * np.sum(area * (weight * rig["mass_scale"])[faces].mean(1))
np.testing.assert_allclose(mass.sum(), estimate, rtol=1.0e-5)
v0 = volume(x[0], f)
assert v0 > 0
labels = np.array([k.split(".")[0] for k in rig["zones"]])
regions = {
    name: rig["region_weights"][ids][:, labels == name].sum(1) > 0.35
    for name in dict.fromkeys(labels[1:])
}
rows = []
for start in range(0, len(x), 12):
    sl = slice(start, start + 12)
    pose = p[ix[sl]].astype(float) * 1000
    core = c[ix[sl]].astype(float) * 1000
    current = pose.copy()
    current[:, ids] = x[sl, : len(ids)]
    raw = contacts(pose, core, current)
    delta = current[:, ids] - pose[:, ids]
    current[:, ids] = pose[:, ids] + bake_arms(ids, delta, preset["limit"])
    limited = contacts(pose, core, current)
    for k, hit in enumerate(raw):
        i = start + k
        offset = np.linalg.norm(delta[k], axis=1)
        row = {
            "body": key,
            "frame": i,
            "chest_down_mm": -delta[k, regions["chest"], 2].mean(),
            "volume_pct": 100 * (volume(x[i], f) / v0 - 1),
            "skin_add": hit[6:9].sum(),
            "arm": hit[8],
            "knee": hit[7],
            "skin_core": hit[9:12].sum(),
            "core_self": hit[15],
            "skin_add_limited": limited[k, 6:9].sum(),
            "skin_core_limited": limited[k, 9:12].sum(),
        }
        for name, mask in regions.items():
            row[name + "_mm"] = offset[mask].max()
        rows.append(row)
table(Path("response.csv"), rows)
# P0 covers the same phase in the same time, but the pelvis travels further on T.
root = list(rig["labels"]).index("root")
root_mm = (targets["m"][:, root] @ np.r_[rig["bone_heads_cm"][root], 1])[:, 2] * 10
summary = []
for name, lo, hi in [
    ("standing", 39, 40),
    ("arms", 40, 164),
    ("squat", 164, 218),
    ("turn", 218, 248),
    ("stop", 248, 318),
    ("all", 0, 318),
]:
    chunk = rows[lo:hi]
    row = {
        "body": key,
        "phase": name,
        "frames": len(chunk),
        "mass_kg": mass.sum(),
        "neutral_ml": v0,
        "root_z_range_mm": np.ptp(root_mm[lo:hi]),
        "root_z_speed_m_s": np.abs(np.diff(root_mm[lo:hi])).max(initial=0) * 0.06,
        "volume_abs_pct": max(abs(q["volume_pct"]) for q in chunk),
    }
    for field in (
        "skin_add",
        "arm",
        "knee",
        "skin_core",
        "core_self",
        "skin_add_limited",
        "skin_core_limited",
    ):
        row[field + "_frames"] = sum(int(q[field] > 0) for q in chunk)
    for field in regions:
        row[field + "_mm"] = max(q[field + "_mm"] for q in chunk)
    summary.append(row)
table(Path("motion.csv"), summary)
print(summary[-1])
