"""Check all Studio playback frames and compare the matching turn with the chamber trial."""

import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "DenseCompression"))
from audit_press import FIELDS
from diagnose import check, table

prior = Path(os.environ["mp"])
previous = np.genfromtxt(Path(os.environ["MATERIAL"]) / "motion.csv", names=True, delimiter=",")
peak = np.genfromtxt("preview.csv", names=True, delimiter=",")
print("Studio peak discrepancy", max(abs(peak["peak_mm"] - previous["preview_mm"])))
assert max(abs(peak["peak_mm"] - previous["preview_mm"])) < 0.001
skin = np.memmap("skin_mm.f32", "<f4", "r", shape=(437, 68558, 3))
assert np.isfinite(skin).all()
with np.load("targets.npz") as d:
    m = d["m"]
    p = d["p"].astype(float) * 1000
    c = d["c"].astype(float) * 1000
    idx = d["index"]
with np.load(prior / "targets.npz") as d:
    np.testing.assert_array_equal(m[337:367], d["m"][457:487])
with np.load(prior / "direct/trajectory.npz") as d:
    ids = d["ids"]
    old = d["x"][457:487, : len(ids)].astype(float) * 1000
rows = []
for j in range(30):
    t = 337 + j
    v = skin[t, ids].astype(float)
    delta = np.linalg.norm(v - old[j], axis=1)
    ref = p[idx[t], ids]
    rows.append(
        {
            "studio": t,
            "previous": t + 120,
            "preview_peak_mm": peak["peak_mm"][t],
            "previous_peak_mm": np.linalg.norm(old[j] - ref, axis=1).max(),
            "max_error_mm": delta.max(),
            "p95_error_mm": np.percentile(delta, 95),
        }
    )
table(Path("same_turn.csv"), rows)
print(rows[10], flush=True)
folder = Path(sys.argv[1] if len(sys.argv) > 1 else "skirt")
# Studio stores poses at 0.05 mm steps. Compare with the very same quantized reference.
p = (np.rint(p * 20) * 0.05).astype("f")
c = (np.rint(c * 20) * 0.05).astype("f")
np.testing.assert_array_equal(skin[0], p[idx[0]])
skirt = np.load(folder / "trajectory.npz")["x"].astype(float) * 1000
tri = np.ascontiguousarray(np.load(folder / "garment.npz")["f"], "i")
assert len(skirt) == len(skin)
all_ids = np.arange(len(skin[0]), dtype="i")
rows = []
for j in range(0, len(skin), 16):
    batch = slice(j, j + 16)
    rest = np.ascontiguousarray(p[idx[batch]], float)
    inside = np.ascontiguousarray(c[idx[batch]], float)
    surface = np.ascontiguousarray(skin[batch], float)
    counts = check(rest, inside, all_ids, surface, (skirt[batch], tri))
    for k, hit in enumerate(counts):
        t = j + k
        ring = skirt[t, :104, 2] - m[t, 0, 2, 3] * 10
        rows.append(
            dict(
                frame=t,
                studio_mm=peak["peak_mm"][t],
                drop_mm=110 - ring.mean(),
                tilt_mm=np.ptp(ring),
                **dict(zip(FIELDS, hit)),
            )
        )
table(folder / "contacts.csv", rows)
phases = []
for name, a, b in [
    ("standing", 0, 121),
    ("squats", 121, 261),
    ("turns", 261, 367),
    ("rest", 367, 437),
    ("all", 0, 437),
]:
    q = rows[a:b]
    phases.append(
        dict(
            clip=name,
            frames=b - a,
            peak_mm=max(r["studio_mm"] for r in q),
            drop_end_mm=q[-1]["drop_mm"],
            **{
                label + "_frames": sum(int(r[label] > 0) for r in q)
                for label in ["contact", "cloth_self", "new_self", "core"]
            },
        )
    )
table(folder / "clips.csv", phases)
print(phases, flush=True)
