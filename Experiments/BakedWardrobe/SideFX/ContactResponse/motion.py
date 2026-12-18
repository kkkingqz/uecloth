"""Compare the 347 reference and its display to an acceleration-weighted Vellum solve."""

import os
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "DenseMaterial"))
from studio_post import (
    active,
    bake_arms,
    cfg,
    chest,
    contacts,
    core,
    gain,
    idx,
    live,
    pose,
    save,
)

prior = Path(os.environ["MATERIAL"])


def main():
    old = np.genfromtxt(prior / "motion.csv", delimiter=",", names=True)
    trial = Path("inertia")
    run = np.load(trial / "trajectory.npz")
    ids = run["ids"]
    mask = np.flatnonzero(active[ids])
    np.testing.assert_array_equal(ids[mask], live)
    np.testing.assert_allclose(np.load(trial / "inertia_factor.npy")[mask], gain, atol=1.0e-6)
    delta = run["x"][:, mask].astype(float) * 1000 - pose[:, live][idx]
    accel = np.load(trial / "peak_accel.npy")
    assert len(delta) == len(accel) == len(old) == 437
    prior_peak = np.load(prior / "main/peak_accel.npy")
    print("Vellum drive maxima", prior_peak.max(), accel.max(), flush=True)
    assert not accel[:121].any() and not accel[-70:].any()
    with np.load(prior / "main/drive.npz") as d, np.load(trial / "drive.npz") as b:
        expected = d["acc"] * np.load(trial / "inertia_factor.npy")[None, : len(ids), None]
        expected /= np.maximum(1, np.linalg.norm(expected, axis=2, keepdims=True) / 30.0)
        np.testing.assert_allclose(expected, b["acc"], atol=1.0e-5)
    rows = []
    for name, disp in [("forces", delta), ("forces_arms", bake_arms(live, delta, cfg["limit"]))]:
        peak = np.linalg.norm(disp, axis=2)
        hits = []
        for i in range(0, len(idx), 20):
            batch = slice(i, i + 20)
            p = np.ascontiguousarray(pose[idx[batch]], float)
            c = np.ascontiguousarray(core[idx[batch]], float)
            v = p.copy()
            v[:, live] += disp[batch]
            hits.append(contacts(p, c, v))
        h = np.concatenate(hits)
        for i, r in enumerate(h):
            rows.append(
                {
                    "mode": name,
                    "frame": i,
                    "max_mm": round(peak[i].max(), 4),
                    "chest_mm": round(peak[i, chest].max(), 4),
                    "extra_other": r[6],
                    "extra_knee": r[7],
                    "extra_arm": r[8],
                    "self_pairs": sum(r[6:9]),
                    "core_pairs": sum(r[9:12]),
                }
            )
    save(trial / "frames.csv", rows)
    summary = []
    for name in ("solver", "studio", "forces", "forces_arms"):
        if name in ("solver", "studio"):
            top, region, extra, inner = [old[name + k] for k in ("_mm", "_chest_mm", "_self", "_core")]
        else:
            top, region, extra, inner = [
                np.array([r[k] for r in rows if r["mode"] == name])
                for k in ("max_mm", "chest_mm", "self_pairs", "core_pairs")
            ]
        for what, a, b in [
            ("stance", 120, 121),
            ("squats", 121, 261),
            ("turns", 261, 367),
            ("selected", 347, 348),
            ("rest", 367, 437),
            ("all", 0, 437),
        ]:
            summary.append(
                {
                    "mode": name,
                    "event": what,
                    "peak_mm": round(float(top[a:b].max()), 3),
                    "chest_mm": round(float(region[a:b].max()), 3),
                    "self_frames": np.count_nonzero(extra[a:b]),
                    "self_pairs": int(extra[a:b].sum()),
                    "core_frames": np.count_nonzero(inner[a:b]),
                    "core_pairs": int(inner[a:b].sum()),
                }
            )
    save(Path("motion_summary.csv"), summary)


if __name__ == "__main__":
    main()
