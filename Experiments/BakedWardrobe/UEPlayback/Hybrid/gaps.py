"""Where does the deformed body lose contact with the garment? Distances are unsigned."""

import ctypes as ct
import csv
from pathlib import Path
import sys
import numpy as np
from prepare import frames
from bands import rows

src, d = map(Path, sys.argv[1:3])
names = sys.argv[3:]
lib = ct.CDLL(str(d / "gaps.so"))
lib.distances.restype = None


def distance(points, tri, mesh):
    ptr = lambda arr: ct.c_void_p(arr.ctypes.data)
    p = np.ascontiguousarray(points, "d")
    v = np.ascontiguousarray(mesh, "d")
    out = np.empty(len(p), "d")
    lib.distances(len(p), ptr(p), len(tri), ptr(tri), ptr(v), ptr(out))
    return 1000 * out


g = np.load(src / "W49.npz")
h = rows(g)
rig = np.load(src / "rig.npz")
skin = np.ascontiguousarray(rig["faces"], "i")
cloth = np.ascontiguousarray(g["f"], "i")
pins = h < 180
rim = h >= 385
near = []
motion = []
with (d / "Room/support.bin").open("rb") as f:
    _, n, k, _ = np.fromfile(f, "i", 4)
    np.testing.assert_array_equal(np.fromfile(f, "u1", n), pins)
    w = np.fromfile(f, "f", n)
    ids = np.fromfile(f, "i", k)
# Unloaded and loaded skin have the same skeleton. Motion differences are not pressure values.
current = -1
for key, block, first, b, x in frames(src):
    if current != block:
        current = block
        ctl = np.load(src / f"block{block}/free/trajectory.npz")
        pro = ctl["ids"]
        idx, ia, ib = np.intersect1d(pro, ids, return_indices=True)
        un = ctl["x"][:, ia]
    frozen = np.memmap(d / "Frozen" / (key + ".bin"), "f", "r", shape=x.shape)
    assert np.array_equal(frozen[:, pins], x[:, pins])
    assert (frozen[:, ~pins] == x[0, ~pins]).all()
    samples = np.linspace(0, len(x) - 1, 9, dtype=int)
    diff = np.linalg.norm(b[samples][:, idx] - un[first + samples], axis=2) * 1000
    for i in samples:
        near.append(distance(x[i], skin, b[i]))
    # Rows on the skin immediately below the released panel at the sampled instants.
    for name in names:
        y = np.memmap(d / name / (key + ".bin"), "f", "r", shape=x.shape)
        gap = []
        loaded = []
        for j, i in enumerate(samples):
            on_skin = b[i, idx]
            ref = distance(on_skin, cloth, x[i])
            live = distance(on_skin, cloth, y[i])
            loaded.extend(diff[j, ref < 4].tolist())
            gap.extend((live - ref)[ref < 4].tolist())
        motion.append(
            dict(
                clip=key,
                case=name,
                proxy_moving_points=len(idx),
                proxy_loaded_difference_max_mm=round(float(diff.max()), 3),
                initial_contacts=len(gap),
                gap_growth95_mm=round(float(np.percentile(gap, 95)), 3),
                gap_growth_max_mm=round(max(gap), 3),
                lost_over10mm=int(np.sum(np.asarray(gap) > 10)),
                lost_loaded_over5mm=int(np.sum((np.asarray(gap) > 10) & (np.asarray(loaded) > 5))),
                hem_frozen_delta95_mm=round(
                    float(np.percentile(np.linalg.norm(y[:, rim] - frozen[:, rim], axis=-1) * 1000, 95)),
                    3,
                ),
            )
        )
with (d / "skin_gaps.csv").open("w") as file:
    writer = csv.DictWriter(file, fieldnames=motion[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(motion)
with (d / "tri_bands.csv").open("w") as file:
    print("row_mm,points,median_mm,near5_pct,p90_mm", file=file)
    for i in range(-20, 400, 20):
        mask = (h >= i) & (h < i + 20)
        a = np.array(near)[:, mask]
        print(
            i,
            mask.sum(),
            round(float(np.median(a)), 3),
            round(float(100 * np.mean(a < 5)), 2),
            round(float(np.percentile(a, 90)), 3),
            sep=",",
            file=file,
        )
