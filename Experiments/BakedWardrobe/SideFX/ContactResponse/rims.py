"""Bending of the *outer* surface along both cut lines, ignoring internal cap faces."""

import numpy as np


def measure():
    with np.load("split/partition.npz") as data:
        n = int(data["base"])
        lid = data["faces"][: data["ends"][0]]
        lid = lid[(lid >= n).any(1)]
        edges = np.sort(lid, axis=1)[:, :2]
        assert len(np.unique(edges)) == len(lid)
    with np.load("strip_fast/trajectory.npz") as original:
        outer = original["faces"]
    lookup = {(a, b): i for i, f in enumerate(outer) for a, b in zip(f, np.roll(f, -1))}
    pair = np.array([[lookup[u, v], lookup[v, u]] for u, v in edges])
    rows = []
    for name in ("strip_fast", "rim", "split", "front_fast", "splitfront"):
        with np.load(name + "/trajectory.npz") as data:
            # First n points also provide the stitched display surface for split volumes.
            x = data["x"][:, outer[pair]].astype(float)
        normals = np.cross(x[:, :, :, 1] - x[:, :, :, 0], x[:, :, :, 2] - x[:, :, :, 0])
        normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
        angle = np.rad2deg(np.arccos(np.clip((normals[:, :, 0] * normals[:, :, 1]).sum(2), -1, 1)))
        assert np.isfinite(angle).all()
        for t in (0, 30, 102, 168):
            rows.append(
                {
                    "run": name,
                    "frame": t,
                    "edges": len(edges),
                    "rim95_deg": np.percentile(angle[t], 95),
                    "peak_deg": angle[t].max(),
                    "change95_deg": np.percentile(abs(angle[t] - angle[-1]), 95),
                    "peak_all_deg": angle.max(),
                }
            )
    return rows
