"""Metres. Wall z=0, gravity along -y, cloth travels in +y."""

from itertools import permutations

import numpy as np

R = 0.080
ANGLE = 0.42
W = 11
L = 41
STEPS = 165
TRAVEL = 0.060
SETTLE = 36
PULL = 96
HOLD = 114
PEEL = 138


def dome(depth=R):
    # Concentric cube-to-sphere map. Use exactly the boundary of the positive tets.
    n = 10
    xyz = np.stack(
        np.meshgrid(
            np.linspace(-1, 1, n + 1),
            np.linspace(-1, 1, n + 1),
            np.linspace(0, 1, n // 2 + 1),
            indexing="ij",
        ),
        -1,
    )
    points = xyz.reshape(-1, 3)
    a, b = np.roll(points**2, 1, axis=1), np.roll(points**2, 2, axis=1)
    points = points * np.sqrt(1 - (a + b) / 2 + a * b / 3) * [R, R, depth]
    ids = np.arange(len(points)).reshape(xyz.shape[:3])
    tets = []
    for pos in np.ndindex(n, n, n // 2):
        for perm in permutations(range(3)):
            v = list(pos)
            q = [ids[pos]]
            for i in perm:
                v[i] += 1
                q.append(ids[tuple(v)])
            tets.append(q)
    t = np.array(tets, "i")

    def det():
        s = points[t]
        return np.linalg.det(s[:, 1:] - s[:, :1])

    flip = det() < 0
    t[flip] = t[flip][:, [0, 2, 1, 3]]
    assert det().min() > 0
    boundary = {}
    for tet in t:
        for f in [[1, 2, 3], [0, 3, 2], [0, 1, 3], [0, 2, 1]]:
            tri = tet[f]
            key = tuple(sorted(tri))
            if key in boundary:
                del boundary[key]
            else:
                boundary[key] = tri
    surface, faces = np.unique(np.array(list(boundary.values())), return_inverse=True)
    return points, t, surface, faces.reshape(-1, 3).astype("i")


def band(stretch, depth):
    # Wrap the initial strip over a circular arc with tangent ends.
    arc = depth + 0.006
    length = arc * ANGLE + 0.116
    y, x = np.meshgrid(np.linspace(-length, length, L), np.linspace(-0.04, 0.04, W), indexing="ij")
    x, y = x.ravel(), y.ravel()
    theta = np.clip(y / arc, -ANGLE, ANGLE)
    dy = y - arc * theta
    start = np.stack(
        [x, arc * np.sin(theta) + dy * np.cos(theta), arc * np.cos(theta) - dy * np.sin(theta)], axis=1
    )
    rest = np.stack([x, y / stretch, 0 * y], axis=1)
    edges = abs(y) > length - 1e-6
    tri = []
    for j in range(L - 1):
        for k in range(W - 1):
            i = j * W + k
            tri.extend(
                [[i, i + 1, i + W + 1], [i, i + W + 1, i + W]]
                if (j + k) % 2
                else [[i, i + 1, i + W], [i + 1, i + W + 1, i + W]]
            )
    return start, rest, np.array(tri, "i"), edges


def smooth(x):
    t = min(1.0, max(0.0, x))
    return t * t * (3 - 2 * t)


def drive(i):
    # Constant speed over the middle 48 frames. Smooth start and deceleration.
    t = min(60.0, max(0.0, i - SETTLE))
    x = t * t / 12 if t < 6 else (54 - (60 - t) ** 2 / 12 if t > 54 else t - 3)
    return TRAVEL * x / 54


def pose(start, edges, i, still=False):
    q = start.copy()
    advance = 0.0 if still else drive(i)
    q[edges, 1] += advance * np.cos(ANGLE)
    q[edges, 2] += 0.110 * smooth((i - HOLD) / (PEEL - HOLD)) - np.sign(
        start[edges, 1]
    ) * advance * np.sin(ANGLE)
    return q
