"""Two disjoint chest pockets plus the rest of the closed shell. Coordinates in metres, Y up."""

import numpy as np


def border(f):
    edges = {(int(i), int(j)) for a, b, c in f for i, j in ((a, b), (b, c), (c, a))}
    assert len(edges) == 3 * len(f)
    return [(j, i) for i, j in edges if (j, i) not in edges]


def split(x, t, m, isolated):
    lateral, height, forward = x.T
    keep = np.ones(len(t), bool)
    base = len(x)
    points = [x]
    mobility = m.copy()
    patches = []
    lids = []
    rims = []
    # Define the partition once on the skinned targets. No displacement is prescribed inside it.
    for side in (1, -1):
        mask = (
            (lateral * side > 0.011)
            & (lateral * side < 0.162)
            & (forward > 0.100)
            & (abs(height - 0.250) < 0.100)
        )
        use = mask[t].all(1)
        assert keep[use].all()
        keep[use] = False
        f = t[use]
        ring = border(f)
        links = dict(ring)
        assert len(links) == len(ring)
        i = start = next(iter(links))
        while i in links:
            i = links.pop(i)
        assert start == i and not links
        rim = np.asarray(sorted(a for a, b in ring))
        rims.append(rim)
        mobility[rim] = 0
        center = np.array([[0.070 * side, 0.250, 0.090]], "f")
        lid = np.array([[i, j, base] for i, j in ring])
        # Both sides of a partition have coincident, fixed points with distinct ids.
        # No pressure constraint shares a point with the next one.
        lids.append(lid[:, ::-1])
        remap = np.arange(base + 1)
        remap[rim] = base + 1 + np.arange(len(rim))
        remap[base] = base + 1 + len(rim)
        pieces = remap[np.vstack([f, lid])]
        points.extend([center, x[rim], center])
        base += len(rim) + 2
        patches.append(pieces)
    parts = [np.vstack([t[keep], *lids]), *patches]
    v = np.vstack(points)
    for i, part in enumerate(parts):
        assert not border(part)
        for other in parts[:i]:
            assert not np.intersect1d(part, other).size
    vol = np.array([np.linalg.det(v[part].astype(float)).sum() / 6 for part in parts])
    assert (vol > 0).all()
    np.testing.assert_allclose(vol.sum(), np.linalg.det(x[t].astype(float)).sum() / 6, atol=1.0e-10)
    # Store the same measuring surfaces even for controls without simulated pockets.
    copy = np.arange(len(v))
    k = len(x)
    for rim in rims:
        copy[k + 1 : k + 1 + len(rim)] = rim
        k += len(rim) + 2
    np.savez(
        "partition.npz",
        rest=v,
        source=copy,
        faces=np.vstack(parts),
        ends=np.cumsum([len(f) for f in parts]),
        rim=np.concatenate(rims),
        base=len(x),
        vol=vol,
    )
    print("Closed volumes (ml)", vol * 1.0e6, flush=True)
    if isolated:
        return v, np.vstack(parts), np.pad(mobility, (0, len(v) - len(x)))
    return x, t, mobility
