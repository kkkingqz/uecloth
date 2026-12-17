"""Compare a dressed patch with its own unloaded trajectory, including the return."""

import csv
import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np
from measure_response import area_vector, surface_change
from model import Model, norm, table


def read(mode):
    with open(Path(mode) / "frames.csv") as f:
        return [{k: float(v) for k, v in row.items() if k != "mode"} for row in csv.DictReader(f)]


def rounded(row):
    return {k: round(float(v), 5) if isinstance(v, (np.floating, float)) else v for k, v in row.items()}


def compare(mode, control, m):
    a, b = [dict(np.load(Path(d) / "trajectory.npz")) for d in (control, mode)]
    for k in ("ids", "free"):
        np.testing.assert_array_equal(a[k], b[k])
    ids, free = a["ids"], a["free"]
    tri = m.tri[np.isin(m.tri, ids[free]).any(1)]
    local = np.searchsorted(ids, tri)
    np.testing.assert_array_equal(ids[local], tri)
    upper = local[a["skin"][0, local, 2].mean(1) >= 0.32]
    rows = []
    for i, (x, y) in enumerate(
        zip(a["skin"].astype(float) * 100, b["skin"].astype(float) * 100, strict=True)
    ):
        delta = (y - x) * 10
        dist = norm(delta[free])
        normals = np.zeros_like(x)
        np.add.at(normals, local, area_vector(x[local])[:, None, :])
        normals = normals[free] / norm(normals[free])[:, None]
        signed = (delta[free] * normals).sum(1)
        rows.append(
            rounded(
                dict(
                    mode=mode,
                    index=i,
                    **surface_change(x[local], y[local]),
                    upper_out_ml=surface_change(x[upper], y[upper])["out_ml"],
                    max_normal_in_mm=-signed.min(),
                    max_normal_out_mm=signed.max(),
                    max_mm=dist.max(),
                    p95_mm=np.percentile(dist, 95),
                    mean_up_mm=delta[free, 2].mean(),
                    mean_inward_mm=delta[free, 1].mean(),
                )
            )
        )
    return rows


def regions(mode, m):
    g = m.g

    def mask(form, lo, hi):
        x, y, z = form.T
        return (np.abs(x) < 18) & (y < -9) & (z >= lo) & (z < hi)

    path = np.load(Path(mode) / "trajectory.npz")["shirt"].astype(float) * 100
    for i in (30, 120, 210):
        strain = g.stretch(path[i])
        for band, lo, hi in [("chest", 33, 40), ("lower_chest", 27, 33), ("waist", 20, 27)]:
            faces = mask(g.form[g.tri].mean(1), lo, hi)
            n = mask(g.form, lo, hi)
            yield rounded(
                {
                    "mode": mode,
                    "index": i,
                    "band": band,
                    "across": np.median(strain[faces, 0]),
                    "along": np.median(strain[faces, 1]),
                    "rise_mm": np.median(path[i, n, 2] - path[30, n, 2]) * 10,
                }
            )


def defects(mode, m):
    folded = ct.CDLL(str(Path("skin.so").resolve())).folded
    folded.argtypes = [ct.c_int] + [ct.c_void_p] * 3
    folded.restype = ct.c_int
    tri = m.g.tri
    tee = np.load(Path(mode) / "trajectory.npz")["shirt"].astype(float) * 100
    for r in read(mode):
        i = int(r["index"])
        for kind, value in [("body", r["hits"]), ("cloth", r["folds"])]:
            if not value:
                continue
            if kind == "body":
                center = [r["hit_" + axis + "_cm"] for axis in "xyz"]
            else:
                counts = np.zeros(len(tri), np.int32)
                x = np.ascontiguousarray(tee[i])
                assert folded(len(tri), tri.ctypes.data, x.ctypes.data, counts.ctypes.data) == value
                center = np.average(x[tri].mean(1), axis=0, weights=counts)
            yield rounded(
                {
                    "mode": mode,
                    "index": i,
                    "kind": kind,
                    "pairs": int(value),
                    "x_cm": center[0],
                    "y_cm": center[1],
                    "z_cm": center[2],
                }
            )


def summarize(mode):
    rows = read(mode)
    meta = json.loads((Path(mode) / "audit.json").read_text())
    assert len(rows) == meta["frames"] == 211 and meta["mode"] == mode
    assert meta["count"].get("pressure", 0) == int(mode.endswith("volume"))
    base, peak, end = [rows[i] for i in (30, 120, 210)]
    body = {
        "mode": mode,
        "max_mm": max(r["max_mm"] for r in rows),
        "skin_hits": sum(r["skin_hits"] for r in rows),
        "rotated": sum(r["rotated"] for r in rows),
        "peak_net_ml": peak["net_ml"],
        "max_abs_net_ml": max(abs(r["net_ml"]) for r in rows),
    }
    if "hits" not in base:
        return body, None
    active = rows[30:]
    bad = [r for r in active if r["hits"]]
    shirt = {
        "mode": mode,
        "start": base["hem_mm"],
        "peak": peak["hem_mm"],
        "rise": peak["hem_mm"] - base["hem_mm"],
        "end": end["hem_mm"],
        "max_rise": max(r["hem_mm"] for r in active) - base["hem_mm"],
        "cuff": peak["cuff_mm"],
        "side": peak["side_mm"],
        "gap0": base["front_gap_mm"],
        "gap90": peak["front_gap_mm"],
        "top_faces": peak["faces"],
        "ratio": peak["ratio"],
        "return95": end["drift95_mm"],
        "settle_hits": sum(r["hits"] > 0 for r in rows[:30]),
        "hit_frames": len(bad),
        "first": bad[0]["index"] if bad else "",
        "last": bad[-1]["index"] if bad else "",
        "pairs": sum(r["hits"] for r in active),
        "patch_pairs": sum(r["patch_pairs"] for r in active),
        "rim_pairs": sum(r["rim_pairs"] for r in active),
        "max_depth": max(r["depth_mm"] for r in active),
        "folds": sum(r["folds"] for r in rows),
        "nominal_peak": peak["original_hits"],
    }
    return body, shirt


if __name__ == "__main__":
    m = Model(*map(Path, sys.argv[1:3]), "S")
    skin, shirt, contrast = [], [], []
    for mode in sys.argv[3:]:
        a, b = summarize(mode)
        skin.append(rounded(a))
        if b:
            shirt.append(rounded(b))
        if mode in ("soft", "volume"):
            contrast.extend(compare(mode, "bare" if mode == "soft" else "bare_volume", m))
    table(Path("regions.csv"), [row for item in shirt for row in regions(item["mode"], m)])
    events = [row for item in shirt for row in defects(item["mode"], m)]
    if events:
        table(Path("defects.csv"), events)
    table(Path("summary.csv"), shirt)
    table(Path("skin.csv"), skin)
    table(Path("response.csv"), contrast)
    table(Path("poses.csv"), [r for r in contrast if r["index"] in (30, 120, 210)])
