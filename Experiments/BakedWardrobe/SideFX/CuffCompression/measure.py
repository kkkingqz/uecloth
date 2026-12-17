"""Measure signed shell volume, material rings, triangle crossings and relaxation."""

import csv
import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np
from cylinder import CORE, COUNT, FRAMES, SPAN, H, N, R, cuff, model, radius, volumes


def save(path, rows):
    with open(path, "w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v
                    for k, v in row.items()
                }
            )


def signed(tris):
    return np.linalg.det(tris).sum() / 6


def area(tris):
    a, b, c = tris.transpose(1, 0, 2)
    return np.cross(b - a, c - a) / 2


def check_shell(tri):
    edge = np.stack([tri, np.roll(tri, -1, axis=1)], axis=-1).reshape(-1, 2)
    assert len(edge) == len(set(map(tuple, edge)))
    assert set(map(tuple, edge)) == set(map(tuple, edge[:, ::-1]))


def initialize():
    lib = ct.CDLL(str(Path("skin.so").resolve()))
    n, p = ct.c_int, ct.c_void_p
    lib.locate.argtypes = [n, p, p, n, p, p, p]
    lib.folded.argtypes = [n, p, p, p]
    return lib


def folds(lib, tri, x):
    flags = np.zeros(len(tri), np.int32)
    return lib.folded(len(tri), tri.ctypes.data, x.ctypes.data, flags.ctypes.data)


