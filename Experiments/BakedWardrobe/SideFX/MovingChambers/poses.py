"""One continuous sequence, with a single neutral frame at each clip boundary."""

import os
import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / p) for p in ("TissueMotion", "RepeatedMotion", "BodyTuning")]
from tracks import clip, reserve, skinner

# isort: split
from joints import knees
from sequence import schedule

sys.path.insert(0, str(root / "BodyTuning"))
from surface import apply


def generate():
    old = np.load(Path(os.environ["CONTACT"]) / "targets.npz")
    stand = clip("stand")[:1]
    walk = clip("walk")[np.r_[1:61, 181:241]]
    squat = clip("squat")[np.r_[7:70:2, 76:96, 111:175:2]]
    arms = clip("arms_up")[np.r_[16:70, 75:99, 111:165]]
    turn = old["m"][337:367]
    assert len(squat) == 84 and len(arms) == 132
    m = np.concatenate([stand.repeat(121, 0), walk, squat, arms, turn, turn[-1:].repeat(70, 0)])
    assert np.allclose(turn[-1], old["m"][-1], atol=1e-5)
    unique, idx = np.unique(m, axis=0, return_inverse=True)
    idx = idx.reshape(-1)
    coarse = dict(np.load(Path(os.environ["SF70_BASE"]) / "rig.npz"))
    d = np.load(Path(os.environ["DENSE"]) / "surface.npz")
    mapping = d["start"], d["ids"], d["weight"]

    def build(obj, points):
        fn = skinner(obj, points)
        matrix = np.concatenate([stand, unique])
        base = np.array([fn(t) / 100 for t in matrix], "f")
        return knees(base, matrix)[1:]

    c = build(reserve, reserve["v"] / 10)
    p = build(coarse, coarse["vertices_cm"])
    tail = schedule(p[idx])[1]
    dense = np.array([apply(mapping, a.astype(float) * 1000) / 1000 for a in p], "f")
    for k, v in [("p", dense), ("c", c)]:
        np.testing.assert_allclose(v[idx[0]], old[k][old["index"][0]], atol=1e-7)
        np.testing.assert_allclose(v[idx[-1]], old[k][old["index"][-1]], atol=1e-7)
    np.savez("targets.npz", p=dense, c=c, m=m, index=idx, tail=tail)
    print(len(idx), len(unique), np.flatnonzero(np.diff(tail)), flush=True)


if __name__ == "__main__":
    generate()
