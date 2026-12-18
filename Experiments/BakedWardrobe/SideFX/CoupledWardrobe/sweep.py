"""Where the common skin recedes or bulges relative to the same pose without clothing."""

import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "StandingGravity"))
from measure import swept_ml, table, volume

case = Path(sys.argv[1])
is_tee = case.name == "tee"
ref = Path("bare") if is_tee else Path(os.environ["CONTACT"]) / "inertia"
bare = np.load(ref / "trajectory.npz")
wear = np.load(case / "trajectory.npz")
f = wear["faces"]
np.testing.assert_array_equal(f, bare["faces"])
x = bare["x"]
y = wear["x"][:, : x.shape[1]]
ids = wear["ids"]
np.testing.assert_array_equal(ids, bare["ids"])
rig = np.load(Path(os.environ["DENSE"]) / "rig.npz")
labels = np.array([name.split(".")[0] for name in rig["zones"]])
# Assign each face to one original region. Include every cap in the closed volume check.
w = np.zeros((x.shape[1], len(labels)))
w[: len(ids)] = rig["region_weights"][ids]
regions = labels[w[f].sum(1).argmax(1)]
samples = [60, 150, 270] if is_tee else [120, 204, 347, 436]
out = []
for frame in samples:
    base, actual = x[frame].astype(float) * 1000, y[frame].astype(float) * 1000
    flux = swept_ml(base[f], actual[f])
    np.testing.assert_allclose(flux.sum(), volume(actual, f) - volume(base, f), atol=1.0e-5)
    for name in ["all", *np.unique(regions)]:
        values = flux if name == "all" else flux[regions == name]
        shift = np.linalg.norm(actual[: len(ids)] - base[: len(ids)], axis=1)
        if name != "all":
            shift = shift[w[: len(ids), labels == name].sum(1) > 0.35]
        out.append(
            {
                "frame": frame,
                "region": name,
                "in_ml": -np.minimum(values, 0).sum(),
                "out_ml": np.maximum(values, 0).sum(),
                "net_ml": values.sum(),
                "shift_median_mm": np.median(shift),
                "shift95_mm": np.percentile(shift, 95),
            }
        )
table(case / "sweep.csv", out)
