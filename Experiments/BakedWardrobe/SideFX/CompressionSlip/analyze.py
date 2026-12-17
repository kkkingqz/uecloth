"""Recover loads' geometric effects from two independent Vellum surfaces."""

import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np
from pad import FIT, HELD, SETTLE, D, body, config, end, garment, target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "HemisphereSlip"))
from metrics import (
    area,
    centroid,
    check_shell,
    folds,
    initialize,
    nearest,
    save,
    upper_volume,
)

lib = initialize()
project = ct.CDLL(str(Path("project.so").resolve())).project
project.restype = None
project.argtypes = [ct.c_int, ct.c_void_p, ct.c_void_p]
axis = np.arange(-120, 121, 2)
X, Y = np.meshgrid(axis, axis)


def depth(triangles):
    pts = np.ascontiguousarray(triangles, dtype="d") * 1000
    z = np.full(X.shape, np.nan)
    project(len(pts), pts.ctypes.data, z.ctypes.data)
    return z


def parts(triangles, mode):
    width = {"belt": 0.030, "front": 0.050, "wrap": 0.060}[mode]
    if mode == "front":
        triangles = triangles[:, ::-1, :][:, :, [1, 0, 2]]
    pos = upper_volume(triangles - [0, width, 0])
    neg = upper_volume(-triangles[:, ::-1] - [0, width, 0])
    return np.array([pos, neg]) * 1e6


