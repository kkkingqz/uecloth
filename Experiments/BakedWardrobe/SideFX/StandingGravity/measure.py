"""Whole-body volume and regional swept volume in P0 stance. Lengths in mm."""

import csv
import ctypes as ct
import json
import os
import sys
from pathlib import Path

import numpy as np


def table(path, rows):
    with open(path, "w") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(
                {k: round(v, 6) if isinstance(v, (np.floating, float)) else v for k, v in row.items()}
            )


def volume(x, f):
    a, b, c = x[f].transpose(1, 0, 2)
    return np.einsum("ij,ij->", a, np.cross(b, c)) / 6000


def normal(p):
    return np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])


def swept_ml(initial, now):
    # The oriented area vector varies quadratically for linear motion.
    integrated = (normal(initial) + 4 * normal((now + initial) * 0.5) + normal(now)) / 6
    return np.einsum("ij,ij->i", integrated, (now - initial).mean(1)) / 2000


def check(src, d, ids, y):
    sdf = np.load(src / "smooth" / "stand_core.npz")
    q = sdf["f4"]
    t = np.vstack((sdf["f3"], q[:, [0, 1, 2]], q[:, [0, 2, 3]])).astype("i")
    v = np.ascontiguousarray(sdf["v"] * 10, dtype=float)
    f = d["faces"].astype("i")
    rest = np.ascontiguousarray(d["vertices_cm"] * 10, dtype=float)
    m = d["mobility"]
    out = np.zeros((len(y), 4))

    def ptr(a):
        assert a.flags.c_contiguous and a.dtype in (np.float64, np.float32, np.int32)
        return ct.c_void_p(a.ctypes.data)

    fn = ct.CDLL("./checks.so").test_frames
    fn.restype = None
    fn(
        len(rest),
        len(f),
        len(t),
        len(y),
        ptr(f),
        ptr(t),
        ptr(rest),
        ptr(v),
        ptr(m),
        len(ids),
        ptr(ids),
        ptr(y),
        ptr(out),
    )
    return out


