"""Read-only diagnostic for the P1.6 replay. No resimulation or acceptance thresholds."""

import csv
import json
from pathlib import Path
import sys

import numpy as np

from cache import Metric, inputs


def compare(base, replay):
    p0 = inputs(base)["p0"]
    pattern = Metric(p0)
    rim = np.unique(pattern.rim)
    hem = rim[pattern.form[rim, 2] < 20]
    assert len(hem) == 64
    rows = []
    pos = 0
    path = replay / "readback.bin"
    index = json.loads((replay / "index.json").read_text())
    for item in index:
        body, case = item["body"], item["case"]
        with np.load(p0 / body / "arms_up.npz") as source:
            weight, transforms = source["envelope"], source["transform_cm"]
        # Exclude the initial stance, the top hold and the final stance.
        up = np.flatnonzero((weight[:90] > 0) & (weight[:90] < 1))
        down = 180 - up
        np.testing.assert_allclose(transforms[up], transforms[down], rtol=0, atol=1e-10)
        assert len(up) == 53
        nb, ng = item["nb"], item["ng"]
        data = np.memmap(path, "<f4", "r", offset=pos, shape=(181, nb + ng, 3))
        pos += data.nbytes
        # Same material point IDs within each clip. The first 1615 are the original pattern.
        cloth = data[:, nb:]
        delta = (cloth[down].astype(float) - cloth[up]) * 10
        distances = np.linalg.norm(delta, axis=2)
        hem_height = np.median(delta[:, hem, 2], axis=1)
        rows.append(
            dict(
                body=body,
                case=case,
                pose_pairs=len(up),
                vertices=ng,
                distance50_mm=round(float(np.median(distances)), 3),
                distance95_mm=round(float(np.percentile(distances, 95)), 3),
                median_hem_down_minus_up_mm=round(float(np.median(hem_height)), 3),
                peak_abs_hem_mm=round(float(np.abs(hem_height).max()), 3),
            )
        )
    assert pos == path.stat().st_size and len(rows) == 23
    return rows


if __name__ == "__main__":
    result = compare(*map(Path, sys.argv[1:]))
    writer = csv.DictWriter(sys.stdout, fieldnames=result[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)
