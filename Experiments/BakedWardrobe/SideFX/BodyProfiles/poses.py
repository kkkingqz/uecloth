"""Use each body's P0 skeleton, common temporal sampling and Reserve knee correction."""

import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(d), str(d / "TissueMotion"), str(d / "RepeatedMotion")]
from tracks import clip, reserve, rig, sequence, skinner, src

# isort: split
from joints import knees
from sequence import indices, schedule
from BodyTuning.surface import apply

stand = clip("stand")[:1]
motion = sequence()
repeat = motion[indices()]
arms = clip("arms_up")[np.r_[16:70, 75:83, 111:165]]
m = np.concatenate(
    [stand.repeat(40, 0), arms, stand.repeat(8, 0), repeat[157:196], stand.repeat(15, 0), repeat[337:]]
)
assert len(m) == 318
skin = skinner(np.load(src / "topology.npz"), np.load(src / "neutral.npz")["vertices_cm"])
core = skinner(reserve, reserve["v"] / 10)
s = np.load("surface.npz")
mapping = s["start"], s["ids"], s["weight"]


def targets(unique):
    mat = np.concatenate([stand, unique])

    def pose(deform):
        return knees(np.stack([deform(a) / 100 for a in mat]).astype("f"), mat)[1:]

    coarse = pose(skin)
    p = np.stack([apply(mapping, x.astype(float) * 1000) / 1000 for x in coarse]).astype("f")
    return p, pose(core), coarse


def save(path, mat, **extra):
    unique, index = np.unique(mat, axis=0, return_inverse=True)
    index = index.reshape(-1)
    p, c, coarse = targets(unique)
    np.testing.assert_allclose(p[index[0]], rig["vertices_cm"] / 100, atol=1.0e-7)
    tail = schedule(coarse[index])[1]
    np.savez(path, p=p, c=c, m=mat, index=index, tail=tail, **extra)
    print(path, len(mat), len(unique), np.flatnonzero(np.diff(tail)), flush=True)


if __name__ == "__main__":
    if "--wardrobe" in sys.argv:
        poses = np.r_[np.zeros(60, int), np.arange(181), np.full(30, 180)]
        angle = np.load(src / "arms_up.npz")["envelope"][poses] * 113
        save("lift_targets.npz", clip("arms_up")[poses], angle=angle)
        save("skirt_targets.npz", repeat)
    else:
        save("targets.npz", m)
