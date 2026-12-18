"""Determine where the new skin pairs are, on all affected frames."""

import csv
import ctypes as ct
import sys

import numpy as np
from metrics import load, rig, table

# isort: split
from diagnose import ptr


def locate(name, loader=load):
    with open(name + ".csv") as stream:
        counts = np.array([int(r["added_self"]) for r in csv.DictReader(stream)])
    indices = np.flatnonzero(counts)
    if not len(indices):
        return []
    p, _, _, ids, x, _, _ = loader(name)
    f = np.ascontiguousarray(rig["faces"], "i")
    lib = ct.CDLL("./contact.so")
    out = []
    for frame in indices:
        q = p[frame].copy()
        q[ids] = x[frame]
        pairs = np.empty((counts[frame], 2), "i")
        total = lib.locations(len(f), ptr(f), ptr(p[frame]), ptr(q), len(pairs), ptr(pairs))
        assert total == len(pairs)
        for a, b in sorted(pairs.tolist()):
            row = {"case": name, "frame": frame, "face_a": a, "face_b": b}
            for side, j in [("a", a), ("b", b)]:
                tri = f[j]
                v = rig["vertices_cm"][tri].mean(0) * 10
                row["mobility_max_" + side] = rig["mobility"][tri].max()
                bone = np.bincount(rig["indices"][tri].ravel().astype(int), rig["weights"][tri].ravel())
                row["bone_" + side] = rig["labels"][bone.argmax()]
                for axis, value in zip("xyz", v):
                    row[side + "_" + axis] = value
            out.append(row)
    return out


if __name__ == "__main__":
    rows = [r for k in sys.argv[1:] for r in locate(k)]
    if rows:
        table("locations.csv", rows)
        summary = []
        for case in sys.argv[1:]:
            action = case.split("_")[0]
            if case == action + "_1" or action + "_1" not in sys.argv[1:]:
                continue

            def pairs(key):
                return {(r["frame"], r["face_a"], r["face_b"]) for r in rows if r["case"] == key}

            base = pairs(action + "_1")
            current = pairs(case)
            summary.append(
                {
                    "case": case,
                    "baseline": len(base),
                    "total": len(current),
                    "common": len(base & current),
                    "added": len(current - base),
                    "removed": len(base - current),
                    "frames_added": len({a for a, _, _ in current - base}),
                }
            )
        if summary:
            table("pair_changes.csv", summary)
