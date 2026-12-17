"""SF4.2. Analyse the same skin used for actual Vellum contact, in centimetres."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np
import torch
from model import Model, norm, table
from shape import Probe

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "PPFTee"))
from analyze import Checker


def area_vector(pts):
    return np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]) * 0.5


def surface_change(a, b):
    # Signed volumes swept by linearly moving faces. Simpson is exact for quadratic area vectors.
    n = area_vector(a)
    m = area_vector(b)
    mean = (n + 4 * area_vector((a + b) * 0.5) + m) / 6
    swept = (mean * (b - a).mean(1)).sum(1)
    return {
        "in_ml": -np.minimum(swept, 0.0).sum(),
        "out_ml": np.maximum(swept, 0.0).sum(),
        "net_ml": swept.sum(),
        "rotated": int(((n * m).sum(1) <= 0).sum()),
    }


def measure(p0, p1, p3, job, mode):
    m = Model(p0, p1, "S")
    g = m.g
    probe = Probe(job, m)
    check = Checker(job, g, m.tri)
    added = ct.CDLL(str(job / "skin.so")).added
    added.argtypes = [ct.c_int] + [ct.c_void_p] * 4
    added.restype = ct.c_int
    locate = ct.CDLL(str(job / "skin.so")).locate
    locate.argtypes = [
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
    ]
    locate.restype = ct.c_int
    data = dict(np.load(p3 / "S/input.npz"))
    motion = dict(np.load(p0 / "S/arms_up.npz"))
    dest = job / mode
    r = dict(np.load(dest / "trajectory.npz"))
    ids, free = r["ids"], r["free"]
    np.testing.assert_array_equal(data["faces"], m.tri)
    np.testing.assert_array_equal(data["tri"], g.tri)
    assert ids.shape == free.shape == (377,) and free.dtype == bool and free.sum() == 305
    assert np.all(np.diff(ids) > 0)
    assert np.isfinite(r["skin"]).all() and np.isfinite(r["shirt"]).all()
    changed = np.zeros(len(m.rest), "f")
    changed[ids[free]] = 1.0
    skin_tri = m.tri[(changed[m.tri] > 0).any(1)]
    assert r["skin"].shape == (211, len(ids), 3)
    path = r["shirt"].astype(float) * 100
    dressed = not mode.startswith("bare")
    assert path.shape == (211, len(g.form) if dressed else 0, 3)
    if dressed:
        np.testing.assert_array_equal(path[0], data["start"].astype("f").astype(float) * 100)
    assert m.tri.dtype == g.tri.dtype == np.int32
    region = (changed[m.tri] > 0).any(1)
    rim = np.isin(m.tri, ids[~free]).any(1)
    rows = []
    for i, x in enumerate(path):
        j = max(i - 30, 0)
        target = data["body"][j] * 100
        nominal = np.ascontiguousarray(data["body"][j].astype("f").astype(float) * 100)
        skin = nominal.copy()
        skin[ids] = r["skin"][i].astype(float) * 100
        np.testing.assert_allclose(skin[ids[~free]], nominal[ids[~free]], atol=0.001, rtol=0)
        delta = (skin - nominal)[ids[free]] * 10
        added_pairs = added(
            len(m.tri), m.tri.ctypes.data, nominal.ctypes.data, skin.ctypes.data, changed.ctypes.data
        )
        row = dict(
            mode=mode,
            index=i,
            phase=j,
            skin_hits=added_pairs,
            **surface_change(nominal[skin_tri], skin[skin_tri]),
            max_mm=norm(delta).max(),
            p95_mm=np.percentile(norm(delta), 95),
            up_mm=delta[:, 2].mean(),
            inward_mm=delta[:, 1].mean(),
        )
        if dressed:
            x = np.ascontiguousarray(x)
            hits, folds, initial = check.check(x, skin, nominal)
            by_face = np.zeros(len(m.tri), np.int32)
            if hits:
                assert (
                    locate(
                        len(m.tri),
                        m.tri.ctypes.data,
                        skin.ctypes.data,
                        len(g.tri),
                        g.tri.ctypes.data,
                        x.ctypes.data,
                        by_face.ctypes.data,
                    )
                    == hits
                )
            center = np.average(skin[m.tri].mean(1), axis=0, weights=by_face) if hits else np.zeros(3)
            row.update(
                patch_pairs=int(by_face[region].sum()),
                rim_pairs=int(by_face[rim].sum()),
                hit_x_cm=center[0],
                hit_y_cm=center[1],
                hit_z_cm=center[2],
            )
            depth = probe.test(skin, x)[0, 2] if hits else 0.0
            p, n = probe.planes(skin, torch.from_numpy(x))
            gap = ((x - p.numpy()) * n.numpy()).sum(1) * 10
            ratio, faces, edges = g.limits(x)
            cuff, side, hem = m.shifts(motion["transform_cm"][j], target, x)
            row.update(
                hits=int(hits),
                folds=int(folds),
                original_hits=int(initial),
                depth_mm=depth,
                median_gap_mm=np.median(gap),
                front_gap_mm=np.median(
                    gap[
                        (g.form[:, 1] < -9)
                        & (np.abs(g.form[:, 0]) < 18)
                        & (g.form[:, 2] >= 33)
                        & (g.form[:, 2] < 40)
                    ]
                ),
                ratio=ratio,
                faces=faces,
                edges=edges,
                cuff_mm=cuff,
                side_mm=side,
                hem_mm=hem,
                drift95_mm=np.percentile(norm(x - path[30]) * 10, 95),
            )
        rows.append(
            {k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v for k, v in row.items()}
        )
    check.close()
    table(dest / "frames.csv", rows)
    for i in (30, 120, 210):
        print(rows[i])
    print(
        mode,
        "peaks",
        max(r["max_mm"] for r in rows),
        max(r["rotated"] for r in rows),
        max(r["skin_hits"] for r in rows),
    )
    if dressed:
        print(
            "rise",
            rows[120]["hem_mm"] - rows[30]["hem_mm"],
            "hits",
            sum(r["hits"] > 0 for r in rows[30:]),
        )


if __name__ == "__main__":
    measure(*map(Path, sys.argv[1:5]), sys.argv[5])
