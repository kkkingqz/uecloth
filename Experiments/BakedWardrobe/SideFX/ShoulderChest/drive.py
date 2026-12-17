"""Diagnostic change of the underlying torso animation, never of solved points."""

import sys
from pathlib import Path

import numpy as np


def ramp(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def shoulder(p0):
    top = np.load(p0 / "topology.npz")
    rest = np.load(p0 / "neutral.npz")["bone_heads_cm"]
    motion = np.load(p0 / "arms_up.npz")["transform_cm"]
    trace = []
    for side in ["L", "R"]:
        i = top["labels"].tolist().index("upperarm01." + side)
        trace.append((motion[:, i, 2] @ np.r_[rest[i], 1.0] - rest[i, 2]) * 0.01)
    return np.mean(trace, 0)


def prepare(p0, p3, out, mode):
    assert mode in ("drive", "upper")
    src = dict(np.load(p3 / "S/input.npz"))
    b = src["body"]
    dz = shoulder(p0 / "S")
    x, y, z = b[0].T
    # Fall off on the sternum, back, arms and abdomen. Do not double the shoulder lift.
    front = 1 - ramp(y, -0.095, -0.015)
    lateral = (1 - ramp(abs(x), 0.125, 0.195)) * (0.6 + 0.4 * ramp(abs(x), 0.012, 0.069))
    lower = ramp(z, 0.055, 0.17) if mode == "drive" else ramp(z, 0.212, 0.321)
    region = lower * (1 - ramp(z, 0.322, 0.442))
    follow = 1 - ramp(np.linalg.norm(b[90] - b[0], axis=1), 0.005, 0.061)
    w = 0.55 * front * lateral * region * follow
    delta = dz[:, None] * w
    delta[[0, -1]] = 0
    b[:, :, 2] += delta
    print("shoulder, max change mm", dz.max() * 1000, delta.max() * 1000)
    np.savez(out / "S/input.npz", **src)


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:4]), sys.argv[4])
