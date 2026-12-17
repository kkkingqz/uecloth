"""Blender BVH checks on Houdini meshes and static weights."""

import csv
import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree


def components(t, q, n):
    edges = np.concatenate(
        [np.stack([face.ravel(), np.roll(face, 1, axis=1).ravel()], axis=1) for face in (t, q)]
    )
    a, b = np.sort(edges.astype("int64"), axis=1).T
    keys, count = np.unique(a * n + b, return_counts=True)
    a, b = keys // n, keys % n
    labels = np.arange(n)
    for _ in range(n):
        i, j = labels[a], labels[b]
        if np.array_equal(i, j):
            break
        np.minimum.at(labels, np.maximum(i, j), np.minimum(i, j))
        labels = labels[labels]
    else:
        raise AssertionError("components")
    size = np.bincount(labels)
    return int(np.count_nonzero(size)), int(np.sum(size[size < 100])), int((count != 2).sum())


def main(p0):
    dest = Path("smooth" if "--smooth" in sys.argv else ".")
    d = np.load("rig.npz")
    for name in ["topology", "neutral"]:
        raw = np.load(p0 / "S" / (name + ".npz"))
        for k in raw.files:
            np.testing.assert_array_equal(raw[k], d[k])
    with open(p0 / "surfaces.csv") as stream:
        baseline = {
            (row["clip"], int(row["frame"])): int(row["new"])
            for row in csv.DictReader(stream)
            if row["body"] == "S"
        }
    with open("timeline.csv") as stream:
        timeline = list(csv.DictReader(stream))
    assert len(timeline) == len(baseline)
    data = np.load("skin_cm.npy", mmap_mode="r")
    assert np.all(np.isfinite(data))
    tris = d["faces"].tolist()
    weights = d["region_weights"]
    assert np.all(weights >= 0) and np.all(weights <= 1)
    np.testing.assert_allclose(weights.sum(1), 1.0, atol=1.0e-6)
    for j, name in enumerate(d["zones"]):
        if name.endswith((".L", ".R")):
            sign = 1 if name.endswith(".L") else -1
            assert (d["vertices_cm"][weights[:, j] > 0.5, 0] * sign > 0).all()
    rows = []
    for name in dict.fromkeys(row["clip"] for row in timeline):
        source = dest / (name + "_core.npz")
        if "--partial" in sys.argv and not source.exists():
            continue
        sample = np.load(source)
        pose, frame = int(sample["pose"]), int(sample["frame"])
        assert any(
            (row["clip"], int(row["frame"]), int(row["pose"])) == (name, frame, pose) for row in timeline
        )
        a = BVHTree.FromPolygons(data[pose].tolist(), tris, all_triangles=True)
        v, t, q = (sample[key] for key in ("v", "f3", "f4"))
        b = BVHTree.FromPolygons(v.tolist(), t.tolist() + q.tolist())
        hits = len(a.overlap(b))
        if name == "stand":
            moving = d["mobility"] > 0
            gap = np.zeros(len(weights))
            gap[moving] = [b.find_nearest(co)[3] * 10 for co in data[pose][moving].tolist()]
            with open(dest / "mesh_depth.csv", "w") as stream:
                table = csv.writer(stream, lineterminator="\n")
                table.writerow(["region", "p05_mm", "median_mm", "p95_mm"])
                for j, label in enumerate(d["zones"]):
                    if j > 0:
                        table.writerow(
                            [label, *np.percentile(gap[weights[:, j] > 0.5], [5, 50, 95]).round(2)]
                        )
        parts, tiny, bad = components(t, q, len(v))
        base = [n for (key, _), n in baseline.items() if key == name]
        row = {
            "clip": name,
            "frame": frame,
            "core_points": len(v),
            "intersections": hits,
            "components": parts,
            "small_part_points": tiny,
            "nonmanifold_edges": bad,
            "p0_new_frames": sum(n > 0 for n in base),
            "p0_peak": max(base),
        }
        print(row, flush=True)
        rows.append(row)
    with open(dest / "mesh.csv", "w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    assert all(row["intersections"] == 0 for row in rows)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
