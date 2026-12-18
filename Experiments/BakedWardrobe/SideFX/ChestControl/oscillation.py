"""Matched stopping tests, using the same area weights as SF7."""

import sys

import numpy as np
from compare_lift import check, inputs, read, rig, root, table, weights
from control import pulse


def profile():
    mat = pulse()
    p, c, _ = inputs(1)
    d = mat[:, 0, :, 3][:, None, :] * 10
    return p + d, c + d, mat


def oscillations(cases):
    out = []
    for case in cases:
        impulse = case.startswith(("pulse", "damping"))
        if impulse:
            p, c, _ = profile()
            stop, end = 130, 200
            ids, x = read(case, len(p))
            w = weights(ids)
            delta = x - p[:, ids]
            assert np.abs(delta[:, rig["mobility"][ids] == 0]).max() < 0.002
            residual = w.T @ delta
            h = check(p, c, ids, x)
        else:
            stop, end = 575, 617
            data = np.load(root / case / "metrics.npz")
            residual = np.pad(data["local"], ((0, 0), (1, 0), (0, 0)))
            h = data["hits"]
        for j, zone in enumerate(rig["zones"][1:], 1):
            dz = residual[stop : end + 1, j, 2] - residual[end - 5 : end + 1, j, 2].mean()
            out.append(
                {
                    "case": case,
                    "zone": zone,
                    "stop_mm": dz[0],
                    "min_mm": dz.min(),
                    "max_mm": dz.max(),
                    "span_mm": np.ptp(dz),
                    "opposite_mm": max(0, (-np.sign(dz[0]) * dz).max()),
                    "at250ms_mm": dz[15],
                    "at500ms_mm": dz[30],
                    "self_frames": int((h[stop - 10 : end + 1, 0] > 0).sum()),
                    "core_frames": int((h[stop - 10 : end + 1, 1] > 0).sum()),
                    "chest_self": int((h[stop - 10 : end + 1, 11] > 0).sum()),
                    "chest_core": int((h[stop - 10 : end + 1, 13] > 0).sum()),
                }
            )
        if impulse:
            table(
                case + ".csv",
                [
                    {
                        "frame": i,
                        "chest_L": v[1, 2],
                        "chest_R": v[2, 2],
                        "abdomen": v[3, 2],
                        "glute_L": v[4, 2],
                        "thigh_L": v[6, 2],
                        "self_pairs": int(h[i, 0]),
                        "core_pairs": int(h[i, 1]),
                    }
                    for i, v in enumerate(residual)
                ],
            )
        print(case, out[-(len(rig["zones"]) - 1)], flush=True)
    table("oscillations.csv", out)


if __name__ == "__main__":
    oscillations(sys.argv[1:])
