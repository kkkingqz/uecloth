#!/usr/bin/env python3
"""Extract matched observations from the pilot. No material acceptance thresholds."""
import csv
from itertools import product
import math
from pathlib import Path
import sys


def summarize(path):
    groups = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            mode = row.pop("mode")
            key = mode, int(row.pop("sides")), float(row.pop("return_gain"))
            step = int(row.pop("step"))
            samples = groups.setdefault(key, [])
            values = {k: float(v) for k, v in row.items()}
            if step != len(samples) or not all(map(math.isfinite, values.values())):
                raise ValueError(f"{key} invalid row {step}")
            samples.append(values)

    expected = set(product(("return", "pressure", "volume"), (24, 48), (0.05, 0.15)))
    if set(groups) != expected:
        raise ValueError("Unexpected series")
    for (mode, sides, gain), rows in groups.items():
        if len(rows) != 421:
            raise ValueError(f"{mode}/{sides}/{gain}: missing rows")
        base, tight, expanded, end = (rows[i] for i in (60, 170, 250, 420))
        gap = min(r["min_radial_gap_cm"] for r in rows)
        if gap <= 0 or not tight["cross_candidates"] or not expanded["cross_candidates"]:
            raise ValueError(f"{mode}/{sides}/{gain}: layer crossing or no inter-layer candidates")
        yield {
            "mode": mode, "sides": sides, "return_gain": gain,
            "unloaded_radius_cm": base["center_cm"],
            "compression_cm": base["center_cm"] - tight["center_cm"],
            "edge_rise_cm": tight["shoulder_cm"] - base["shoulder_cm"],
            "volume_vs_target_pct": tight["volume_delta_pct"],
            "volume_vs_unloaded_pct": 100 * (tight["volume_delta_pct"] - base["volume_delta_pct"]) /
                                      (100 + base["volume_delta_pct"]),
            "strain_pct": tight["band_strain_pct"],
            "expanded_strain_pct": expanded["band_strain_pct"],
            "residual_cm": end["center_cm"] - base["center_cm"],
            "min_radial_gap_cm": gap,
        }


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    results = list(summarize(folder / "profiles.csv"))
    with (folder / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0].keys())
        writer.writeheader()
        for row in results:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
    print(folder / "summary.csv")
