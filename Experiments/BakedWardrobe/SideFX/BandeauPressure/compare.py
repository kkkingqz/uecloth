"""Compare displacement at the same time, removing drift and deformation by gravity."""

import sys
from pathlib import Path

import numpy as np
from analyze import KEYS, area, save, volume


def compare(case, base):
    a, b = [dict(np.load(Path(c) / "trajectory.npz")) for c in (case, base)]
    n = len(a["ids"]) + 1
    faces = a["faces"]
    np.testing.assert_array_equal(faces, b["faces"])
    np.testing.assert_array_equal(a["ids"], b["ids"])
    p, q = [d["positions"][:, :n] for d in [a, b]]
    np.testing.assert_array_equal(p[0], q[0])
    core = a["lobe"]
    if not core.any():
        core = b["lobe"]
    free = np.r_[a["free"], False]
    result = []
    for i in range(len(p)):
        u, v = q[i, faces], p[i, faces]
        va, ca = volume(u)
        vb, cb = volume(v)
        normal = area(u)
        vertex = np.zeros_like(q[i])
        for k in range(3):
            np.add.at(vertex, faces[:, k], normal)
        vertex /= np.linalg.norm(vertex, axis=1)[:, None]
        swept = ((normal + 4 * area((u + v) / 2) + area(v)) * (v - u).mean(1)).sum(1) / 6 * 1e6
        delta = (p[i] - q[i]) * 1000
        disp = (vertex * delta).sum(1)
        dx, dy, dz = delta[core].mean(0)
        np.testing.assert_allclose(swept.sum(), vb - va, atol=1e-6)
        result.append(
            {
                "case": case,
                "base": base,
                "frame": i,
                "skin_x": dx,
                "skin_y": dy,
                "skin_z": dz,
                "left_up": delta[core & (p[0, :, 0] < 0), 2].mean(),
                "right_up": delta[core & (p[0, :, 0] > 0), 2].mean(),
                "centroid_x": cb[0] - ca[0],
                "centroid_y": cb[1] - ca[1],
                "centroid_z": cb[2] - ca[2],
                "inward": -disp[free].min(),
                "outward": disp[free].max(),
                "in_ml": -np.minimum(swept, 0).sum(),
                "out_ml": np.maximum(swept, 0).sum(),
                "volume_ml": vb - va,
            }
        )
    return result


if __name__ == "__main__":
    rows = []
    for key in sys.argv[1:]:
        rows.extend(compare(*key.split("/")))
    save("paired.csv", rows)
    save("effect.csv", [v for v in rows if v["frame"] in KEYS[1:]])
