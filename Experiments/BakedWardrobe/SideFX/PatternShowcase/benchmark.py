from place import audit
from pathlib import Path
import numpy as np, csv, sys

r = np.load("rig.npz")
m = np.load("W21.npz")
ref = np.load("block2/measure_1/trajectory.npz")["x"]
for path in map(Path, sys.argv[1:]):
    if not (path / "telemetry.json").exists():
        continue
    run = np.load(path / "trajectory.npz")
    ids = run["ids"]
    x = run["x"]
    v = np.repeat(r["vertices_cm"][None] * 0.01, len(x), axis=0)
    v[:, ids] = x[:, : len(ids)]
    c = x[:, 27074:]
    hits = audit(v * 1000, r["faces"], c * 1000, m["f"])
    delta = np.linalg.norm(x - ref, axis=2) * 1000
    profile = list(csv.reader(open(path / "profile.csv")))
    det = sum(float(t[7]) for t in profile if t[0].endswith("detangle"))
    print(
        path,
        hits[:, :2].sum(0),
        np.array_equal(x, ref),
        np.round(np.percentile(delta.ravel(), [95, 99, 100]), 3),
        np.round(np.percentile(delta[:, 27074:], [95, 99, 100]), 3),
        round(det, 1),
        "/",
        profile[1][7],
    )
