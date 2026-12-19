"""Transfer only the opened pose by skin correspondence. Retain every SF7 pattern attribute."""

from pathlib import Path
import os, sys
import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "SideFX/PatternShowcase"))
from place import audit

src = Path(os.environ["S_DATA"])
template = np.load(src / "rig.npz")
rig = np.load(Path(os.environ["SF70"]) / "rig.npz")
np.testing.assert_array_equal(template["faces"], rig["faces"])
x = template["vertices_cm"] * 10
y = rig["vertices_cm"] * 10
tree = cKDTree(x)
for key in ("W09", "W21", "W30", "W44", "W49"):
    g = dict(np.load(src / (key + ".npz")))
    p = g["start"] * 1000
    distance, idx = tree.query(p, 256)
    weight = 1 / (distance**2 + 15**2)
    q = p + np.sum(weight[:, :, None] * (y - x)[idx], axis=1) / weight.sum(1)[:, None]
    count = audit(y[None], rig["faces"], q[None], g["f"])[0]
    a, b = g["edges"].T
    ratio = np.linalg.norm(q[a] - q[b], axis=1) / g["rest"] / 1000
    print(key, *count[:2], *np.percentile(ratio, [0, 99, 100]), flush=True)
    assert not count[:2].any()
    g["start"] = q / 1000
    np.savez(key + ".npz", **g)
