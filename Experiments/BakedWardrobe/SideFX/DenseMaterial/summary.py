import csv
import json
from pathlib import Path

import numpy as np
from cases import CASES

rows = []
for name in CASES:
    p = Path(name)

    a = np.genfromtxt(p / "measurements.csv", delimiter=",", names=True)
    b = np.genfromtxt(p / "contacts.csv", delimiter=",", names=True)
    assert len(a) == len(b) == 437
    for clip, lo, hi in [
        ("standing", 120, 121),
        ("squats", 121, 261),
        ("turns", 261, 367),
        ("rest", 367, 437),
        ("all", 0, 437),
    ]:
        x = a[lo:hi]
        y = b[lo:hi]
        extra = y["extra_arm"] + y["extra_other"] + y["extra_knee"]
        hits = y["core_arm"] + y["core_knee"] + y["core_other"]
        rows.append(
            {
                "case": name,
                "clip": clip,
                "frames": len(x),
                "peak_mm": round(x["max_mm"].max(), 3),
                "peak_chest_mm": round(x["chest_peak_mm"].max(), 3),
                "max_chest_p95_pct": round(x["chest_p95_pct"].max(), 3),
                "max_p95_pct": round(x["p95_pct"].max(), 3),
                "min_body_volume_change_pct": round(x["rest_volume_pct"].min(), 3),
                "max_body_volume_change_pct": round(x["rest_volume_pct"].max(), 3),
                "extra_arm": int(y["extra_arm"].sum()),
                "extra_knee": int(y["extra_knee"].sum()),
                "extra_other": int(y["extra_other"].sum()),
                "frames_extra": int(np.count_nonzero(extra)),
                "core_pairs": int(hits.sum()),
                "frames_core": int(np.count_nonzero(hits)),
            }
        )
    print(
        name,
        rows[-1]["frames_extra"],
        rows[-1]["core_pairs"],
        json.loads((p / "audit.json").read_text())["warnings"],
    )
with open("measurements_summary.csv", "w") as stream:
    out = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
