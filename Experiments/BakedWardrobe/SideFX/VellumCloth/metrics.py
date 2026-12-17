"""Geometry-only diagnostics for the static analytic sphere at the origin, Y up."""

import csv
import json
from pathlib import Path

import numpy as np


def dot(a, b):
    return np.sum(a * b, axis=-1)


def length(v):
    return np.linalg.norm(v, axis=-1)


def triangle_radius(tri):
    # Minimum distance to origin. Check each segment and the orthogonal projection
    # onto the face when all three signed barycentric coordinates are nonnegative.
    a, b, c = tri.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    area2 = dot(normal, normal)
    assert area2.min() > 0
    inside = np.ones(len(tri), dtype=bool)
    dist = np.full(len(tri), np.inf)
    for p, q in ((a, b), (b, c), (c, a)):
        e = q - p
        t = np.clip(-dot(p, e) / dot(e, e), 0, 1)
        dist = np.minimum(dist, length(p + t[:, None] * e))
        inside &= dot(np.cross(p, q), normal) >= 0
    return np.where(inside, abs(dot(normal, a)) / np.sqrt(area2), dist)


def metrics(name, ref):
    x = ref["points"]
    tri = ref["faces"]
    assert x.shape == (100, 441, 3) and np.isfinite(x).all()
    center = np.argmin(length(x[0][:, [0, 2]]))
    edges = np.vstack([tri[:, [k, (k + 1) % 3]] for k in range(3)])
    edges, count = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    boundary = np.unique(edges[count == 1])
    assert len(edges) == 1240 and len(boundary) == 80
    spans = length(x[:, edges[:, 1]] - x[:, edges[:, 0]])
    speed = length(np.diff(x, axis=0, prepend=x[:1])) * 60000
    rows = []
    for f, p in enumerate(x):
        clearance = (length(p) - 0.25) * 1000
        gaps = (triangle_radius(p[tri]) - 0.25) * 1000
        row = {
            "run": name,
            "frame": f + 1,
            "near_vertices": int((clearance <= 10).sum()),
            "point_gap_mm": clearance.min(),
            "surface_gap_mm": gaps.min(),
            "penetration_mm": max(0.0, -gaps.min()),
            "crossing_faces": int((gaps < 0).sum()),
            "edge_drop_mm": 1000 * (p[center, 1] - p[boundary, 1].mean()),
            "stretch_max_pct": 100 * (spans[f] / spans[0] - 1).max(),
            "mean_speed_mm_s": speed[f].mean(),
            "max_motion_mm": length(p - x[0]).max() * 1000,
        }
        for label, values in [("min", p.min(0)), ("max", p.max(0)), ("centroid", p.mean(0))]:
            for axis, val in zip("xyz", values):
                row[f"{label}_{axis}_mm"] = val * 1000
        rows.append({k: round(float(v), 6) if isinstance(v, np.floating) else v for k, v in row.items()})
    return rows


def read(p):
    return json.loads(p.read_text())


def record(folder, rows):
    run = read(folder / "exit.json")
    solve = read(folder / "solve.json")
    assert run["exit"] == 0 and solve["frames"] == len(list((folder / "bgeo").glob("*.bgeo.sc"))) == 100
    assert "libnvidia-opencl.so" in solve.pop("libraries")
    solve.pop("pid")
    run.update(solve)
    imp, reopened = [read(folder / (key + ".json")) for key in ("import", "reopen")]
    assert imp["frames"] == reopened["frames"] == 100
    run.update(
        blender=imp["blender"],
        import_s=imp["import_s"],
        abc_bytes=(folder / "cloth.abc").stat().st_size,
        blender_maxima=np.maximum(imp["maxima"], reopened["maxima"]).tolist(),
    )
    progress = [json.loads(line) for line in (folder / "progress.jsonl").read_text().splitlines()]
    assert [p["frame"] for p in progress] == list(range(1, 101))
    data = read(folder / "telemetry.json")["data"]
    t0, t1 = progress[0]["wall"], progress[-1]["wall"]
    active = [p for p in data if t0 <= p["t"] <= t1]
    sm = {
        p["sample"][0]: p["sample"][1] for p in data if p["sample"] and t0 <= p["sample"][0] / 1e6 <= t1
    }
    run.update(
        cpu_pct=solve["loop_cpu_s"] / solve["loop_s"] * 100,
        gpu_board_mean_pct=np.mean([p["device_pct"] for p in active]),
        gpu_process_peak_mib=max(p["process_mib"] or 0 for p in data),
        sm_samples=len(sm),
        sm_reported_pct=list(sm.values()),
    )
    run.update(
        first_near=next(p["frame"] for p in rows if p["near_vertices"]),
        min_point_gap_mm=min(p["point_gap_mm"] for p in rows),
        min_surface_gap_mm=min(p["surface_gap_mm"] for p in rows),
        frames_penetrating=sum(p["crossing_faces"] > 0 for p in rows),
        final_edge_drop_mm=rows[-1]["edge_drop_mm"],
        final_ymin_mm=rows[-1]["min_y_mm"],
        peak_stretch_pct=max(p["stretch_max_pct"] for p in rows),
        speed_15_34_mm_s=np.mean([r["mean_speed_mm_s"] for r in rows[14:34]]),
        speed_81_100_mm_s=np.mean([r["mean_speed_mm_s"] for r in rows[-20:]]),
    )
    return {k: round(float(v), 6) if isinstance(v, float) else v for k, v in run.items()}


if __name__ == "__main__":
    probe = np.array(
        [
            [[-1.0, -1, 2], [1, -1, 2], [0, 1, 2]],
            [[1, -1, 0], [1, 1, 0], [2, 0, 0]],
            [[1, 1, 1], [1, 1, 2], [2, 1, 1]],
        ]
    )
    np.testing.assert_allclose(triangle_radius(probe), [2.0, 1.0, np.sqrt(3)])
    runs = []
    frames = []
    xyz = {}
    settings = {}
    for name in ("soft", "stiff", "soft_repeat", "stiff_repeat"):
        path = Path(name)
        ref = dict(np.load(path / "reference.npz"))
        xyz[name] = ref["points"]
        cfg = read(path / "settings.json")
        if name.endswith("_repeat"):
            assert settings[name[:-7]] == cfg
        else:
            settings[name] = cfg
        rows = metrics(name, ref)
        frames += rows
        runs.append(record(path, rows))
    with open("frames.csv", "w") as f:
        w = csv.DictWriter(f, fieldnames=frames[0], lineterminator="\n")
        w.writeheader()
        w.writerows(frames)
    repeat = {k: float(length(xyz[k] - xyz[k + "_repeat"]).max() * 1000) for k in settings}
    delta = length(xyz["soft"][-1] - xyz["stiff"][-1]) * 1000
    summary = {
        "runs": runs,
        "repeat_max_mm": repeat,
        "final_between_mean_mm": delta.mean(),
        "final_between_max_mm": delta.max(),
    }
    Path("parameters.json").write_text(json.dumps(settings, indent=2) + "\n")
    Path("summary.json").write_text(json.dumps(summary, indent=2) + "\n")
