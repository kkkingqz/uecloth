"""Kinematic border of a pressure chamber. All interior skin is free to deform."""

import numpy as np


def expand(base, data):
    # Fit the rigid motion of each rim to transport the two copies of the lid centre.
    n = int(data["base"])
    assert n == base.shape[1]
    remap = data["source"]
    out = np.empty((len(base), len(remap), 3), "f")
    out[:, :n] = base
    for center in np.flatnonzero(remap[n:] == np.arange(n, len(remap)))[::2] + n:
        end = center + 1
        while remap[end] < n:
            end += 1
        rim = remap[center + 1 : end]
        cloud = base[:, rim].astype(float)
        mean = cloud.mean(1)
        d = cloud - mean[:, None]
        u, _, v = np.linalg.svd(d[0].T @ d)
        rot = u @ v
        assert (np.linalg.det(rot) > 0.9999).all()
        out[:, center] = out[:, end] = mean + (data["rest"][center] - mean[0]) @ rot
        out[:, center + 1 : end] = cloud
    np.testing.assert_allclose(data["rest"], out[0], atol=1e-7)
    return out


def falloff(x, triangles, rim, width=0.040):
    """Geodesic ramp on both sides of the future cut, measured before duplication."""
    import heapq

    adjacency = [[] for _ in x]
    edge = np.stack([triangles, np.roll(triangles, 1, axis=1)], 2).reshape(-1, 2)
    lengths = np.linalg.norm(x[edge[:, 0]] - x[edge[:, 1]], axis=1)
    # The closed rest surface provides both directions of every edge.
    for (a, b), length in zip(edge, lengths):
        adjacency[a].append((b, float(length)))
    distance = np.full(len(x), width)
    distance[rim] = 0
    queue = [(0.0, i) for i in rim]
    heapq.heapify(queue)
    while queue:
        cost, i = heapq.heappop(queue)
        if cost > distance[i]:
            continue
        for j, step in adjacency[i]:
            if cost + step < distance[j]:
                distance[j] = cost + step
                heapq.heappush(queue, (cost + step, j))
    t = distance / width
    return 0.06 + 0.94 * t * t * (3 - 2 * t)
