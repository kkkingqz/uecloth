"""Independent geometric contact probes. Distances are in mm, time in frames at 60 Hz."""

import json
import sys
from pathlib import Path

import numpy as np
from rig import HOLD, PULL, SETTLE, STEPS, L, R, W, band, dome, drive, pose

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CuffCompression"))
from measure import area, check_shell, folds, initialize, save


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def nearest(points, triangles, material):
    # Closest triangle includes edges and vertices. Barycentrics map the contact
    # back onto the *undeformed* textile, even when the tracked mark has moved away.
    a, b, c = triangles.transpose(1, 0, 2)
    u, v = b - a, c - a
    w = points[:, None] - a
    aa, bb, cc = dot(u, u), dot(u, v), dot(v, v)
    d, e = dot(w, u), dot(w, v)
    det = aa * cc - bb * bb
    assert np.min(det) > 0
    i = (cc * d - bb * e) / det
    j = (aa * e - bb * d) / det
    w1 = np.stack([1 - i - j, i, j], -1)
    dist = dot(w - i[..., None] * u - j[..., None] * v, w - i[..., None] * u - j[..., None] * v)
    dist[w1.min(2) < 0] = np.inf
    for k in range(3):
        a = triangles[:, k]
        u = triangles[:, (k + 1) % 3] - a
        w = points[:, None] - a
        t = np.clip(dot(w, u) / dot(u, u), 0, 1)
        q = w - t[..., None] * u
        d2 = dot(q, q)
        use = d2 < dist
        dist[use] = d2[use]
        w1[use] = 0.0
        w1[:, :, k][use] = 1 - t[use]
        w1[:, :, (k + 1) % 3][use] = t[use]
    ids = np.arange(len(points)), dist.argmin(1)
    return np.sqrt(dist[ids]), dot(w1[ids], material[ids[1]])


def centroid(tris):
    det = np.linalg.det(tris)
    return det.sum() / 6, np.average(tris.sum(1) / 4, weights=det, axis=0)


def upper_volume(triangles):
    # A clipping cap at y=0 contributes zero to the signed volume integral.
    # For each cut triangle use the area ratio of the similar corner triangle.
    heights = np.sort(triangles[:, :, 1], axis=1)
    a, b, c = heights.T
    fraction = (a >= 0).astype(float)
    one = (b <= 0) & (c > 0)
    two = (a < 0) & (b > 0)
    fraction[one] = c[one] ** 2 / ((c[one] - a[one]) * (c[one] - b[one]))
    fraction[two] = 1 - a[two] ** 2 / ((a[two] - b[two]) * (a[two] - c[two]))
    return np.linalg.det(triangles) @ fraction / 6


