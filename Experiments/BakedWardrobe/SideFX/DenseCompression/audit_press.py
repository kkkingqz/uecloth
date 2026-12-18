"""Audit all recorded frames against the full external mesh and the inner shell."""

import os
import sys
from pathlib import Path

import numpy as np
from textile import END, SETTLE

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TissueMotion"))
from diagnose import check, reserve, rig, table

FIELDS = [
    "new_self",
    "core",
    "core_self",
    "reference_self",
    "reference_core",
    "contact",
    "cloth_self",
    "rigid_contact",
    "nearest_mm",
    "cloth_near",
    "skin_near",
    "chest_self",
    "abdomen_self",
    "chest_core",
    "abdomen_core",
    "regional_contact",
]


def read(folder):
    with np.load(folder / "trajectory.npz") as run, np.load(folder / "garment.npz") as garment:
        ids = run["ids"].astype("i")
        raw = run["x"].astype(float) * 1000
        expected = SETTLE if folder.name.startswith("capcheck_") else END
        assert len(raw) == expected + 1 and np.isfinite(raw).all()
        p = rig["vertices_cm"].astype(float) * 10
        y = np.ascontiguousarray(raw[:, : len(ids)])
        z = np.ascontiguousarray(raw[:, int(garment["n"]) :])
        f = np.ascontiguousarray(garment["f"], "i")
        assert len(garment["grip"]) == z.shape[1]
        return p, ids, y, z, f


def audit(folder):
    p, ids, y, z, f = read(folder)
    # An invalid chamber can already deform the skin before the grips move.
    # Always compare against a separate unloaded run, including the initial interval.
    with np.load(Path(os.environ["MATERIAL"]) / "main/trajectory.npz") as free:
        np.testing.assert_array_equal(free["ids"], ids)
        p[ids] = free["x"][120, : len(ids)].astype(float) * 1000
    core = reserve["v"].astype(float)
    parts = []
    for i in range(0, len(z), 32):
        batch = slice(i, i + 32)
        k = len(z[batch])
        parts.append(
            check(np.repeat(p[None], k, 0), np.repeat(core[None], k, 0), ids, y[batch], (z[batch], f))
        )
    a = np.vstack(parts)
    table(folder / "pairs.csv", [dict(frame=t, **dict(zip(FIELDS, v))) for t, v in enumerate(a)])
    print(folder, "max", a.max(0), "sample", a[min(102, len(a) - 1)], flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        audit(Path(name))
