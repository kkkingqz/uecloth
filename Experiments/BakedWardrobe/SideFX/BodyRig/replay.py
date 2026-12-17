"""Check the source frame lookup, skin cache and independence of the regional controls."""

import sys
from pathlib import Path

import numpy as np
from maps import config, fields
from motions import CLIPS, read_body, skinner


def main(folder):
    top, s = read_body(folder)
    d = np.load("rig.npz")
    ref = fields(top, s, config())
    for k, v in ref.items():
        np.testing.assert_array_equal(v, d[k])
    for j, label in enumerate(d["zones"][1:], 1):
        choices = config()
        before = choices[label]["mobility"]
        choices[label]["mobility"] = 1.0 if before < 0.5 else 0.0
        modified = fields(top, s, choices)
        expected = (choices[label]["mobility"] - before) * ref["region_weights"][:, j]
        np.testing.assert_allclose(modified["mobility"] - ref["mobility"], expected, atol=2.0e-7)
        np.testing.assert_array_equal(modified["target_mm"], ref["target_mm"])
    poses = d["transform_cm"]
    frames = np.concatenate([np.load(folder / (clip + ".npz"))["transform_cm"] for clip in CLIPS])
    np.testing.assert_array_equal(poses[d["lookup"]], frames)
    cache = np.load("skin_cm.npy", mmap_mode="r")
    skin = skinner(top, s["vertices_cm"])
    core = skinner({"indices": d["core_indices"], "weights": d["core_weights"]}, d["core_rest_cm"])
    centres = d["core_cm"]
    for i, t in enumerate(poses):
        np.testing.assert_array_equal(skin(t), cache[i])
        np.testing.assert_array_equal(core(t), centres[i])
    print(len(poses), len(frames), len(ref["zones"]) - 1, "replay OK")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
