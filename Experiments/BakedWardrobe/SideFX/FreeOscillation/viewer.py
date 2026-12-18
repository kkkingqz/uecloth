"""One offline viewer with local displacements of several body regions."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from excitation import here, poses
from metrics import load

sys.path.insert(0, str(here.parent))
from ChestControl.preview import pack


def track(action, runs):
    first = 110
    p, _, m = poses(action)

    def samples():
        for name in runs:
            _, _, _, ids, x, dz, _ = load(name)
            value = float(name.split("_")[1])
            with open(name + ".csv") as f:
                rows = list(csv.DictReader(f))
            areas = dz[first:, [0, 2, 3, 5]].T.round(4).tolist()
            np.testing.assert_allclose(
                [float(r["chest.L"]) for r in rows[first:]], areas[0], atol=0.0001
            )
            issues = [bool(int(r["added_self"]) or int(r["core"])) for r in rows[first:]]
            chest = [
                bool(int(r["chest_self"]) or int(r["chest_core"]) or int(r["chest_turn"]))
                for r in rows[first:]
            ]
            yield (
                ids,
                x,
                {"value": value, "line": areas[0], "areas": areas, "issues": issues, "chest": chest},
            )

    data = pack(action, False, first, p.astype(float) * 1000, m, samples())
    return dict(data, stop=len(p) - 71)


if __name__ == "__main__":
    names = sys.argv[1:]
    clips = []
    for action in ("pulse", "slow", "fast"):
        runs = sorted(
            (n for n in names if n.startswith(action + "_")), key=lambda n: float(n.split("_")[1])
        )
        if runs:
            clips.append(track(action, runs))
    html = (here.parent / "ChestControl" / "viewer.html").read_text()
    Path("SF7_Inertia.html").write_text(
        html.replace("/*TRACKS*/", json.dumps(clips, separators=(",", ":"), allow_nan=False))
    )
