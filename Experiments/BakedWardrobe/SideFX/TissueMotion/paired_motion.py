"""Same weights, same skeleton, same pose. Paired effects include solver variability."""

import os
import sys
from pathlib import Path

import numpy as np
from diagnose import events, rig, table
from report import length, read, rows


def trajectory(case):
    d = dict(np.load(Path(case) / "trajectory.npz"))
    d["skin"] = d["x"][:, : len(d["ids"])].astype(float) * 1000
    return d


def pairs(name, first, second):
    x, y = [trajectory(name + "_" + k) for k in (first, second)]
    for key in ["ids", "faces", "stiffness", "mass", "mobility"]:
        np.testing.assert_array_equal(x[key], y[key])
    a, b = [read(name + "_" + k) for k in (first, second)]
    w = a["world"] - b["world"]
    v = a["local"] - b["local"]
    for event, (lo, stop, held, end, last) in events(name).items():
        for i, z in enumerate(a["zones"]):
            for state, t in [("initial", lo), ("stop", stop), ("hold", held)]:
                yield {
                    "action": event,
                    "first": first,
                    "second": second,
                    "zone": z,
                    "state": state,
                    "frame": t,
                    "world_down_mm": -w[t, i, 2],
                    "local_up_mm": v[t, i, 2],
                    "local_front_mm": -v[t, i, 1],
                    "dist_mm": length(w[t, i]),
                    "peak_mm": length(w[lo : last + 1, i]).max(),
                }


def speeds(case):
    q = read(case)
    m = np.load("series.npz")["m"]
    slow = np.arange(346, 401, 3)
    fast = np.arange(557, 576)
    for phase, ii, jj in [("down", slow, fast), ("up", slow + 96, fast + 60)]:
        np.testing.assert_array_equal(m[ii], m[jj])
        v = q["local"][jj] - q["local"][ii]
        for i, z in enumerate(q["zones"]):
            k = length(v[:, i]).argmax()
            yield {
                "case": case,
                "phase": phase,
                "zone": z,
                "peak_difference_mm": length(v[k, i]),
                "slow_frame": ii[k],
                "fast_frame": jj[k],
                "local_z_mm": v[k, i, 2],
                "at_end_mm": length(v[-1, i]),
            }


def contact(case, control):
    a, b = trajectory(case), trajectory(control)
    np.testing.assert_array_equal(a["ids"], b["ids"])
    np.testing.assert_array_equal(a["stiffness"], b["stiffness"])
    x = a["skin"] - b["skin"]
    w = read(case)
    y = w["world"] - read(control)["world"]
    z = 0 if not case.endswith("rail") else 2
    sel = rig["region_weights"][a["ids"], 1 + z] > 0.5
    pairs = w["hits"]
    pos = rows(case, "frames")
    base = rows(control, "frames")
    has = np.flatnonzero(pairs[:, 10] > 0)
    cloth = case.endswith("band")
    stretch = 0.0
    if cloth:
        ext = np.load(Path(case) / "tool.npz")
        f = ext["f"]
        edge = np.unique(np.sort(np.concatenate([f[:, [i, i - 1]] for i in range(3)]), axis=1), axis=0)

        def dist(x):
            return length(x[..., edge[:, 0], :] - x[..., edge[:, 1], :])

        v = a["x"][:, len(a["mass"]) :]
        np.testing.assert_allclose(v[:, ext["grip"]], ext["v"][:, ext["grip"]], atol=1.0e-6)
        stretch = 100 * np.max(dist(v[120:]) / dist(ext["rest"]) - 1)
    ctrl_pairs = pairs[:, 5]

    def frame_count(k):
        return int(np.count_nonzero(pairs[:, k]))

    for i in [120, 190, 220, 245, 269, 300]:
        yield {
            "case": case,
            "control": control,
            "zone": w["zones"][z],
            "frame": i,
            "near_points": int(pairs[i, 10]),
            "first_near": int(has[0]) if len(has) else -1,
            "last_near": int(has[-1]) if len(has) else -1,
            "pose_pair_frames": frame_count(7),
            "contact_pair_frames": frame_count(5),
            "contact_pairs": int(ctrl_pairs[i]),
            "garment_self_frames": frame_count(6),
            "zone_up_mm": y[i, z, 2],
            "zone_back_mm": y[i, z, 1],
            "zone_peak_up_mm": x[i, sel, 2].max(),
            "zone_peak_mm": length(x[i, sel]).max(),
            "other_chest_up_mm": y[i, 1, 2],
            "abdomen_up_mm": y[i, 2, 2],
            "volume_difference_ml": float(pos[i]["skin_ml"]) - float(base[i]["skin_ml"]),
            "peak_edge_stretch_pct": stretch,
        }


if __name__ == "__main__":
    variants = sys.argv[1:]
    table("gravity.csv", [v for name in ["series", "kneel"] for v in pairs(name, "active", "zero")])
    table("speeds.csv", [v for case in variants if case.startswith("series_") for v in speeds(case)])
    old = trajectory(Path(os.environ["SF71"]) / "strong_dense")
    new = trajectory("series_strong")
    np.testing.assert_array_equal(old["ids"], new["ids"])
    np.testing.assert_allclose(old["stiffness"], new["stiffness"], rtol=1.0e-6)
    print("SF7.1 120 max mm", length(old["skin"][120] - new["skin"][120]).max())
    if "kneel_band" in variants:
        table(
            "support.csv",
            [p for k in ("band", "shelf", "rail") for p in contact("kneel_" + k, os.environ["MATCHED"])],
        )
