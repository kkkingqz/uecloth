"""Would the measured obstacle or fabric have cut through the unopposed moving skin?"""

import sys
from pathlib import Path

import numpy as np
from diagnose import check, load, rig, table
from paired_motion import length, trajectory
from report import read


def replay(case):
    p, c, _ = load("kneel")
    bare = trajectory("kneel_follow")
    result = trajectory(case)
    ids = bare["ids"].astype("i")
    np.testing.assert_array_equal(ids, result["ids"])
    bare_skin = np.ascontiguousarray(bare["skin"])
    skin = result["skin"]
    tool = np.load(Path(case) / "tool.npz")
    cloth = case.endswith("band")
    rail = case.endswith("rail")
    v = result["x"][:, len(result["mass"]) :] if cloth else tool["v"]
    v = np.ascontiguousarray(v, float) * 1000
    f = np.ascontiguousarray(tool["f"], "i")
    hits = check(p, c, ids, bare_skin, (v, f))
    actual = read(case)["hits"]

    # Inside depths use the box and inscribed 48-sided cylinder, in mm.
    def inside(q):
        if cloth:
            return np.zeros(len(p))
        if rail:
            b = np.stack(
                [
                    np.cos(np.arange(48) * np.pi / 24 + np.pi / 48),
                    np.sin(np.arange(48) * np.pi / 24 + np.pi / 48),
                ]
            )
            r = q[:, :, 1:] - v[:, None, :, 1:].mean(2)
            gap = 33 * np.cos(np.pi / 48) - (r @ b).max(2)
            return np.minimum(gap, 86 - abs(q[:, :, 0])).max(1).clip(min=0)
        return np.minimum(q - v.min(1)[:, None], v.max(1)[:, None] - q).min(2).max(1).clip(min=0)

    raw = inside(bare_skin)
    post = inside(skin)
    sel = rig["region_weights"][ids, 3 if rail else 1] > 0.5
    data = []
    for i in range(len(p)):
        dx = skin[i, sel] - bare_skin[i, sel]
        data.append(
            {
                "case": case,
                "frame": i,
                "free_pairs": int(hits[i, 5]),
                "actual_pairs": int(actual[i, 5]),
                "free_depth_mm": raw[i],
                "actual_depth_mm": post[i],
                "peak_mm": length(dx).max(),
                "peak_up_mm": dx[:, 2].max(),
                "shell_close": int(actual[i, 10]),
            }
        )
    table(Path(case) / "replay.csv", data)
    ix = np.flatnonzero(hits[:, 5])
    print(case, len(ix), ix[:1], ix[-1:], raw.max(), post.max(), data[245], flush=True)


if __name__ == "__main__":
    for k in sys.argv[1:]:
        replay(k)
