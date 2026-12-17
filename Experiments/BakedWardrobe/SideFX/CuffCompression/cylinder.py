"""Synthetic annulus in metres. Outer and core rings precede the middle layer."""

from itertools import permutations

import numpy as np

N = 24
H = 21
R = 0.045
CORE = 0.025
COUNT = N * H
LOAD = 0.007
SPAN = 0.016
FRAMES = 106


def radius(p):
    return np.linalg.norm(p[..., [0, 2]], axis=-1)


def profile(t):
    u = np.clip(min(t / 24.0, (60 - t) / 16.0), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def rings(rad, y):
    theta = np.arange(N) * 2 * np.pi / N
    return np.vstack(
        [np.column_stack([np.cos(theta) * rad, np.full(N, h), np.sin(theta) * rad]) for h in y]
    )


def volumes(x, tet):
    v = x[tet]
    return np.linalg.det(v[:, 1:] - v[:, :1]) / 6


def model():
    ys = np.linspace(-0.08, 0.08, H)
    points = np.vstack([rings(r, ys) for r in (R, CORE, (R + CORE) / 2)])

    # Each cube uses the same body diagonal, including across the angular seam.
    def vid(k, j, i):
        return (1, 2, 0)[k] * COUNT + j * N + i % N

    t = []
    for k in range(2):
        for j in range(H - 1):
            for i in range(N):
                for axes in permutations(range(3)):
                    cell = [k, j, i]
                    path = [vid(*cell)]
                    for axis in axes:
                        cell[axis] += 1
                        path.append(vid(*cell))
                    t.append(path)
    tet = np.array(t, dtype="i")
    neg = volumes(points, tet) < 0
    tet[neg] = tet[neg][:, [0, 2, 1, 3]]
    assert volumes(points, tet).min() > 0
    f = tet[:, [[1, 2, 3], [0, 3, 2], [0, 1, 3], [0, 2, 1]]].reshape(-1, 3)
    _, first, count = np.unique(np.sort(f, 1), axis=0, return_index=True, return_counts=True)
    assert count.max() == 2
    shell = np.ascontiguousarray(f[first[count == 1]])
    # Pressure uses the same surface without any unused interior points.
    ids, ix = np.unique(shell, return_inverse=True)
    assert np.array_equal(ids[: 2 * COUNT], np.arange(2 * COUNT))
    return points, tet, ids, ix.reshape(-1, 3).astype("i")


def cuff(radius_m):
    x = rings(radius_m, np.linspace(-SPAN, SPAN, 5))
    tri = []
    for j in range(4):
        for i in range(N):
            a = j * N + i
            b = j * N + (i + 1) % N
            tri.extend([(a, a + N, b + N), (a, b + N, b)])
    return x, np.array(tri, dtype="i")
