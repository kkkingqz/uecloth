"""Compare matched surface pairs and zone motion with the unamplified reference."""

import csv
import sys

import numpy as np
from analysis import component, load, rig, table
from localize import locate


def compare(cases):
    areas = []
    changes = []
    locations = []
    for name in cases:
        action, _ = name.split("_")
        with open(name + ".csv") as stream:
            rows = list(csv.DictReader(stream))
        p, _, m, ids, x, _, _ = load(name)
        delta = x - p[:, ids]
        main, other = component(action, m, ids, delta)
        stop = len(p) - 71
        for j, label in enumerate(rig["zones"][1:]):
            values = main[:, j] - main[-6:, j].mean()
            np.testing.assert_allclose(values, [float(r[label]) for r in rows], atol=1e-6)
            areas.append(
                {
                    "case": name,
                    "zone": label,
                    "span": np.ptp(values[stop:]),
                    "peak_moving": max(abs(values[120:stop])),
                    "secondary_span": np.ptp(other[stop:, j]),
                    "residual500": max(abs(values[stop + 30 :])),
                }
            )
        if any(int(row["added_self"]) for row in rows):
            locations.extend(locate(name, load))
    if locations:
        table("locations.csv", locations)

    def pairs(name):
        return {(r["frame"], r["face_a"], r["face_b"]) for r in locations if r["case"] == name}

    for name in cases:
        action = name.split("_")[0]
        if action + "_base" not in cases:
            continue
        control = pairs(action + "_base")
        current = pairs(name)
        arm = [
            r for r in locations if r["case"] == name and ("arm" in r["bone_a"] or "arm" in r["bone_b"])
        ]
        changes.append(
            {
                "case": name,
                "total": len(current),
                "shared": len(current & control),
                "added": len(current - control),
                "removed": len(control - current),
                "arm": len(arm),
                "arm_frames": len({r["frame"] for r in arm}),
            }
        )
    table("areas.csv", areas)
    if changes:
        table("changes.csv", changes)


if __name__ == "__main__":
    compare(sys.argv[1:])
