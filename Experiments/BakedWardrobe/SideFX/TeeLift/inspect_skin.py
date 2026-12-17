"""Locate large rotations relative to the posed body and the matched unloaded solve."""

import sys
from pathlib import Path

import numpy as np
from model import norm, table

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ChestResponse"))
from measure_response import area_vector


def inspect(src, name):
    d = Path(name)
    r = np.load(d / "trajectory.npz")
    neutral = np.load(src / name[0] / "input.npz")["body"][:, r["ids"]]
    ref = name[0] + ("_bare_six" if "six" in name else "_bare")
    base = np.load(ref + "/trajectory.npz")["skin"][42:].astype(float)
    skin = r["skin"].astype(float)
    triangles = np.load(d / "shell.npz")["faces"][:680]
    changes = {}
    maximum = []
    for i, x in enumerate(skin):
        a = neutral[max(i - 30, 0)]
        b = base[i]
        normals = [area_vector(y[triangles]) for y in (a, b, x)]
        n0, n1, n2 = [n / norm(n)[:, None] for n in normals]
        turn = np.degrees(np.arccos(np.clip((n0 * n2).sum(1), -1, 1)))
        paired = np.degrees(np.arccos(np.clip((n1 * n2).sum(1), -1, 1)))
        delta = 1000 * norm(x - b)
        maximum.append((float(delta.max()), i, int(delta.argmax())))
        for k in np.where((turn >= 90) | (paired >= 90))[0]:
            changes.setdefault(k, []).append(
                (i, turn[k], paired[k], norm(normals[0][k]) * 1e6, norm(normals[2][k]) * 1e6)
            )
    peak, i, j = max(maximum)
    rows = []
    for k, events in changes.items():
        e = np.asarray(events)
        xyz = neutral[0, triangles[k]].mean(0) * 1000
        rows.append(
            {
                "case": name,
                "vertices": " ".join(map(str, r["ids"][triangles[k]])),
                "count": len(events),
                "first": events[0][0],
                "last": events[-1][0],
                "x": xyz[0],
                "y": xyz[1],
                "z": xyz[2],
                "max_angle": e[:, 1].max(),
                "paired_angle": e[:, 2].max(),
                "base_area": e[:, 3].mean(),
                "min_area": e[:, 4].min(),
            }
        )
    print(name, "max shift vs bare (mm, frame, id)", peak, i, r["ids"][j], "turns", rows, flush=True)
    return rows


if __name__ == "__main__":
    data = [
        item
        for name in sys.argv[2:]
        if "bare" not in name and "hard" not in name
        for item in inspect(Path(sys.argv[1]), name)
    ]
    if data:
        table(
            Path("rotations.csv"),
            [
                {
                    k: round(float(v), 5) if isinstance(v, (np.floating, float)) else v
                    for k, v in r.items()
                }
                for r in data
            ],
        )
