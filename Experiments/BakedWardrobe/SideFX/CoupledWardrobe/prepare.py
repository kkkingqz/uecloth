"""Reuse P0 movement, P1.3 rest and the SF7 dense skin. Fit only the opened tee."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(d / p) for p in ("TissueMotion", "../Slide", "../Tee", "../PPFTee", "RepeatedMotion")
]
from common import Metric
from diagnose import check, rig
from initial import adjust, inverse, sigma
from sequence import schedule
from shape import Probe

torch.set_num_threads(1)
p0 = Path(os.environ["P0"])
body = str(rig.get("body_id", "S"))
if body in ("B", "T"):
    poses = np.load("lift_targets.npz")
    p, c, index = (poses[k] for k in ("p", "c", "index"))
    np.testing.assert_allclose(p[index[0]], rig["vertices_cm"] * 0.01, atol=1e-7)
else:
    old = np.load(Path(os.environ["mp"]) / "targets.npz")
    arms = np.load(p0 / "S/arms_up.npz")
    # The stationary root means no artificial impulse on the torso.
    poses = np.r_[np.zeros(60, int), np.arange(181), np.full(30, 180)]
    mat = arms["transform_cm"][poses]
    lookup = {v.tobytes(): i for i, v in enumerate(old["m"])}
    ix = old["index"][[lookup[v.tobytes()] for v in mat]]
    ids, index = np.unique(ix, return_inverse=True)
    p = old["p"][ids]
    c = old["c"][ids]
    index = index.reshape(-1)
    np.testing.assert_array_equal(mat[:, 0], np.broadcast_to(mat[0, 0], mat[:, 0].shape))
    np.testing.assert_allclose(p[index[0]], rig["vertices_cm"] * 0.01, atol=1e-7)
    np.savez(
        "lift_targets.npz",
        p=p,
        c=c,
        m=mat,
        index=index,
        tail=schedule(p[index])[1],
        angle=arms["envelope"][poses] * 113,
    )
    print(len(mat), len(p), flush=True)
data = np.load(Path(os.environ["P13"]) / body / "input.npz")
standard = np.load(Path(os.environ["P13"]) / "S/input.npz")
for field in ("rest", "tri"):
    np.testing.assert_array_equal(data[field], standard[field])
g = Metric(p0)
np.testing.assert_array_equal(data["tri"], g.tri)
skin = p[index[0]].astype(float) * 100
model = SimpleNamespace(rest=skin, tri=rig["faces"].astype("i"), g=g)
probe = Probe(Path.cwd(), model)
key = inverse(data["rest"] * 100, g.tri)
initial = data["start"] * 100


def audit(x):
    samples = torch.tensor(np.vstack((x, x[g.tri].mean(1), x[g.edges].mean(1))))
    q, n = probe.planes(skin, samples)
    gap = float(((samples - q) * n).sum(1).min()) * 10
    result = check(
        skin[None] * 10,
        c[index[:1]].astype(float) * 1000,
        np.arange(len(skin), dtype="i"),
        skin[None] * 10,
        (np.ascontiguousarray(x[None] * 10), g.tri),
    )[0]
    print(
        "pairs, folds, min signed sample mm, max shift mm, UV, principal",
        result[5:7],
        gap,
        np.linalg.norm(x - initial, axis=1).max() * 10,
        g.limits(x),
        sigma(x, g, key).max(),
        flush=True,
    )
    return result[5] == result[6] == 0 and gap > 1.7


audit(initial)
for x in adjust(model, probe, key, initial):
    good = audit(x)
assert good
np.savez("opened.npz", start=x * 0.01, rest=data["rest"], f=g.tri)
