"""SF6.6. A connected torso and upper arms, closed at four fixed rings."""

import numpy as np


def patch(data):
    x, _, z = data["body"][0].T
    free = (z > -0.03) & (z < 0.49) & (abs(x) < 0.31)
    tri = data["faces"]
    selected = free[tri].any(1)
    ids, local = np.unique(tri[selected], return_inverse=True)
    return ids, local.reshape(-1, 3), free[ids], tri[~selected]


def close(poses, local, free):
    edges = {(int(i), int(j)) for row in local for i, j in zip(row, np.roll(row, -1))}
    boundary = [(j, i) for i, j in sorted(edges) if (j, i) not in edges]
    ring = dict(boundary)
    assert len(boundary) == len(ring) == sum(~free)
    caps = []
    tri = []
    while ring:
        first = i = next(iter(ring))
        loop = []
        while i in ring:
            loop.append(i)
            j = ring.pop(i)
            tri.append((i, j, len(free) + len(caps)))
            i = j
        assert first == i and not free[loop].any()
        caps.append(poses[:, loop].mean(1))
    assert len(caps) == 4
    return np.concatenate([poses, np.stack(caps, axis=1)], 1), np.vstack([local, tri])
