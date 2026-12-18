"""Common start at rest. Read S from the existing no-clothing run instead of repeating it."""

import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "StandingGravity"))
from measure import table

rows = []
for key in ("S", "B", "T"):
    src = Path(os.environ["CONTACT"]) if key == "S" else Path(key)
    folder = src / ("inertia" if key == "S" else "free")
    rig = np.load((Path(os.environ["S_DENSE"]) if key == "S" else src) / "rig.npz")
    poses = np.load(src / "targets.npz")
    run = np.load(folder / "trajectory.npz")
    audit = json.loads((folder / "audit.json").read_text())
    assert audit["counts"]["pressure"] == 1
    assert np.unique(poses["index"][:40]).size == 1
    assert not poses["tail"][:40].any()
    assert not np.load(folder / "drive.npz")["acc"][:40].any()
    ids = run["ids"]
    if key == "S":
        reference_ids = ids
        reference_scale = audit["scale"]
    np.testing.assert_array_equal(ids, reference_ids)
    assert audit["scale"] == reference_scale
    targets = poses["p"][poses["index"][0], ids]
    x = run["x"][:40, : len(ids)].astype(float)
    np.testing.assert_allclose(x[0], targets, atol=1.0e-7)
    delta = (x - targets) * 1000
    labels = np.array([k.split(".")[0] for k in rig["zones"]])
    weights = rig["region_weights"][ids]
    for zone in dict.fromkeys(labels[1:]):
        select = weights[:, labels == zone].sum(1) > 0.35
        distance = np.linalg.norm(delta[:, select], axis=2)
        rows.append(
            {
                "body": key,
                "region": zone,
                "mass_total_kg": run["mass"].sum(),
                "avg_down_39_mm": -delta[39, select, 2].mean(),
                "max_39_mm": distance[39].max(),
                "peak_0_39_mm": distance.max(),
            }
        )
table(Path("standing.csv"), rows)
