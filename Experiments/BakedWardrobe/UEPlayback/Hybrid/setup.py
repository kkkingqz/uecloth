"""Choose collision faces from the recorded skin, in the same vertex numbering as UE1.0."""

from pathlib import Path
import sys
import numpy as np
from scipy.spatial import cKDTree
from prepare import frames
from bands import rows

src, p0, room = map(Path, sys.argv[1:4])
dense = "--dense" in sys.argv
g = np.load(src / "W49.npz")
h = rows(g)
assert np.all(np.isfinite(h))
rig = np.load(src / "rig.npz")
coarse = np.load(p0 / "S/topology.npz")["faces"]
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
for name, _, _, b, x in frames(src):
    for i in np.linspace(0, len(x) - 1, 9, dtype=int):
        dist = np.minimum(dist, cKDTree(x[i, h >= 140]).query(b[i, :nf], distance_upper_bound=0.115)[0])
tri = tri[np.isfinite(dist[tri]).any(axis=1)]
ids, local = np.unique(tri.ravel(), return_inverse=True)
t = (h - 180) / 40
a = np.clip(t, 0, 1)
weights = a * a * (3 - 2 * a)
with (room / "support.bin").open("wb") as out:
    np.asarray([0x314B5357, len(h), len(ids), len(local)], "<i4").tofile(out)
    (h < 180).astype("u1").tofile(out)
    weights.astype("<f4").tofile(out)
    ids.astype("<i4").tofile(out)
    local.astype("<i4").tofile(out)
print(len(h), sum(h < 180), sum((h >= 180) & (h < 220)), sum(h >= 220), len(ids), len(tri))
