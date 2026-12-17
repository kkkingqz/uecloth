"""Matched comparisons, desktop data only. Tables in mm relative to the same pose."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from diagnose import events, table


def read(case):
    return dict(np.load(Path(case) / "metrics.npz"))


def rows(case, table):
    with (Path(case) / (table + ".csv")).open() as f:
        return list(csv.DictReader(f))


def length(x):
    return np.linalg.norm(x, axis=-1)


def summarize(case):
    name, variant = case.split("_")
    folder = Path(case)
    data = read(case)
    raw = rows(case, "frames")
    audit = json.loads((folder / "audit.json").read_text())
    monitor = json.loads((folder / "telemetry.json").read_text())
    settings = audit["settings"]["solve"]
    assert settings["gravityy"] == (0 if variant == "zero" else -9.81)
    assert settings["veldamping"] == (0.5 if variant == "strong" else 0.0)
    support = audit["settings"]["support"]
    blend = support.get("stretchvelblend", 0.0)
    enabled = bool(support.get("dostretchvelblend", 0))
    assert enabled == (variant in ("follow", "panel", "band", "shelf", "rail"))
    assert enabled == (blend > 0) and (not enabled or blend == 0.98)
    count = sum(r["sample"] is not None for r in monitor["data"])
    hist = rows(case, "conflicts")
    summary = {
        "case": case,
        "gravity": settings["gravityy"],
        "damping": settings["veldamping"],
        "velocity_blend": blend,
        "scale_mm": audit["scale"] * 1000,
        "frames": len(raw),
        "sm_samples": count,
        "solver_seconds": audit["seconds"],
        "standing_chest_down_mm": -data["world"][120, 0, 2],
        "standing_abdomen_down_mm": -data["world"][120, 2, 2],
        "locked_max_mm": max(
            json.loads(r)["locked_mm"] for r in (folder / "progress.jsonl").read_text().splitlines()
        ),
    }
    out = []
    for event, (lo, stop, held, end, last) in events(name).items():
        for j, zone in enumerate(data["zones"]):
            v = data["local"][:, j]
            q = data["world"][:, j]
            moving = v - v[lo]
            base = v[held - 5 : held + 1].mean(0)
            decay = length(v - base)
            along = (v[stop : held + 1] - base) @ (v[stop] - base) / max(decay[stop], 1.0e-9)
            peak = lo + length(moving[lo : last + 1]).argmax()
            b = data["bones"][:, j]
            out.append(
                {
                    "case": case,
                    "event": event,
                    "zone": zone,
                    "peak_frame": int(peak),
                    "peak_mm": length(moving[peak]),
                    "local_x_mm": moving[peak, 0],
                    "local_y_mm": moving[peak, 1],
                    "local_z_mm": moving[peak, 2],
                    "max_up_mm": moving[lo : last + 1, 2].max(),
                    "max_down_mm": -moving[lo : last + 1, 2].min(),
                    "support_rise_mm": b[held, 2],
                    "actual_rise_mm": b[held, 2] + q[held, 2] - q[lo, 2],
                    "world_dz_held_mm": q[held, 2],
                    "front_held_mm": -v[held, 1],
                    "stop_mm": decay[stop],
                    "opposite_peak_mm": max(0.0, -along.min()),
                    "opposite_after_ms": (1000 * along.argmin() / 60 if along.min() < 0 else 0.0),
                    "post_peak_mm": decay[stop : held + 1].max(),
                    "after_250ms_mm": decay[stop + 15],
                    "after_500ms_mm": decay[stop + 30],
                    "drift_last_100ms_mm": length(v[held] - v[held - 6]),
                    "final_mm": length(moving[last]),
                }
            )
    return summary, hist, out


if __name__ == "__main__":
    settings = []
    conflicts = []
    zones = []
    for case in sys.argv[1:]:
        s, c, z = summarize(case)
        settings.append(s)
        conflicts.extend(c)
        zones.extend(z)
    table("runs.csv", settings)
    table("conflicts.csv", conflicts)
    table("response.csv", zones)
