"""Compare the same material triangles at the centre of the P0 overhead hold."""

import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(d / p) for p in ("TeeLift", "../Tee", "../Slide")]
from regions import Metric, area_vector, classify, table

g = Metric(Path(os.environ["P0"]))
mid = g.form[g.tri].mean(1)
area = np.linalg.norm(area_vector(g.form[g.tri]), axis=1)
zone = classify(mid)
side = np.select([mid[:, 1] < -9, mid[:, 1] > 0], ["front", "back"], default="side")
n = int(np.load("tee/garment.npz")["n"])
rows = []
for source, path, j in [
    ("SF6.4", np.load(Path(os.environ["SF64"]) / "S_grip/trajectory.npz")["shirt"], 30),
    ("SF7", np.load("tee/trajectory.npz")["x"][:, n:], 60),
]:
    q = path[[j, j + 90, j + 180]].astype(float) * 100
    assert q.shape == (3, len(g.form), 3)
    ratio = np.stack([(g.stretch(v) / g.scale).max(1) for v in q])
    local = (q[1, g.tri, 2] - q[0, g.tri, 2]).mean(1) * 10
    for label in ["all", *np.unique(zone)]:
        use = (zone == label) if label != "all" else np.ones(len(zone), bool)
        for sector in ["all"] if label == "all" else ["all", "front", "side", "back"]:
            mask = use if sector == "all" else use & (side == sector)
            if not mask.any():
                continue
            over = mask & (ratio[1] > 1)
            rows.append(
                {
                    "source": source,
                    "zone": label,
                    "sector": sector,
                    "faces": mask.sum(),
                    "over_start": (ratio[0, mask] > 1).sum(),
                    "over_top": over.sum(),
                    "over_end": (ratio[2, mask] > 1).sum(),
                    "area_over_cm2": round(float(area[over].sum()), 3),
                    "ratio95": round(float(np.percentile(ratio[1, mask], 95)), 4),
                    "peak": round(float(ratio[1, mask].max()), 4),
                    "rise_mm": round(float(np.median(local[mask])), 3),
                }
            )
table(Path("tee/stretch.csv"), rows)
