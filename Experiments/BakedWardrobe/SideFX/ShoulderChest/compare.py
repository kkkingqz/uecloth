"""World-space material and shape landmarks. Reuse SF6.4 collision and strain tables."""

import csv
import ctypes as ct
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from model import Model, table

from drive import shoulder

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TeeLift"))
from measure_lift import landmarks
from measure_response import area_vector


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def save(file, rows):
    table(
        Path(file),
        [
            {k: round(float(v), 5) if isinstance(v, (float, np.floating)) else v for k, v in row.items()}
            for row in rows
        ],
    )


def height(p, scale=4.0):
    # A soft maximum of forward projection. No assumption of fixed point IDs.
    x, y, z = p.T
    g = (abs(x) < 160) & (z > 150) & (z < 390)
    return np.average(z[g], weights=np.exp(-(y[g] - y[g].min()) / scale))


def report_weights(m, p, ids, free, mark):
    t = m.top
    z = p[0, ids, 2]
    groups = {
        "apex": mark,
        "free": np.where(free)[0],
        "rim": np.where(~free)[0],
        "high": np.where(~free & (z > 340))[0],
        "low": np.where(~free & (z < 210))[0],
    }
    rows = []
    for part, index in groups.items():
        pts = ids[index]
        w = np.bincount(
            t["indices"][pts].ravel(), weights=t["weights"][pts].ravel(), minlength=len(m.labels)
        ) / len(pts)
        dz = (p[90] - p[0])[pts, 2]
        rows.append(
            dict(
                zone=part,
                n=len(pts),
                min_z=dz.min(),
                median_z=np.median(dz),
                max_z=dz.max(),
                spine=sum(v for v, k in zip(w, m.labels) if k.startswith("spine")),
                **{k: w[m.labels.index(k)] for k in ["spine01", "spine02", "spine03"]},
                arm_chain=sum(
                    v for v, k in zip(w, m.labels) if k.startswith(("clavicle", "shoulder", "upperarm"))
                ),
            )
        )
    save("weights.csv", rows)


def analyze(name, folder, src, prev, p0, m, base, mode):
    root = folder / ("S_" + mode)
    raw = np.load(root / "trajectory.npz")
    ids, free = raw["ids"], raw["free"]
    s = raw["skin"][-211:].astype(float) * 1000.0
    tee = raw["shirt"].astype(float) * 1000.0
    b = np.load(src / "S/input.npz")["body"].astype("f").astype(float) * 1000
    mark = landmarks(ids, free, base[0])
    if name == "original" and mode == "grip":
        report_weights(m, base, ids, free, mark)
    prior = np.load(prev / ("S_" + mode) / "trajectory.npz")
    for key in ("free", "ids"):
        np.testing.assert_array_equal(raw[key], prior[key])
    for key in ("skin", "shirt"):
        np.testing.assert_array_equal(raw[key][-211:][:31], prior[key][-211:][:31])
    np.testing.assert_array_equal(b[[0, -1]], base[[0, -1]])
    dz = shoulder(p0 / "S") * 1000
    fixed = ~free
    upper = fixed & (base[0, ids, 2] > 340)
    lower = fixed & (base[0, ids, 2] < 210)
    rows = read(root / "frames.csv")
    assert len(rows) == 211
    stats = []
    for i in (30, 60, 75, 90, 120, 150, 165, 180, 210):
        j = i - 30
        step = (s[i] - s[30])[:, 2]
        r = rows[i]
        row = {
            "support": name,
            "mode": mode,
            "frame": i,
            "angle": float(r["angle"]),
            "shoulder": dz[j],
            "upper": np.median(step[upper]),
            "lower": np.median(step[lower]),
            "rim": np.median(step[fixed]),
            "apex": np.median(step[mark]),
            "surface": np.median(step[free]),
            "shape_skin": height(s[i]) - height(s[30]),
        }
        if mode != "bare":
            for scale in [2, 4, 8]:
                row["shape_tee_" + str(scale)] = height(tee[i], scale) - height(tee[30], scale)
            for key in (
                "front_mm",
                "back_mm",
                "hem_front_mm",
                "hem_back_mm",
                "rise_mm",
                "over_faces",
                "volume_pct",
                "gap_mm",
            ):
                row[key] = float(r[key])
            row["hem_world"] = np.median((tee[i] - tee[30])[m.hem, 2])
        stats.append(row)
    # Detect new body defects relative to SF6.4, including exterior beyond the patch.
    affected = np.abs(b[90] - base[90]).max(axis=1) > 0
    affected[ids] = True
    changed = affected.astype("f")
    faces = np.ascontiguousarray(m.tri, dtype="i")
    tri = faces[affected[faces].any(1)]
    added = ct.CDLL(str((folder / "skin.so").resolve())).added
    added.argtypes = [ct.c_int] + [ct.c_void_p] * 4
    pairs = []
    angles = []
    for i in range(211):
        j = max(0, i - 30)
        old = np.ascontiguousarray(base[j] * 0.1, dtype="d")
        new = np.array(b[j], dtype="d", order="C", copy=True)
        new[ids] = s[i]
        new *= 0.1
        pairs.append(
            added(len(faces), faces.ctypes.data, old.ctypes.data, new.ctypes.data, changed.ctypes.data)
        )
        normals = [area_vector(q[tri]) for q in (old, new)]
        unit = [n / np.linalg.norm(n, axis=1)[:, None] for n in normals]
        angles.append(np.rad2deg(np.arccos(np.clip((unit[0] * unit[1]).sum(1).min(), -1, 1))))
    quality = {
        "support": name,
        "mode": mode,
        "states": len(raw["skin"]),
        "added_skin_frames": np.count_nonzero(pairs),
        "max_angle": max(angles),
        "turned_frames": np.count_nonzero(np.array(angles) > 90),
        "hit_frames": sum(int(r.get("hits", 0)) > 0 for r in rows),
        "fold_frames": sum(int(r.get("folds", 0)) > 0 for r in rows),
    }
    print(name, mode, stats[4], quality, flush=True)
    return stats, quality


if __name__ == "__main__":
    p0, p1, p3, prev = map(Path, sys.argv[1:5])
    m = Model(p0, p1, "S")
    base = np.load(p3 / "S/input.npz")["body"].astype("f").astype(float) * 1000
    pose = np.load(p0 / "S/arms_up.npz")["transform_cm"]
    np.testing.assert_allclose(m.skin(pose[90]) * 10, base[90], atol=0.001)
    allrows = []
    checks = []

    def case(item):
        name, mode = item.split("/")
        folder = prev if name == "original" else Path(name)
        src = p3 if name == "original" else folder / "input"
        return analyze(name, folder, src, prev, p0, m, base, mode)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows, q in pool.map(case, sys.argv[5:]):
            allrows.extend(rows)
            checks.append(q)
    save("motion.csv", [{k: r.get(k, "") for k in max(allrows, key=len)} for r in allrows])
    save("quality.csv", checks)
