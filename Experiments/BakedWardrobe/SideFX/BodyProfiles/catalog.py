"""Check the high-resolution moving skin against Reserve for every unique P0 pose."""

from pathlib import Path
import numpy as np
from poses import targets, src, m
from motions import CLIPS, table
from evaluate import contacts

np.testing.assert_array_equal(m, np.load("targets.npz")["m"])
clips = {k: np.load(src / (k + ".npz"))["transform_cm"].astype(float) for k in CLIPS}
unique, index = np.unique(np.concatenate(list(clips.values())), axis=0, return_inverse=True)
results = []
for i in range(0, len(unique), 16):
    p, c, _ = targets(unique[i : i + 16])
    p = p.astype(float) * 1000
    results.extend(contacts(p, c.astype(float) * 1000, p))
    if i % 128 == 0:
        print(i, len(unique), flush=True)
results = np.array(results)
np.savez("catalog.npz", m=unique, index=index.reshape(-1), counts=results)
start = 0
rows = []
for k, mat in clips.items():
    values = results[index.reshape(-1)[start : start + len(mat)]]
    start += len(mat)
    rows.append(
        {
            "clip": k,
            "frames": len(values),
            "core_frames": np.count_nonzero(values[:, 9:12].sum(1)),
            "core_self_frames": np.count_nonzero(values[:, 15]),
            "reference_peak": values[:, :3].sum(1).max(),
        }
    )
table(Path("catalog.csv"), rows)
print(rows)
