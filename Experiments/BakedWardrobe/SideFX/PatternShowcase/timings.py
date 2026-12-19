import json, sys, numpy as np
from pathlib import Path

for name in sys.argv[1:]:
    path = Path(name)
    if not (path / "times.csv").is_file():
        continue
    ts = np.atleast_2d(np.loadtxt(path / "times.csv", delimiter=","))
    y = ts[4:]
    d = np.diff(y, axis=0)
    if not len(d):
        continue
    print(
        name,
        len(ts),
        "s/f, process, thread, threads",
        np.round(
            [d[:, 1].mean(), d[:, 2].sum() / d[:, 1].sum(), d[:, 3].sum() / d[:, 1].sum(), ts[-1, -1]], 3
        ),
        end=" ",
    )
    if (path / "telemetry.json").is_file():
        a = json.load(open(path / "telemetry.json"))
        samples = [r for r in a["data"] if ts[4, 1] < r["t"] < ts[-1, 1]]
        gpu = [r["device_pct"] for r in samples]
        print("gpu avg %.1f max %s" % (np.mean(gpu), max(gpu)))
        sm = {r["sample"][0]: r["sample"][1] for r in samples if r["sample"] is not None}
        if sm:
            print("SM avg", round(np.mean(list(sm.values())), 2), "count", len(sm))
    else:
        print()
