"""Subdivide the skinned skeletal targets before Vellum. Never use the old solved skin."""

import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BodyTuning"))
from scene import targets
from surface import apply

if __name__ == "__main__":
    root = Path(os.environ["DENSE"])
    d = np.load(root / "surface.npz")
    mapping = d["start"], d["ids"], d["weight"]
    (p0, c0, p, c), m, index, tail = targets()

    def refined(x):
        return np.stack([apply(mapping, a) / 1000 for a in x]).astype("f")

    fixed = refined(p)
    np.testing.assert_allclose(fixed[index[0]], d["vertices_cm"] / 100, atol=1e-7)
    np.savez(
        "targets.npz",
        p=fixed,
        raw=refined(p0),
        c=(c / 1000).astype("f"),
        raw_core=(c0 / 1000).astype("f"),
        m=m,
        index=index,
        tail=tail,
    )
    print(fixed.shape, index.shape, flush=True)
