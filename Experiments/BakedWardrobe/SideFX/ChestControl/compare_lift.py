"""Compare solved positions with the unmodified SF7 animation (Z up, mm)."""

import json
import sys
from pathlib import Path

import numpy as np
from control import rig, root
from diagnose import check, normal, table, weights
from view import slice_edges


def read(folder, n):
    folder = Path(folder)
    d = np.load(folder / "trajectory.npz")
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    mon = json.loads((folder / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(a["process_mib"] for a in mon["data"])
    audit = json.loads((folder / "audit.json").read_text())
    assert audit["steps"] == len(d["x"]) - 1
    support = audit["settings"]["support"]
    kind, amount = folder.name.split("_")
    blend = float(amount) if kind == "pulse" else (0 if kind == "damping" else 0.98)
    damping = float(amount) if kind == "damping" else 0.2
    assert support.get("stretchvelblend", 0) == blend and support.get("dostretchvelblend", 0) == int(
        blend > 0
    )
    assert support["stretchdampingratio"] == damping
    if kind != "series":
        assert len(d["x"]) == n
    np.testing.assert_array_equal(
        d["ids"], np.unique(rig["faces"][(rig["mobility"][rig["faces"]] > 0).any(1)])
    )
    assert np.isfinite(d["x"]).all() and len(d["x"]) >= n
    return d["ids"].astype("i"), np.ascontiguousarray(d["x"][:n, : len(d["ids"])], float) * 1000


def contour(q, f):
    seg = slice_edges(q, f, 0, 80).reshape(-1, 3)
    y, z = seg[:, 1:].T
    mask = (z > 165) & (z < 401) & (y < -90)
    near = mask & (y < y[mask].min() + 3)
    return (z[near].max() + z[near].min()) * 0.5, -y[mask].min()


def neighbours(patch):
    # Upper front, both sides. Compare the very same pairs in all shoulder experiments.
    x, y, z = rig["vertices_cm"][patch].mean(1).T * 10
    edges = {}
    pairs = []
    for i in np.flatnonzero((abs(x) > 40) & (abs(x) < 115) & (z > 292) & (z < 384) & (y < -95)):
        for a, b in zip(patch[i], np.roll(patch[i], 1)):
            if (b, a) in edges:
                pairs.append((edges[b, a], i))
            edges[a, b] = i
    return np.array(pairs).T


def measure(p, c, folder, x, ids):
    name = Path(folder).name
    w = weights(ids)
    delta = x - p[:, ids]
    assert np.abs(delta[:, rig["mobility"][ids] == 0]).max() < 0.002
    world = w.T @ delta
    real = w.T @ (x - x[135])
    f = rig["faces"]
    front = (rig["region_weights"][f, 1:3].sum(2) > 0.25).any(1)
    patch = f[front]
    left, right = neighbours(patch)
    hits = check(p, c, ids, x)
    rows = []
    for i in range(len(x)):
        q = p[i].copy()
        q[ids] = x[i]
        z, y = contour(q, patch)
        normals = normal(q[patch])
        turned = (normals * normal(p[i, patch])).sum(1) < 0
        normals /= np.linalg.norm(normals, axis=1)[:, None]
        angle = np.degrees(np.arccos(np.clip((normals[left] * normals[right]).sum(1), -1, 1)))
        rows.append(
            {
                "frame": i,
                "rise_L": real[i, 1, 2],
                "rise_R": real[i, 2, 2],
                "belly_up": real[i, 3, 2],
                "contour_z": z,
                "front": y,
                "relative_L": np.linalg.norm(world[i, 1] - world[135, 1]),
                "relative_R": np.linalg.norm(world[i, 2] - world[135, 2]),
                "self_pairs": int(hits[i, 11]),
                "core_pairs": int(hits[i, 13]),
                "turned": int(turned.sum()),
                "upper_angle_deg": angle.max(),
                "all_self": int(hits[i, 0]),
                "all_core": int(hits[i, 1]),
                "abdominal_pairs": int(hits[i, 12] + hits[i, 14]),
            }
        )
    table(name + ".csv", rows)
    out = {
        "case": name,
        "peak_L": max(r["relative_L"] for r in rows[135:]),
        "peak_R": max(r["relative_R"] for r in rows[135:]),
        "lift_L": rows[231]["rise_L"],
        "lift_R": rows[231]["rise_R"],
        "contour": rows[231]["contour_z"] - rows[135]["contour_z"],
        "front": rows[231]["front"] - rows[135]["front"],
        "belly": rows[231]["belly_up"],
        "end": rows[-1]["rise_L"],
        "self_frames": sum(r["self_pairs"] > 0 for r in rows),
        "core_frames": sum(r["core_pairs"] > 0 for r in rows),
        "peak_turned": max(r["turned"] for r in rows),
        "belly_frames": sum(r["abdominal_pairs"] > 0 for r in rows),
        "all_self_frames": sum(r["all_self"] > 0 for r in rows),
        "upper_hold_deg": rows[231]["upper_angle_deg"],
        "upper_max_deg": max(r["upper_angle_deg"] for r in rows[135:]),
        "all_core_frames": sum(r["all_core"] > 0 for r in rows),
    }
    print(name, *[round(float(z), 2) for z in list(out.values())[1:]], flush=True)
    return out


def inputs(n=331):
    data = np.load(root / "series.npz")
    return (
        np.ascontiguousarray(data["p"][:n], float) * 1000,
        np.ascontiguousarray(data["c"][:n], float) * 1000,
        data["m"][:n],
    )


if __name__ == "__main__":
    p, c, _ = inputs()
    out = []
    for folder in sys.argv[1:]:
        ids, x = read(folder, len(p))
        out.append(measure(p, c, folder, x, ids))
    table("summary.csv", out)
