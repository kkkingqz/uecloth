"""Read dense Vellum coordinates and calculate metrics on the same pose, in mm."""

import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
from cases import CASES

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "BodyTuning"))
from scene import reserve, rig, zones

# isort: split
from evaluate import groups, keys, ptr
from joints import bake_arms

assert Path(os.environ["SF70"]).samefile(os.environ["DENSE"])
data = np.load("targets.npz")
idx = data["index"]
faces = rig["faces"]
active = rig["mobility"] > 0
live = np.flatnonzero(active)
affect = faces[active[faces].any(1)]
moving_edges = np.unique(
    np.sort(np.stack([affect, np.roll(affect, -1, axis=1)], axis=2).reshape(-1, 2), axis=1), axis=0
)
moving_edges = moving_edges[active[moving_edges].all(1)]
assert len(faces) == 137100 and len(live) == 26767
weights = zones(live)
assert np.isfinite(weights).all()
np.testing.assert_allclose(weights.sum(1), 1, atol=1e-6)


def targets(name):
    corrected = CASES[name][-1]
    return data["p" if corrected else "raw"].astype(float) * 1000, data[
        "c" if corrected else "raw_core"
    ].astype(float) * 1000


def solve_delta(name):
    folder = Path(name)
    exp, scale, pressure, _, _, _ = CASES[name]
    meta = json.loads((folder / "audit.json").read_text())
    assert meta["steps"] == 436
    if (folder / "exit.json").exists():
        assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    else:
        # The first terminal supervisor stopped during a solve which continued independently.
        # peak_accel.npy is only saved after run() finishes. Do not infer an exit code or GPU time.
        assert name == "main" and (folder / "monitor_interrupted.txt").is_file()
    progress = [json.loads(line) for line in (folder / "progress.jsonl").read_text().splitlines()]
    assert [row["frame"] for row in progress] == list(range(437))
    assert max(row["locked_mm"] for row in progress) < 0.001
    assert max(row["max_mm"] for row in progress) < 1000
    assert float(meta["settings"]["membrane"]["stretchstiffnessexp"]) == exp
    assert float(meta["settings"]["volume"]["stretchstiffnessexp"]) == pressure
    assert np.isclose(meta["scale"], 0.025 * scale)
    assert meta["counts"]["pin"] == len(live) and meta["counts"]["pressure"] == 1
    assert meta["counts"]["distance"] == 81216
    d = np.load(folder / "trajectory.npz")
    ids = d["ids"]
    m = d["mobility"]
    np.testing.assert_array_equal(ids[active[ids]], live)
    np.testing.assert_allclose(
        d["stiffness"], d["mass"] * 9.81 / np.maximum(0.00001, 0.025 * scale * m**1.5), rtol=1e-5
    )
    peak = np.load(folder / "peak_accel.npy")
    assert np.isfinite(peak).all() and peak.shape == (437,) and np.max(peak) <= 30.001
    assert (np.max(peak) > 1) == (CASES[name][3] > 1)
    raw = d["x"]
    pose, _ = targets(name)
    assert raw.shape[:2] == (437, len(m)) and np.isfinite(raw).all()
    out = np.empty((437, len(live), 3), "f")
    mask = active[ids]
    for i, j in enumerate(idx):
        diff = raw[i, : len(ids)].astype(float) * 1000 - pose[j, ids]
        assert np.max(np.abs(diff[~mask])) < 0.001
        out[i] = diff[mask]
    return out


def volume(p, f=faces):
    a, b, c = p[f].transpose(1, 0, 2)
    return np.einsum("ij,ij->", a, np.cross(b, c)) / 6e6


def lengths(p):
    return np.linalg.norm(p[moving_edges[:, 0]] - p[moving_edges[:, 1]], axis=1)


def report(name):
    p, _c = targets(name)
    delta = solve_delta(name)
    skeleton_length = np.stack([lengths(x) for x in p])
    volume_rest = np.array([volume(x) for x in p])
    volume_part = np.array([volume(x, affect) for x in p])
    rows = []
    chest = np.zeros(len(active), bool)
    chest[live] = weights[:, 0] > 0.35
    chest_edges = chest[moving_edges].all(1)
    for t, j in enumerate(idx):
        y = p[j].copy()
        raw = delta[t]
        display = bake_arms(live, raw[None])[0] if name != "gated" else raw
        y[live] += display
        stretch = 100 * (lengths(y) / skeleton_length[j] - 1)
        disp = np.linalg.norm(display, axis=1)
        change = 100 * (volume(y, affect) - volume_part[j]) / volume_rest[j]
        y[live] = p[j, live] + raw
        raw_change = 100 * (volume(y, affect) - volume_part[j]) / volume_rest[j]
        rows.append(
            {
                "frame": t,
                "p95_pct": np.percentile(stretch, 95),
                "chest_p95_pct": np.percentile(stretch[chest_edges], 95),
                "chest_peak_mm": disp[chest[live]].max(),
                "max_mm": disp.max(),
                "raw_max_mm": np.linalg.norm(raw, axis=1).max(),
                "volume_pct": change,
                "raw_volume_pct": raw_change,
                "rest_volume_pct": (100 + change) * volume_rest[j] / volume_rest[idx[0]] - 100,
                "raw_rest_volume_pct": (100 + raw_change) * volume_rest[j] / volume_rest[idx[0]] - 100,
            }
        )
    with open(Path(name) / "measurements.csv", "w") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    for clip, l, r in [("hold", 120, 121), ("squat", 121, 261), ("turn", 261, 367), ("end", 436, 437)]:
        print(
            name,
            clip,
            {k: round(float(max(abs(row[k]) for row in rows[l:r])), 3) for k in rows[0] if k != "frame"},
            flush=True,
        )


def contacts(name):
    import ctypes as ct

    p, c = targets(name)
    delta = solve_delta(name)
    f = np.ascontiguousarray(faces, "i")
    cf = np.ascontiguousarray(reserve["f"], "i")
    area = groups[f].max(1).astype("i")
    lib = ct.CDLL("./areas.so")
    lib.count_by_area.restype = None
    counts = np.zeros((437, 16), "i")
    for i in range(0, 437, 20):
        batch = slice(i, i + 20)
        x, inner = [np.ascontiguousarray(a[idx[batch]], "d") for a in (p, c)]
        y = x.copy()
        y[:, live] += bake_arms(live, delta[batch]) if name != "gated" else delta[batch]
        out = counts[batch]
        lib.count_by_area(
            len(x),
            x.shape[1],
            len(f),
            ptr(f),
            ptr(x),
            inner.shape[1],
            len(cf),
            ptr(cf),
            ptr(inner),
            ptr(y),
            ptr(area),
            ptr(out),
        )
    np.savetxt(
        Path(name) / "contacts.csv", counts, fmt="%d", delimiter=",", header=",".join(keys), comments=""
    )
    print(name, dict(zip(keys, counts.sum(0).tolist())), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        report(name)
        contacts(name)
