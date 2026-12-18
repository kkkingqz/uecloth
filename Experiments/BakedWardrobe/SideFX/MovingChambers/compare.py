"""Paired effects with the same skeletal animation in all four runs."""

import csv

import numpy as np
from measure_motion import PHASES, rig, save


def compare():
    data = {}
    tracks = {}
    rows = []
    for name in ("body", "common", "combined", "direct"):
        with open(name + "/phases.csv") as f:
            rows.extend(csv.DictReader(f))
        with np.load(name + "/trajectory.npz") as sim:
            tracks[name] = sim["x"]
            ids = sim["ids"]
        data[name] = np.genfromtxt(name + "/measurements.csv", names=True, delimiter=",")
    save("results.csv", rows)
    mat = np.load("targets.npz")["m"]
    for dressed in ("combined", "direct"):
        with np.load("common/garment.npz") as a, np.load(dressed + "/garment.npz") as b:
            for key in ("grip", "rest", "f", "start"):
                np.testing.assert_array_equal(a[key], b[key])
    chest = rig["region_weights"][ids, 1:3].sum(1) > 0.35
    waist = (
        (rig["vertices_cm"][ids, 2] > -1)
        & (rig["vertices_cm"][ids, 2] < 14)
        & (abs(rig["vertices_cm"][ids, 0]) < 26)
    )
    hem = []
    for name in ("common", "combined", "direct"):
        # Track the same material points in the pelvis frame, allowing the skirt to yaw.
        edge = tracks[name][:, -104:, :].astype(float) * 1000
        lift = edge[:, :, 2] - mat[:, 0, 2, 3, None] * 10
        lift -= lift[120:121].copy()
        for phase, (lo, hi) in PHASES.items():
            segment = lift[lo:hi]
            hem.append(
                {
                    "run": name,
                    "phase": phase,
                    "front_rise_mm": max(0.0, segment[:, 78].max()),
                    "front_fall_mm": max(0.0, -segment[:, 78].min()),
                    "back_rise_mm": max(0.0, segment[:, 26].max()),
                    "back_fall_mm": max(0.0, -segment[:, 26].min()),
                    "any_rise_mm": max(0.0, segment.max()),
                    "any_fall_mm": max(0.0, -segment.min()),
                    "front_end_mm": segment[-1, 78],
                    "back_end_mm": segment[-1, 26],
                    "frame_of_front_peak": int(lo + np.argmax(segment[:, 78])),
                }
            )
    save("hem.csv", hem)
    out = []
    for t in range(len(mat)):
        row = {"frame": t}
        for name in ("common", "combined", "direct"):
            ring = tracks[name][t, -2704:-2600]
            front = (ring[78] - ring.mean(0)) @ mat[t, 0, :, :3]
            row[name + "_yaw"] = np.degrees(np.arctan2(front[0], -front[1]))
        for other, kind in [("body", "vs_body"), ("common", "vs_common"), ("combined", "vs_ramp")]:
            q = tracks["direct"][t, : len(ids)] - tracks[other][t, : len(ids)]
            delta = np.linalg.norm(q.astype(float), axis=1) * 1000
            for mask, zone in [(chest, "chest"), (waist, "waist")]:
                row[kind + "_" + zone + "_95_mm"] = np.percentile(delta[mask], 95)
        out.append(row)
    save("effects.csv", out)
    stats = []
    for phase, (lo, hi) in PHASES.items():
        s = {"phase": phase}
        for key in list(out[0])[1:]:
            s[key] = max(abs(row[key]) for row in out[lo:hi])
        for name in ("common", "combined", "direct"):
            q = data[name][lo:hi]
            for key in ("drop", "span", "tilt"):
                s[name + "_" + key + "_delta"] = q[key][-1] - q[key][0]
            s[name + "_yaw_end"] = out[hi - 1][name + "_yaw"]
            s[name + "_under_hips"] = np.count_nonzero(q["high"] < -220)
        stats.append(s)
    save("effects_by_phase.csv", stats)


if __name__ == "__main__":
    compare()