def measure(case, src, d):
    folder = Path(case)
    sim = np.load(folder / "trajectory.npz")
    audit = json.loads((folder / "audit.json").read_text())
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    mon = json.loads((folder / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(a["process_mib"] for a in mon["data"])
    ids = sim["ids"].astype("i")
    x = np.ascontiguousarray(sim["x"][:, : len(ids)], dtype=float) * 1000
    assert len(x) == audit["steps"] + 1 and np.isfinite(x).all()
    v = d["vertices_cm"] * 10
    np.testing.assert_allclose(x[0], v[ids], atol=0.0001)
    m = d["mobility"][ids]
    assert np.all(x[:, m == 0] == x[0, m == 0])
    assert (m > 0).sum() == (d["mobility"] > 0).sum()
    added = check(src, d, ids, x)
    v[ids] = x[0]
    v0 = volume(v, d["faces"])
    all_faces = d["faces"]
    mask = np.any(d["mobility"][all_faces] > 0, axis=1)
    mapping = np.full(len(v), -1)
    mapping[ids] = np.arange(len(ids))
    f = mapping[all_faces[mask]]
    assert f.min() >= 0
    initial = x[0, f]
    n0 = normal(initial)
    area = np.linalg.norm(n0, axis=1)
    wt = np.bincount(f.ravel(), weights=np.repeat(area, 3), minlength=len(ids))
    w = d["region_weights"][ids].astype(float)
    zones = d["zones"]
    fw = w[f].mean(1)
    w *= wt[:, None]
    w /= w.sum(0)
    edge = np.unique(np.sort(np.concatenate([f[:, [j, j - 1]] for j in range(3)]), axis=1), axis=0)

    def lengths(p):
        return np.linalg.norm(p[edge[:, 0]] - p[edge[:, 1]], axis=1)

    rest = lengths(x[0])
    assert rest.min() > 0
    motion = x - x[0]
    speed = np.linalg.norm(np.diff(x, axis=0) * 60, axis=2)
    path = w.T @ motion
    vel = np.sqrt((speed**2) @ w)
    delta = np.linalg.norm(motion, axis=2)
    rows = []
    for i, p in enumerate(x):
        now = p[f]
        n1 = normal(now)
        swept = swept_ml(initial, now)
        inward = -np.minimum(0, swept)
        outward = np.maximum(0, swept)
        net = swept.sum()
        strain = lengths(p) / rest - 1
        rotated = (n0 * n1).sum(1) < 0
        extra, core, gap, _baseline = added[i]
        rows.append(
            {
                "case": case,
                "frame": i,
                "volume_ml": v0 + net,
                "change_pct": net / v0 * 100,
                "in_ml": inward.sum(),
                "out_ml": outward.sum(),
                "net_ml": net,
                "max_mm": delta[i].max(),
                "chest_down_mm": -path[i, 1, 2],
                "speed_rms_mm_s": 0 if not i else np.sqrt(np.mean(speed[i - 1, m > 0] ** 2)),
                "added_pairs": int(extra),
                "core_pairs": int(core),
                "min_vertex_gap_mm": gap,
                "turned": int(rotated.sum()),
                "stretch_pct": strain.max() * 100,
                "compression_pct": -strain.min() * 100,
            }
        )
    np.testing.assert_allclose(fw.sum(1), 1, atol=1e-6)
    zrest = initial[:, :, 2].mean(1)
    v[ids] = x[-1]
    np.testing.assert_allclose(volume(v, all_faces) - v0, net, atol=1e-5)
    reg = []
    for j, name in enumerate(zones):
        ov = outward @ fw[:, j]
        iv = inward @ fw[:, j]
        height = x[0, :, 2] @ w[:, j]
        upper = zrest >= height
        flux = swept * fw[:, j]
        reg.append(
            {
                "case": case,
                "region": name,
                "down_mm": -path[-1, j, 2],
                "peak_down_mm": -path[:, j, 2].min(),
                "front_mm": -path[-1, j, 1],
                "left_mm": path[-1, j, 0],
                "in_ml": iv,
                "out_ml": ov,
                "net_ml": ov - iv,
                "upper_ml": flux[upper].sum(),
                "lower_ml": flux[~upper].sum(),
                "tail_rms_mm_s": np.sqrt(np.mean(vel[-30:, j] ** 2)),
                "drift_mm": np.linalg.norm(path[-1, j] - path[-31, j]),
            }
        )
    np.testing.assert_allclose(sum(r["net_ml"] for r in reg), net, atol=0.0001)
    table(folder / "frames.csv", rows)
    table(folder / "regions.csv", reg)
    np.savez(folder / "standing.npz", ids=ids, settled_m=x[-1] / 1000, frame=len(x) - 1)
    return dict(
        case=case,
        frames=len(x),
        initial_ml=v0,
        net_ml=net,
        change_pct=net / v0 * 100,
        peak_abs_pct=max(abs(row["change_pct"]) for row in rows),
        in_ml=inward.sum(),
        out_ml=outward.sum(),
        chest_down_mm=-path[-1, 1, 2],
        peak_mm=delta.max(),
        peak_speed_rms_mm_s=np.sqrt(np.mean(speed[:, m > 0] ** 2, axis=1)).max(),
        tail_rms_mm_s=np.sqrt(np.mean(speed[-30:, m > 0] ** 2)),
        tail_max_mm_s=speed[-30:, m > 0].max(),
        drift_mm=length_max(x[-1] - x[-31]),
        min_vertex_gap_mm=added[:, 2].min(),
        mass_kg=sim["mass"].sum(),
        sm_samples=sum(a["sample"] is not None for a in mon["data"]),
        **{
            key: max(row[key] for row in rows)
            for key in ["added_pairs", "core_pairs", "turned", "stretch_pct", "compression_pct"]
        },
    ), reg


def length_max(x):
    return np.linalg.norm(x, axis=1).max()


if __name__ == "__main__":
    src = Path(os.environ["SF70"])
    d = dict(np.load(src / "rig.npz"))
    results = []
    regions = []
    for name in sys.argv[1:]:
        summary, local = measure(name, src, d)
        results.append(summary)
        regions += local
        print(summary, flush=True)
    table("summary.csv", results)
    table("regions.csv", regions)
