"""Compare fixed material zones of the same tee without changing its positions."""

import csv
import ctypes as ct
import sys
from pathlib import Path

import numpy as np
from common import Metric, table

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ChestResponse"))
from measure_response import area_vector


def classify(p):
    x, _, z = p.T
    return np.select(
        [abs(x) >= 18, z >= 40, z >= 33, z >= 27, z >= 20],
        ["sleeve", "shoulder", "chest", "under", "waist"],
        default="bottom",
    )


def evaluate(case, p3, g):
    if "bare" in case:
        return []
    d = Path(case)
    data = np.load(p3 / case[0] / "input.npz")
    r = np.load(d / "trajectory.npz")
    path = r["shirt"].astype(float) * 100
    mid = g.form[g.tri].mean(1)
    zones = classify(mid)
    lib = ct.CDLL(str(Path("skin.so").resolve()))
    lib.locate.argtypes = [
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
    ]
    body = data["body"]
    faces = np.ascontiguousarray(data["faces"], "i")
    with (d / "frames.csv").open() as f:
        frames = list(csv.DictReader(f))
    counts = np.zeros(len(mid), "i")
    for i, row in enumerate(frames):
        if int(row["hits"]) == 0:
            continue
        skin = np.ascontiguousarray(body[max(0, i - 30)].astype("f").astype(float) * 100)
        skin[r["ids"]] = r["skin"][i].astype(float) * 100
        flags = np.zeros(len(mid), "i")
        n = lib.locate(
            len(g.tri),
            g.tri.ctypes.data,
            path[i].ctypes.data,
            len(faces),
            faces.ctypes.data,
            skin.ctypes.data,
            flags.ctypes.data,
        )
        assert n == int(row["hits"])
        counts += flags
    xyz = path[120, g.tri]
    rise = (xyz - path[30, g.tri]).mean(1)[:, 2] * 10
    strain = g.stretch(path[120]) / g.scale
    initial = g.stretch(path[30]) / g.scale
    area = np.linalg.norm(area_vector(g.form[g.tri]), axis=1)
    rows = []
    for zone in np.unique(zones):
        for side, select in [
            ("front", mid[:, 1] < -9),
            ("back", mid[:, 1] > 0),
            ("side", (mid[:, 1] >= -9) & (mid[:, 1] <= 0)),
        ]:
            mask = (zones == zone) & select
            if not mask.any():
                continue
            over = (strain[mask] > 1).any(1)
            rows.append(
                {
                    "case": case,
                    "zone": zone,
                    "sector": side,
                    "triangles": int(mask.sum()),
                    "pairs": int(counts[mask].sum()),
                    "rise": round(np.median(rise[mask]), 3),
                    "over0": int((initial[mask] > 1).any(1).sum()),
                    "over90": int(over.sum()),
                    "area_cm2": round(area[mask][over].sum(), 3),
                    "ratio95": round(np.percentile(strain[mask].max(1), 95), 3),
                }
            )
    assert sum(r["over90"] for r in rows) == int(frames[120]["over_faces"])
    return rows


if __name__ == "__main__":
    metric = Metric(Path(sys.argv[1]))
    table(
        Path("regions.csv"),
        [r for case in sys.argv[3:] for r in evaluate(case, Path(sys.argv[2]), metric)],
    )