def analyze(case):
    path = Path(case)
    audit = json.loads((path / "audit.json").read_text())
    cfg = config(case)
    assert (
        audit["case"] == case
        and audit["options"] == cfg
        and json.loads((path / "exit.json").read_text())["exit"] == 0
    )
    samples = json.loads((path / "telemetry.json").read_text())["data"]
    busy = sum(bool(s["sample"] and s["sample"][1] > 0) for s in samples)
    assert busy > 0
    mode = cfg["mode"]
    p, _, _, faces = body()
    top = faces[: 2 * D**2]
    start, rest, tri, edges = garment(cfg)
    check_shell(faces)
    r = dict(np.load(path / "trajectory.npz"))
    xyz = r["positions"]
    assert len(xyz) == end(cfg) + 67 and np.isfinite(xyz).all()
    np.testing.assert_array_equal(faces, r["faces"])
    np.testing.assert_array_equal(tri, r["tri"])
    skin = xyz[:, : len(p)].copy()
    cloth = xyz[:, len(p) :].copy()
    np.testing.assert_array_equal(skin[0], p.astype("f"))
    np.testing.assert_array_equal(cloth[0], start.astype("f"))
    fix = r["fixed"]
    np.testing.assert_allclose(skin[:, fix] - skin[0, fix], 0, atol=1e-5)
    a, b = 312, len(start) // 2
    base = skin[SETTLE, faces]
    vol0 = centroid(base)[0] * 1e6
    lobes = parts(base, mode)
    z0 = depth(skin[SETTLE, top])
    central = {
        "front": (abs(X) <= 30) & (abs(Y) <= 40),
        "belt": (abs(X) <= 40) & (abs(Y) <= 18),
        "wrap": X * X + Y * Y <= 60**2,
    }[mode]
    ext = {
        "front": (abs(X) <= 40) & (abs(Y) <= 80),
        "belt": (abs(X) <= 80) & (abs(Y) <= 20),
        "wrap": X * X + Y * Y <= 100**2,
    }[mode]
    profiles = []
    rows = []
    ref = depth(skin[HELD, top])
    probes = np.arange(a - 2, a + 3)
    uv_path = []
    # Integrate change over the centre using a square with boundaries at +/-60 mm.
    q = np.ones(61)
    q[[0, -1]] = 0.5
    weights = np.outer(q, q) * 4 / 1000
    for i, (x, y) in enumerate(zip(skin, cloth)):
        np.testing.assert_allclose(
            y[edges], target(cfg, start, edges, i, cfg["still"])[edges], atol=1e-5, rtol=0
        )
        flags = np.zeros(len(faces), "i")
        hits = lib.locate(
            len(faces),
            faces.ctypes.data,
            x.ctypes.data,
            len(tri),
            tri.ctypes.data,
            y.ctypes.data,
            flags.ctypes.data,
        )
        zs = depth(x[top])
        zc = depth(y[tri])
        assert np.isfinite(zs[1:-1, 1:-1]).all()
        profiles.append([zs[:, 60], zc[:, 60], zs[60], zc[60]])
        gap = zc - zs
        line = zs[60] if mode == "front" else zs[:, 60]
        vol, center = centroid(x[faces])
        high, low = parts(x[faces], mode) - lobes
        dist, uv = nearest(x[probes], y[tri], rest[tri, 1])
        uv_path.append(uv * 1000)
        square = np.sum(weights * (zs - z0)[30:91, 30:91])
        rows.append(
            {
                "case": case,
                "frame": i,
                "mm_in": z0[60, 60] - zs[60, 60],
                "height": zs[60, 60],
                "pos_peak": max(line[61:]),
                "neg_peak": max(line[:60]),
                "gap": gap[60, 60],
                "p95": np.nanpercentile(gap[central], 95),
                "ext95": np.nanpercentile(gap[ext], 95),
                "covered": np.isfinite(gap[ext]).mean(),
                "ml": vol * 1e6,
                "ml_delta": vol * 1e6 - vol0,
                "ml_pos": high,
                "ml_neg": low,
                "ml_middle": vol * 1e6 - vol0 - high - low,
                "com_y": center[1] * 1000,
                "skin_y": x[a, 1] * 1000,
                "cloth_y": y[b, 1] * 1000,
                "dist": dist[2] * 1000,
                "uv": uv[2] * 1000,
                "max5": dist.max() * 1000,
                "ml_square": square,
                "ml_outside": vol * 1e6 - vol0 - square,
                "ext_max": np.nanmax(gap[ext]),
                "pmax": np.nanmax(gap[central]),
                "drift95": np.nanpercentile(abs(zs - ref), 95),
                "speed95": np.percentile(
                    np.linalg.norm(x[~fix] - skin[max(0, i - 1), ~fix], axis=1) * 60000, 95
                ),
                "cross": hits,
                "skin_cross": folds(lib, faces, x),
                "cloth_cross": folds(lib, tri, y),
                "overhang": int(sum(area(x[top])[:, 2] <= 0)),
                "z_min": x[:-1, 2].min() * 1000,
            }
        )
    for row in rows:
        for key, name in [("skin_y", "lift"), ("cloth_y", "travel"), ("com_y", "bulk")]:
            row[name] = row[key] - rows[HELD][key]
        i = row["frame"]
        if HELD <= i <= end(cfg) and not cfg["still"]:
            row["slip"] = rows[HELD]["uv"] - row["uv"]
            row["slip5"] = np.median(uv_path[HELD] - uv_path[i])
        else:
            row["slip"] = row["slip5"] = ""
    save(path / "frames.csv", rows)
    np.savez_compressed(path / "sections.npz", profiles=profiles)
    plateau = rows[FIT : HELD + 1]
    pull = rows[HELD : end(cfg) + 1]
    result = {
        **rows[HELD],
        **{k + "_sum": sum(row[k] for row in rows) for k in ["cross", "skin_cross", "cloth_cross"]},
        "turn_max": max(row["overhang"] for row in rows),
        "min_z": min(row["z_min"] for row in rows),
        "hold_drift": max(row["drift95"] for row in plateau),
        "last_half": max(row["drift95"] for row in plateau[30:]),
        "volume_error_pct": max(abs(row["ml_delta"]) for row in rows) * 100 / vol0,
        "release": rows[-1]["mm_in"],
        "lift_peak": max(row["lift"] for row in pull),
        "bulk_peak": max(row["bulk"] for row in pull),
        "max_dist": max(row["dist"] for row in pull),
        "sm_active_samples": busy,
        "held_pct": rows[HELD]["ml_delta"] * 100 / vol0,
    }
    if not cfg["still"]:
        stop = rows[HELD + cfg["pull"]]
        result.update(
            slip_end=pull[-1]["slip"],
            pull_slip=stop["slip"],
            pull_lift=stop["lift"],
            pull_travel=stop["travel"],
            pull_bulk=stop["bulk"],
            worst_step=min(np.diff([v["lift"] for v in pull])),
            max5_pull=max(v["max5"] for v in pull),
        )
    else:
        result.update(
            dict.fromkeys(
                [
                    "slip_end",
                    "pull_slip",
                    "pull_lift",
                    "pull_travel",
                    "pull_bulk",
                    "worst_step",
                    "max5_pull",
                ],
                "",
            )
        )
    print(
        case,
        *[
            f"{result[k]:.2f}"
            for k in (
                "mm_in",
                "gap",
                "p95",
                "ext95",
                "ml_pos",
                "ml_neg",
                "hold_drift",
                "volume_error_pct",
                "lift_peak",
                "max_dist",
                "held_pct",
            )
        ],
        result["cross_sum"],
        result["turn_max"],
        flush=True,
    )
    poses.extend(
        rows[i]
        for i in sorted(
            {0, SETTLE, 84, FIT, 156, HELD, end(cfg), len(rows) - 1, *range(HELD, end(cfg), 6)}
        )
    )
    return result


if __name__ == "__main__":
    poses = []
    save("summary.csv", [analyze(k) for k in sys.argv[1:]])
    save("poses.csv", poses)
