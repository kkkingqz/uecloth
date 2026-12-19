"""Summarize full and visible frames separately."""

from pathlib import Path
import csv
import numpy as np

rows = []
for p in sorted(Path(".").glob("block?/W*/measured.csv")):
    data = list(csv.DictReader(p.open()))
    for section in ["all", "shown", *dict.fromkeys(d["clip"] for d in data if d["clip"] != "settle")]:
        v = [
            r
            for r in data
            if section == "all" or (section == "shown" and r["clip"] != "settle") or r["clip"] == section
        ]
        a = lambda key: np.array([float(r[key]) for r in v])
        row = dict(
            block=p.parents[1].name,
            item=p.parent.name,
            clip=section,
            frames=len(v),
            hits=int(np.count_nonzero(a("pairs"))),
            max_pairs=int(a("pairs").max()),
            self_frames=int(np.count_nonzero(a("self_pairs"))),
            max_self=int(a("self_pairs").max()),
            peak_delta_mm=round(float(max(a("body_delta_mm"))), 2),
            settled_inward_mm=round(float(data[120]["inward_mm"]), 2),
            peak_stretch99=round(float(max(a("stretch99"))), 2),
            min_hem_mm=round(float(min(a("hem_mm"))), 1),
        )
        rows.append(row)
        if section == "shown":
            print(*row.values())
if rows:
    with open("results.csv", "w") as stream:
        wr = csv.DictWriter(stream, fieldnames=rows[0].keys())
        wr.writeheader()
        wr.writerows(rows)
