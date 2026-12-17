"""Compare the same tee vertices with the skin material nearest to them at frame 30."""

import sys
from pathlib import Path

import numpy as np
from model import Model, table

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "HemisphereSlip"))
from metrics import nearest


def nearby(query, p, tri, dz):
    # Each query has at least one vertex within R. No closer triangle can miss its box.
    distance = []
    movement = []
    for chunk in np.array_split(query, (len(query) + 11) // 12):
        sq = ((chunk[:, None] - p) ** 2).sum(2)
        radius = np.sqrt(sq.min(1)).max() + 1.0e-6
        keep = ((tri.max(1) >= chunk.min(0) - radius) & (tri.min(1) <= chunk.max(0) + radius)).all(1)
        d, m = nearest(chunk, tri[keep], dz[keep])
        distance.extend(d)
        movement.extend(m)
    return np.asarray(distance), np.asarray(movement)


def zones(model):
    x, y, z = model.g.form.T
    hem = np.isin(np.arange(len(z)), model.hem)
    for label, mask in [
        ("chest", (z >= 33) & (z < 40) & (abs(x) < 18)),
        ("under", (z >= 27) & (z < 33) & (abs(x) < 18)),
        ("waist", (z >= 20) & (z < 27) & (abs(x) < 18)),
        ("hem", hem),
    ]:
        for side, test in [("front", y < -9), ("side", (y >= -9) & (y <= 0)), ("back", y > 0)]:
            yield label, side, mask & test


def track(name, root, src, m, mode):
    r = np.load(root / ("S_" + mode) / "trajectory.npz")
    b = np.load(src / "S/input.npz")["body"][[0, 90]].astype("f").astype(float) * 1000
    b[:, r["ids"]] = r["skin"][[30, 120]].astype(float) * 1000
    tee = r["shirt"][[30, 120]].astype(float) * 1000
    change = (b[1] - b[0])[:, 2]
    for zone, side, g in zones(m):
        start, ref = nearby(tee[0, g], b[0], b[0, m.tri], change[m.tri])
        end, _ = nearby(tee[1, g], b[1], b[1, m.tri], change[m.tri])
        rise = tee[1, g, 2] - tee[0, g, 2]
        yield {
            "support": name,
            "mode": mode,
            "zone": zone,
            "side": side,
            "n": int(g.sum()),
            "gap_start": np.median(start),
            "gap_top": np.median(end),
            "close_start": int(sum(start <= 4)),
            "close_top": int(sum(end <= 4)),
            "skin_z": np.median(ref),
            "shirt_z": np.median(rise),
            "delta_z": np.median(rise - ref),
        }


if __name__ == "__main__":
    p0, p1, p3, prev = map(Path, sys.argv[1:5])
    model = Model(p0, p1, "S")
    rows = []
    for item in sys.argv[5:]:
        name, mode = item.split("/")
        root = prev if name == "original" else Path(name)
        src = p3 if name == "original" else root / "input"
        for row in track(name, root, src, model, mode):
            rows.append(
                {k: round(float(v), 4) if isinstance(v, np.floating) else v for k, v in row.items()}
            )
    table(Path("nearby.csv"), rows)
