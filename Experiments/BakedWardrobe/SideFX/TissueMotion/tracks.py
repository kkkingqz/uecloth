"""Anny. Cache skinned targets and Reserve once. Z up in metres."""

import os
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from motions import Z, rotation, skinner

rig = dict(np.load(Path(os.environ["SF70"]) / "rig.npz"))
# The untagged historical rigs were all built from S.
body_id = str(rig.get("body_id", "S"))
if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", body_id):
    raise ValueError(body_id)
src = Path(os.environ["P0"]) / body_id
reserve = dict(np.load(Path(os.environ["AC"]) / body_id / "Reserve.npz"))
np.testing.assert_array_equal(rig["labels"], reserve["labels"])


def clip(name):
    return np.load(src / (name + ".npz"))["transform_cm"].astype(float)


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def sequence():
    rest = clip("stand")[:1]
    hold = lambda n: np.repeat(rest, n, axis=0)
    arms = clip("arms_up")
    # Identical poses from P0 at two speeds, endpoints at 69 and 111.
    s = clip("squat")
    fast = s[np.r_[np.arange(15, 69, 3), np.arange(69, 111), np.arange(111, 166, 3)]]
    r = rotation(Z, 180 * ease(np.arange(1, 85) / 30), rig["bone_heads_cm"][0])[:, :3]
    turn = np.repeat(r[:, None], rest.shape[1], axis=1)
    return np.concatenate([hold(120), arms, hold(30), s, hold(45), fast, hold(60), turn])


def save(name, m):
    np.testing.assert_array_equal(rig["labels"], reserve["labels"])
    body = skinner(rig, rig["vertices_cm"])
    core = skinner(reserve, reserve["v"] / 10)
    unique, rev = np.unique(m, axis=0, return_inverse=True)
    p = np.array([body(t) / 100 for t in unique], "f")[rev]
    c = np.array([core(t) / 100 for t in unique], "f")[rev]
    print(name, len(p), len(unique), flush=True)
    np.savez(name + ".npz", p=p, c=c, m=m)


if __name__ == "__main__":
    save("series", sequence())
