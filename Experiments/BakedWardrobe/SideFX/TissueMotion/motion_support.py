"""Contact trials. No free skin point is tied to either the garment or the obstacle."""

import sys
from pathlib import Path

import numpy as np
from tracks import ease, rig


def obstacle(n, kind):
    # World frame in m, +Z height. Withdraw after the initial contact to check recovery.
    if kind == "shelf":
        width = 0.114
        profile = np.array([[-0.737, -0.529], [-0.651, -0.529], [-0.651, -0.492], [-0.737, -0.492]])
    else:
        assert kind == "rail"
        width = 0.086
        a = np.arange(48) * np.pi / 24
        profile = np.stack([-0.558 + 0.033 * np.cos(a), -0.530 + 0.033 * np.sin(a)], axis=1)
    k = len(profile)
    p = np.array([[x, y, z] for x in (-width, width) for y, z in profile])
    f = []
    for i in range(k):
        j = (i + 1) % k
        f.extend([[i, j, k + j], [i, k + j, k + i]])
    for i in range(1, k - 1):
        f.extend([[0, i + 1, i], [k, k + i, k + i + 1]])
    assert np.linalg.det(p[f]).sum() > 0
    path = np.tile(p, (n, 1, 1))
    path[:, :, 2] -= 0.085 * ease((np.arange(n) - 245) / 24)[:, None]
    return path, np.array(f, "i")


def band(mat):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BandeauPressure"))
    from model import garment

    arm = np.load("../series.npz")["p"][120:301]
    p, rest, f, grip = garment(arm)
    idx = list(rig["labels"]).index("spine02")
    target = np.einsum("tij,nj->tni", mat[:, idx], np.column_stack([p, np.full(len(p), 0.01)]))
    return target, rest, f, grip


def exterior():
    f = rig["faces"]
    tri = rig["vertices_cm"][f]
    region = (tri[:, :, 2].max(1) > 7) & (tri[:, :, 2].min(1) < 43) & (abs(tri[:, :, 0]).min(1) < 24)
    sel = (rig["mobility"][f] == 0).all(1) & region
    ids, mapping = np.unique(f[sel], return_inverse=True)
    return ids, mapping.reshape(-1, 3)
