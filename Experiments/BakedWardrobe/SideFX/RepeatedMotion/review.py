"""Compact diagnostic sections from measured trajectories. No external dependencies in HTML."""

import csv
import json
from pathlib import Path

import numpy as np

from evaluate import read, reserve, rig, sequence, table

modes = ["reference", "gated", "knees", "baked"]
parts = [
    ("squat1", 120, 156, "vertical"),
    ("squat2", 156, 195, "vertical"),
    ("squat3", 195, 246, "vertical"),
    ("pause1", 220, 228, "vertical"),
    ("rise3", 229, 246, "vertical"),
    ("pause2", 253, 261, "vertical"),
    ("turn1", 261, 291, "yaw"),
    ("reverse", 291, 321, "yaw"),
    ("pause3", 328, 336, "yaw"),
    ("turn2", 336, 366, "yaw"),
    ("tail", 373, 436, "yaw"),
]


def summarize():
    stats = []
    clips = []
    tracks = {}
    for name in modes:
        with open(name + ".csv") as f:
            tracks[name] = {k: np.array(v, float) for k, v in columns(csv.DictReader(f)).items()}
    for name, d in tracks.items():
        stats.append(
            dict(
                case=name,
                **{k: int(d[k].sum()) for k in d if k.startswith(("target", "skin", "core", "extra"))},
                peak_forearm_mm=d["forearm"].max(),
                peak_knee_mm=d["knee"].max(),
                max_chest_change_mm=max(
                    abs(d[key][ix] - tracks["gated"][key][ix]).max()
                    for key, ix in [("vertical", slice(120, 262)), ("yaw", slice(261, None))]
                ),
            )
        )
        for action, start, end, key in parts:
            line = d[key][start : end + 1]
            clips.append(
                {
                    "case": name,
                    "event": action,
                    "axis": key,
                    "start": start,
                    "end": end,
                    "low": line.min(),
                    "high": line.max(),
                    "span": np.ptp(line),
                    "peak_abs": abs(line).max(),
                }
            )
    table("summary.csv", stats)
    table("events.csv", clips)
    return tracks


def columns(rows):
    return {k: v for k, v in zip(rows.fieldnames, zip(*(row.values() for row in rows)))}


def cut(vertices, faces, origin, basis):
    idx = np.where(np.linalg.norm(vertices - origin, axis=1) < 180)[0]
    tri = faces[np.isin(faces, idx).all(1)]
    local = (vertices[tri] - origin) @ basis.T
    aa = local.reshape(-1, 3)
    bb = np.roll(local, -1, axis=1).reshape(-1, 3)
    cross = (aa[:, 0] > 0) != (bb[:, 0] > 0)
    a, b = aa[cross], bb[cross]
    return (a[:, 1:] + (b - a)[:, 1:] * a[:, :1] / (a - b)[:, :1]).round(2).ravel().tolist()


def sections(tracks):
    p, c, m = sequence()
    src = np.load("baked.npz")
    fixed = src["skin"].astype(float) * 1000
    inner = src["core"].astype(float) * 1000
    ids, x = read("gated")
    joint = dict(zip(rig["labels"], rig["bone_heads_cm"].astype(float) * 10))
    root = list(rig["labels"]).index("root")
    leg = list(rig["labels"]).index("lowerleg01.L")
    axis = joint["wrist.L"] - joint["lowerarm01.L"]
    center = joint["lowerarm01.L"] + 0.925 * axis
    axis /= np.linalg.norm(axis)
    u = np.cross([0, 0, 1], axis)
    u /= np.linalg.norm(u)
    data = []
    for t in range(120, 437):
        b = t < 261
        anchor = joint["lowerleg01.L"] if b else center
        mat = m[t, leg if b else root]
        origin = mat[:, :3] @ anchor + mat[:, 3] * 10
        if b:
            origin[0] = 95
            basis = np.eye(3)
        else:
            basis = np.array([axis, u, np.cross(axis, u)]) @ mat[:, :3].T
        raw = p[t].astype(float) * 1000
        raw[ids] = x[t]
        data.append(
            [
                cut(v, f, origin, basis)
                for v, f in [
                    (raw, rig["faces"]),
                    (fixed[t], rig["faces"]),
                    (c[t] * 1000, reserve["f"]),
                    (inner[t], reserve["f"]),
                ]
            ]
        )
    return {
        "sections": data,
        "lines": {
            name: {
                k: v[120:].round(4).tolist()
                for k, v in d.items()
                if k
                in (
                    "vertical",
                    "yaw",
                    "ratio",
                    "forearm",
                    "skin_knee",
                    "core_knee",
                    "skin_arm",
                    "core_arm",
                )
            }
            for name, d in tracks.items()
        },
    }


if __name__ == "__main__":
    data = sections(summarize())
    template = Path(__file__).with_name("review.html").read_text()
    Path("SF7_Joints.html").write_text(
        template.replace("/*DATA*/", json.dumps(data, allow_nan=False, separators=(",", ":")))
    )