def measure(folder):
    p, t, ids, tri = model()
    lib = initialize()
    d = Path(folder)
    data = dict(np.load(d / "trajectory.npz"))
    x = data["positions"].astype(float)
    audit = json.loads((d / "audit.json").read_text())
    assert audit["case"] == folder and x.shape[0] == FRAMES and np.isfinite(x).all()
    nn = int(data["nskin"])
    faces = np.ascontiguousarray(tri, "i")
    np.testing.assert_array_equal(faces, data["tri"])
    check_shell(faces)
    y = np.ascontiguousarray(x[:, data["surface"]])
    np.testing.assert_array_equal(y[0], p[ids].astype("f"))
    band = x[:, nn:]
    moving = band.shape[1] > 0
    if moving:
        tool, cloth = cuff(0.049)
        np.testing.assert_array_equal(band[0], tool.astype("f"))
    tet = data["tets"]
    if len(tet):
        np.testing.assert_array_equal(tet, t)
        original = volumes(x[0], tet)
    start = y[0, faces]
    v0 = signed(start)
    np.testing.assert_allclose(v0, volumes(p, t).sum(), rtol=1e-6)
    onset = 105 if folder.endswith(("rigid", "elastic", "tight", "control", "soft", "locked")) else 44
    normals = area(start)
    ring_z = p[:COUNT:N, 1] * 1000
    edge = (abs(ring_z) > 16.1) & (abs(ring_z) < 32.1)
    # Split the signed swept volume by direction and rest-space distance to the band.
    nearby = abs(start.mean(1)[:, 1]) <= SPAN + 0.016
    rows = []
    rings = []
    for i, s in enumerate(y):
        state = s[faces]
        vol = signed(state)
        assert np.isfinite(vol)
        delta = (state - start).mean(1)
        n = area(state)
        swept = ((normals + 4 * area((start + state) / 2) + n) * delta).sum(1) / 6 * 1e6
        np.testing.assert_allclose(swept.sum(), (vol - v0) * 1e6, atol=1e-7)
        outward = np.maximum(0, swept)
        r = radius(s[:COUNT]).reshape(H, N) * 1000
        radial = r.mean(1) - R * 1000
        shift = (s - y[0]) * 1000
        center = (H - 1) // 2
        min_ratio = 1.0
        inverted = 0
        if len(tet):
            vals = volumes(x[i], tet)
            inverted = int((vals <= 0).sum())
            min_ratio = (vals / original).min()
            np.testing.assert_allclose(vals.sum(), vol, atol=1e-9)
        row = {
            "case": folder,
            "index": i,
            "depth_mm": -radial[center],
            "edge_mm": radial[edge].max(),
            "bulge_mm": radial.max(),
            "peak_at_mm": ring_z[radial.argmax()],
            "volume_ml": vol * 1e6,
            "change_pct": (vol / v0 - 1) * 100,
            "in_ml": -np.minimum(0, swept).sum(),
            "out_ml": outward.sum(),
            "near_ml": outward[nearby].sum(),
            "gap_core_mm": r.min() - CORE * 1000,
            "skin_pairs": folds(lib, faces, s),
            "flip": int(((n * normals).sum(1) <= 0).sum()),
            "inverted": inverted,
            "min_ratio": min_ratio if len(tet) else "",
            "core_error_mm": np.linalg.norm(shift[COUNT : 2 * COUNT], axis=1).max(),
            "max_shift_mm": np.linalg.norm(shift[:COUNT], axis=1).max(),
            "speed_mm_s": np.linalg.norm(s[:COUNT] - y[max(i - 1, 0), :COUNT], axis=1).mean() * 60000,
            "contacts": 0,
            "cloth_pairs": 0,
            "cuff_mm": "",
            "band_width_mm": "",
            "cuff_center_mm": "",
        }
        if moving:
            b = np.ascontiguousarray(band[i])
            flags = np.zeros(len(faces), np.int32)
            assert b.shape == tool.shape and s.flags.c_contiguous
            row.update(
                contacts=lib.locate(
                    len(faces),
                    faces.ctypes.data,
                    s.ctypes.data,
                    len(cloth),
                    cloth.ctypes.data,
                    b.ctypes.data,
                    flags.ctypes.data,
                ),
                cloth_pairs=folds(lib, cloth, b),
                cuff_mm=radius(b).mean() * 1000,
                band_width_mm=(b[-N:, 1].mean() - b[:N, 1].mean()) * 1000,
                cuff_center_mm=b[:, 1].mean() * 1000,
            )
        if i in (0, 24, 44, 60, 105):
            for j, z in enumerate(ring_z):
                rings.append(
                    {
                        "case": folder,
                        "index": i,
                        "material_mm": z,
                        "y_mm": s[j * N : (j + 1) * N, 1].mean() * 1000,
                        "dr_mm": radial[j],
                    }
                )
        rows.append(row)
    save(d / "frames.csv", rows)
    a = rows[onset]
    meta = json.loads((d / "exit.json").read_text())
    gpu = json.loads((d / "telemetry.json").read_text())["data"]
    sm = {v["sample"][0]: v["sample"][1] for v in gpu if v["sample"]}
    free_mask = (
        (radius(p[:COUNT]) > R - 1e-6)
        & (abs(p[:COUNT, 1]) > SPAN + 1e-6)
        & (abs(p[:COUNT, 1]) < 0.07999)
    )
    free_displacement = np.linalg.norm(y[onset, :COUNT] - y[0, :COUNT], axis=1)[free_mask].max() * 1000
    result = {
        "case": folder,
        "frame": onset,
        "depth": a["depth_mm"],
        "edge": a["edge_mm"],
        "bulge": a["bulge_mm"],
        "change": a["change_pct"],
        "in_ml": a["in_ml"],
        "out_ml": a["out_ml"],
        "near_ml": a["near_ml"],
        "cuff": a["cuff_mm"],
        "width": a["band_width_mm"],
        "depth60": rows[60]["depth_mm"],
        "depth105": rows[-1]["depth_mm"],
        "residual": rows[-1]["max_shift_mm"],
        "speed_end": rows[-1]["speed_mm_s"],
        "contact_frames": sum(r["contacts"] > 0 for r in rows),
        "skin_frames": sum(r["skin_pairs"] > 0 for r in rows),
        "cloth_frames": sum(r["cloth_pairs"] > 0 for r in rows),
        "min_gap": min(r["gap_core_mm"] for r in rows),
        "core_error": max(r["core_error_mm"] for r in rows),
        "flipped": max(r["flip"] for r in rows),
        "inverted": max(r["inverted"] for r in rows),
        "min_signed_ml": min(r["volume_ml"] for r in rows),
        "free_shift": free_displacement,
        "max_after60": max(r["max_shift_mm"] for r in rows[60:]),
        "peak_at": a["peak_at_mm"],
        "wall_s": meta["elapsed_s"],
        "loop_s": audit["elapsed"],
        "gpu_mib": max(r["process_mib"] or 0 for r in gpu),
        "active_samples": sum(v > 0 for v in sm.values()),
    }
    print(
        folder,
        *[
            round(float(result[k]), 3)
            for k in (
                "depth",
                "edge",
                "bulge",
                "change",
                "out_ml",
                "residual",
                "contact_frames",
                "skin_frames",
                "inverted",
            )
        ],
        result["cuff"],
        flush=True,
    )
    if result["inverted"] or result["skin_frames"] or result["min_signed_ml"] <= 0:
        for key in ("depth", "edge", "bulge", "change", "in_ml", "out_ml", "near_ml", "peak_at"):
            result[key] = ""
    return rows, rings, result


if __name__ == "__main__":
    summary = []
    rings = []
    series = []
    for name in sys.argv[1:]:
        f, b, r = measure(name)
        summary.append(r)
        rings.extend(b)
        series.extend(f)
    save("summary.csv", summary)
    save("rings.csv", rings)
    save("timeline.csv", series)
