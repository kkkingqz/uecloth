"""Retain points in sustained contact with the recorded body within the eligible panels."""

import sys
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from catalog import items, depth_map, write_support


def by_contact(g, entry, gap):
    # Intrinsic distance to the contact region along the stitched 2D rest edges.
    depth = depth_map(g, entry)
    edge = g["edges"]
    mm = g["rest"] * 1000
    graph = csr_matrix((mm, edge.T), shape=(len(depth), len(depth)))
    path = dijkstra(graph, directed=False, indices=np.flatnonzero(gap <= 5), min_only=True)
    return np.minimum(depth, path - 0.5 * np.median(mm))


def setup(src, p0, out, ids):
    root = out / "contact" / "Room"
    root.mkdir(exist_ok=True)
    (root / "wardrobe.txt").write_text((out / "Room/wardrobe.txt").read_text())
    for key in items:
        original = (out / "Room" / key).resolve()
        dest = root / key
        if key not in ids:
            dest.symlink_to(original, target_is_directory=True)
            continue
        dest.mkdir()
        for path in original.iterdir():
            if path.name != "support.bin":
                (dest / path.name).symlink_to(path)
        g = np.load(src / (key + ".npz"))
        depth = by_contact(g, items[key], np.load(out / "contact" / (key + "_median.npy")))
        n = write_support(src, p0, dest, key, depth, items[key]["blend_mm"])
        print(key, *n, flush=True)
        assert n[3] > 0
    (out / "contact/compare.so").symlink_to((out / "compare.so").resolve())


if __name__ == "__main__":
    setup(*map(Path, sys.argv[1:4]), sys.argv[4:])
