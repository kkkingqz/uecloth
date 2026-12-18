"""Repeat P0 squat and yaw, keeping the original frame spacing and geometry."""

import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here.parent), str(here.parent / "RegionalInertia")]
from drives import (
    rig,  # noqa: F401
    root,
)


def indices():
    out = [0] * 121
    for pause in (0, 3, 15):
        out.extend(range(558, 576))
        out.extend([575] * pause)
        out.extend(range(574, 556, -1))
    out.extend([0] * 15)
    out.extend(range(696, 726))
    out.extend(range(724, 694, -1))
    out.extend([695] * 15)
    out.extend(range(696, 726))
    out.extend([725] * 70)
    return np.array(out)


def sequence():
    data = np.load(root / "series.npz")
    idx = indices()
    return tuple(data[k][idx] for k in ("p", "c", "m"))


def schedule(p):
    # Per interval. React to the incoming pose, including when velocity changes sign.
    speed = np.linalg.norm(np.diff(p, axis=0), axis=2).max(1) * 60000
    moving = np.r_[False, speed > 1.0]
    seen = False
    still = 0
    tail = np.zeros(len(p), bool)
    for i, step in enumerate(moving):
        if step:
            seen = True
            still = 0
        elif seen:
            still += 1
            tail[i] = still > 6
    return moving, tail


if __name__ == "__main__":
    p, c, m = sequence()
    moving, tail = schedule(p)
    print(len(m), np.flatnonzero(np.diff(moving)) + 1, np.flatnonzero(np.diff(tail)) + 1)
    print(np.linalg.norm(np.diff(p, axis=0), axis=2).max(1).max())
