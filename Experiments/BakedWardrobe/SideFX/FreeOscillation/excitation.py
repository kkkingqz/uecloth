"""External acceleration derived from root travel. Z up in the cached poses."""

import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "ChestControl"))
from control import pulse, rig, root


def poses(action):
    d = np.load(root / "series.npz")
    if action == "pulse":
        m = pulse()
        shift = m[:, 0, None, :, 3] / 100
        return (d["p"][:1] + shift).astype("f"), d["c"][:1] + shift, m
    start, stop = {"slow": (346, 400), "fast": (557, 575)}[action]
    index = np.r_[np.zeros(120, int), np.arange(start, stop + 1), np.full(70, stop)]
    return tuple(d[k][index] for k in ["p", "c", "m"])


def signal(mat, gain):
    i = list(rig["labels"]).index("root")
    z = (mat[:, i] @ np.r_[rig["bone_heads_cm"][i], 1])[:, 2] / 100
    v = np.diff(z) * 60
    acc = np.zeros_like(z)
    acc[1:-1] = np.where((abs(v[1:]) > 1e-7) & (abs(v[:-1]) > 1e-7), np.diff(v) * 60, 0)
    return np.clip(-(gain - 1) * acc, -30, 30)


if __name__ == "__main__":
    data = np.load(root / "series.npz")
    for kind in ("pulse", "slow", "fast"):
        p, c, m = poses(kind)
        np.testing.assert_array_equal(p[120], p[119])
        assert len(p) == len(c) == len(m)
        assert not signal(m, 1).any()
        a = signal(m, 9)
        assert np.max(abs(a)) <= 30 and np.max(a) > 0 and np.min(a) < 0
        assert not a[:121].any() and not a[-71:].any()
        assert abs(a.sum()) < 1e-7
        print(kind, len(p), a.max(), np.count_nonzero(abs(a) == 30))
    assert not signal(data["m"][:331], 9).any()
    assert not signal(data["m"][695:], 9).any()
    np.testing.assert_array_equal(data["m"][400], data["m"][575])
