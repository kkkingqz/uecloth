"""Choose collision faces from the recorded skin, in the same vertex numbering as UE1.0."""

import numpy as np
from scipy.spatial import cKDTree
from prepare import frames, figure


def write_support(src, p0, room, code, depth, width, dense=False):
    rig = np.load(src / "rig.npz")
    coarse = np.load(p0 / figure(src) / "topology.npz")["faces"]
    # Subdivision keeps the original vertices first. Verify each stencil before reusing the P0 faces.
    surface = np.load((src / "rig.npz").resolve().parent / "surface.npz")
    assert np.array_equal(surface["faces"], rig["faces"])
    offsets, origins, coeff = surface["start"], surface["ids"], surface["weight"]
    assert coarse.shape == (27420, 3) and coarse.max() == 13717
    for i, (start, end) in enumerate(zip(offsets[:13718], offsets[1:])):
        assert origins[start + np.argmax(coeff[start:end])] == i
    nf = 68558 if dense else 13718
    tri = rig["faces"] if dense else coarse
    dist = np.full(nf, np.inf)
    for name, _, _, b, x in frames(src, code):
        for i in np.linspace(0, len(x) - 1, 9, dtype=int):
            dist = np.minimum(
                dist, cKDTree(x[i, depth >= -40]).query(b[i, :nf], distance_upper_bound=0.115)[0]
            )
    tri = tri[np.isfinite(dist[tri]).any(axis=1)]
    ids, local = np.unique(tri.ravel(), return_inverse=True)
    t = depth / width
    a = np.clip(t, 0, 1)
    weights = a * a * (3 - 2 * a)
    with (room / "support.bin").open("wb") as out:
        np.asarray([0x314B5357, len(depth), len(ids), len(local)], "<i4").tofile(out)
        (depth < 0).astype("u1").tofile(out)
        weights.astype("<f4").tofile(out)
        ids.astype("<i4").tofile(out)
        local.astype("<i4").tofile(out)
    return (
        len(depth),
        int(sum(depth < 0)),
        int(sum((depth >= 0) & (depth < width))),
        int(sum(depth >= width)),
        len(ids),
        len(tri),
    )
