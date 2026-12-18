"""Locate additional surface pairs by the strongest summed skin weight of each triangle."""

import csv
import ctypes as ct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "RepeatedMotion"))
from evaluate import contacts, rig
from diagnose import ptr, table

f = np.ascontiguousarray(rig["faces"], "i")
labels = rig["labels"]
bone = np.empty(len(f), "i")
for start in range(0, len(f), 2048):
    ix = f[start : start + 2048]
    weights = np.zeros((len(ix), len(labels)))
    np.add.at(weights, (np.arange(len(ix))[:, None, None], rig["indices"][ix]), rig["weights"][ix])
    bone[start : start + len(ix)] = weights.argmax(1)
with open("response.csv") as stream:
    count = np.array([int(row["skin_add"]) for row in csv.DictReader(stream)])
lib = ct.CDLL("./areas.so")
lib.bone_pairs.restype = None
poses = np.load("targets.npz")
p, index = poses["p"], poses["index"]
run = np.load("free/trajectory.npz")
ids = run["ids"]
x = run["x"][:, : len(ids)].astype(float) * 1000
affected = np.flatnonzero(count)
hist = np.zeros((len(count), len(labels), len(labels)), "i")
for start in range(0, len(affected), 16):
    frames = affected[start : start + 16]
    pose = np.ascontiguousarray(p[index[frames]], float) * 1000
    actual = pose.copy()
    actual[:, ids] = x[frames]
    out = hist[frames]
    lib.bone_pairs(
        len(frames),
        pose.shape[1],
        len(f),
        ptr(f),
        ptr(pose),
        ptr(actual),
        len(labels),
        ptr(bone),
        ptr(out),
    )
    hist[frames] = out
np.testing.assert_array_equal(hist.sum((1, 2)), count)
rows = []
for a, b in zip(*np.nonzero(hist.sum(0))):
    pairs = hist[:, a, b]
    rows.append(
        {
            "body": str(rig["body_id"]),
            "first": labels[a],
            "second": labels[b],
            "pairs": pairs.sum(),
            "frames": np.count_nonzero(pairs),
            "peak": pairs.max(),
        }
    )
if rows:
    table(Path("bone_pairs.csv"), sorted(rows, key=lambda row: -row["pairs"]))
else:
    Path("bone_pairs.csv").write_text("body,first,second,pairs,frames,peak\n")

# Isolate the affected skin faces against the entire moving core.
with open("response.csv") as stream:
    counts = np.array([int(row["skin_core"]) for row in csv.DictReader(stream)])
frames = np.flatnonzero(counts)
with open("core_detail.csv", "w") as output:
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["body", "frame", "bone", "pairs"])
    if not len(frames):
        sys.exit(0)
    c = poses["c"]
    for start in range(0, len(frames), 16):
        idx = frames[start : start + 16]
        base = np.ascontiguousarray(p[index[idx]], float) * 1000
        core = np.ascontiguousarray(c[index[idx]], float) * 1000
        actual = base.copy()
        actual[:, ids] = x[idx]
        total = np.zeros(len(idx), int)
        for group in np.unique(bone):
            rig["faces"] = f[bone == group]
            data = contacts(base, core, actual)[:, 9:12].sum(1)
            total += data
            for i in np.flatnonzero(data):
                writer.writerow([str(rig["body_id"]), idx[i], labels[group], data[i]])
        np.testing.assert_array_equal(total, counts[idx])
    rig["faces"] = f