def analyze(case, lib):
    path = Path(case)
    audit = json.loads((path / "audit.json").read_text())
    assert audit["case"] == case and json.loads((path / "exit.json").read_text())["exit"] == 0
    cfg = audit["options"]
    p, t, s, faces = dome()
    start, rest, tri, edges = band(cfg["stretch"], R)
    r = dict(np.load(path / "trajectory.npz"))
    np.testing.assert_array_equal(faces, r["faces"])
    np.testing.assert_array_equal(tri, r["tri"])
    check_shell(faces)
    xyz = r["positions"]
    assert len(xyz) == STEPS and np.isfinite(xyz).all()
    cloth = xyz[:, int(r["nskin"]) :].copy()
    skin = np.ascontiguousarray(xyz[:, r["surface"]])
    np.testing.assert_array_equal(skin[0], p[s].astype("f"))
    np.testing.assert_array_equal(cloth[0], start.astype("f"))
    fix = r["fixed"]
    np.testing.assert_allclose(xyz[:, : len(fix)][:, fix] - xyz[0, : len(fix)][fix], 0, atol=1e-5)
    probes = np.where((skin[0, :, 2] > 0.075) & (abs(skin[0, :, 1]) < 1e-6))[0]
    probes = probes[np.argsort(skin[0, probes, 0])]
    assert len(probes) == 5
    apex = probes[2]
    middle = len(start) // 2
    rest_edges = np.linalg.norm(np.diff(rest.reshape(L, W, 3), axis=0), axis=2)
    strain = np.linalg.norm(np.diff(cloth.reshape(-1, L, W, 3), axis=1), axis=3) / rest_edges
    rows = []
    v0, _ = centroid(skin[0, faces])
    # Fixed face diagonals cause a small initial asymmetry. Verify both halves sum to the original.
    q0 = skin[0, faces]
    np.testing.assert_allclose(upper_volume(q0) + upper_volume(-q0[:, ::-1]), v0, atol=1e-12, rtol=0)
    n0 = area(skin[0, faces])
    for i, (x, y) in enumerate(zip(skin, cloth)):
        np.testing.assert_allclose(
            y[edges], pose(start, edges, i, cfg["still"])[edges], atol=1e-5, rtol=0
        )
        gaps, uv = nearest(x[probes], y[tri], rest[tri, 1])
        vol, center = centroid(x[faces])
        flags = np.zeros(len(faces), "i")
        contacts = lib.locate(
            len(faces),
            faces.ctypes.data,
            x.ctypes.data,
            len(tri),
            tri.ctypes.data,
            y.ctypes.data,
            flags.ctypes.data,
        )
        inverted = 0
        if cfg["tet"]:
            cells = xyz[i, t]
            dv = np.linalg.det(cells[:, 1:] - cells[:, :1])
            np.testing.assert_allclose(dv.sum() / 6, vol, atol=1e-9)
            inverted = int((dv <= 0).sum())
        row = {
            "case": case,
            "frame": i,
            "max_stretch": strain[i].max(),
            "edge": 0.0 if cfg["still"] else drive(i) * 1000,
            "apex_y": x[apex, 1] * 1000,
            "apex_z": x[apex, 2] * 1000,
            "mark_y": y[middle, 1] * 1000,
            "center_y": center[1] * 1000,
            "upper_ml": upper_volume(x[faces]) * 1e6,
            "volume_ml": vol * 1e6,
            "volume_pct": 100 * (vol / v0 - 1),
            "skin_speed": np.linalg.norm(x - skin[max(0, i - 1)], axis=1).mean() * 60000,
            "penetration": contacts,
            "skin_folds": folds(lib, faces, x),
            "cloth_folds": folds(lib, tri, y),
            "turned": int((dot(area(x[faces]), n0) <= 0).sum()),
            "inverted": inverted,
        }
        for k in range(len(probes)):
            row[f"gap{k}"] = gaps[k] * 1000
            row[f"material{k}"] = uv[k] * 1000
        rows.append(row)
    base = rows[SETTLE]
    for row in rows:
        for key in ("apex_y", "center_y", "mark_y", "upper_ml"):
            row["delta_" + key] = row[key] - base[key]
        row["slip"] = base["material2"] - row["material2"]
        row["slip_median"] = np.median([base[f"material{k}"] - row[f"material{k}"] for k in range(5)])
    # Nearest coordinates across a detached gap are not a sliding distance.
    for r0 in rows:
        if r0["frame"] < SETTLE or r0["frame"] > HOLD or case == "slack":
            r0["slip"] = r0["slip_median"] = ""
    save(path / "frames.csv", rows)
    active = rows[SETTLE : PULL + 1]
    peak = max(active, key=lambda r: r["delta_apex_y"])
    telemetry = json.loads((path / "telemetry.json").read_text())["data"]
    samples = {v["sample"][0] for v in telemetry if v["sample"] and v["sample"][1] > 0}
    summary = {
        "case": case,
        "static": cfg["static"],
        "dynamic": cfg["dynamic"],
        "stretch": cfg["stretch"],
        "friction": cfg["friction"],
        "sag": -base["apex_y"],
        "indent": 80 - base["apex_z"],
        "peak_y": peak["delta_apex_y"],
        "peak_at": peak["frame"],
        "center_peak": max(r["delta_center_y"] for r in active),
        "upper96_ml": rows[PULL]["delta_upper_ml"],
        "y96": rows[PULL]["delta_apex_y"],
        "y114": rows[HOLD]["delta_apex_y"],
        "slip54": rows[54]["slip"],
        "slip96": rows[PULL]["slip"],
        "median96": rows[PULL]["slip_median"],
        "gap_min": min(r["gap2"] for r in active),
        "gap_max": max(r["gap2"] for r in active),
        "final_y": rows[-1]["apex_y"],
        "max_change_pct": max(abs(r["volume_pct"]) for r in rows),
        "stretch_p99": np.percentile(strain[SETTLE : PULL + 1], 99),
        "max_stretch": strain[SETTLE : PULL + 1].max(),
        "crossings": sum(r["penetration"] > 0 for r in rows),
        "self_skin": sum(r["skin_folds"] > 0 for r in rows),
        "self_cloth": sum(r["cloth_folds"] > 0 for r in rows),
        "turned": max(r["turned"] for r in rows),
        "inverted": max(r["inverted"] for r in rows),
        "active_samples": len(samples),
    }
    print(
        case, *[round(float(v), 3) if v != "" else "-" for v in list(summary.values())[5:]], flush=True
    )
    return summary, rows


if __name__ == "__main__":
    lib = initialize()
    summary = []
    series = []
    for case in sys.argv[1:]:
        stats, rows = analyze(case, lib)
        summary.append(stats)
        series.extend(rows)
    save("summary.csv", summary)
    save("timeline.csv", series)
