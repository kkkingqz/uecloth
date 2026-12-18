"""Per-side shoulder travel measured in the chest frame, plus a smooth support map."""

import os
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "TissueMotion"))
from tracks import ease, rig

root = Path(os.environ["PREV"])


def drive(mat):
    bones = list(rig["labels"])
    heads = rig["bone_heads_cm"] / 100.0

    def joint(name):
        i = bones.index(name)
        return mat[:, i] @ np.r_[heads[i], 0.01]

    pivot = joint("spine02")
    up = mat[:, bones.index("spine02"), :3, 2]
    travel = []
    for side in (".L", ".R"):
        z = ((joint("upperarm01" + side) - pivot) * up).sum(1)
        travel.append(np.maximum(z - z[0] - 1e-8, 0))
    return np.array(travel).T, up


def influence(profile="shaped"):
    x, y, z = rig["vertices_cm"].T * 10
    bones = rig["labels"]
    spine = np.char.startswith(bones, "spine")[rig["indices"]]
    trunk = (spine * rig["weights"]).sum(1)
    front = ease((-y - 20) / 92)
    height = ease((z - 65) / 145) * ease((394 - z) / 145)
    if profile in ("shaped", "ramp"):
        # Decouple the midline and reduce transfer across the waist.
        height = ease((z - 101) / 110) * ease((399 - z) / 123)
        if profile == "ramp":
            t = np.clip((391 - z) / 161, 0, 1)
            height = ease((z - 101) / 110) * (0.75 * t + 0.25 * ease(t))
        front *= 0.32 + 0.68 * ease((abs(x) - 4) / 55)
    elif profile != "initial":
        raise ValueError(profile)
    strength = trunk * front * height * ease((182 - abs(x)) / 65)
    strength[rig["mobility"] == 0] = 0
    left = ease((x + 45) / 90)
    return np.stack([left, 1 - left], axis=1) * strength[:, None]


def targets(mat, shoulder_transfer, profile="shaped"):
    travel, up = drive(mat)
    return (shoulder_transfer * (travel @ influence(profile).T))[:, :, None] * up[:, None, :]


def pulse():
    """Small vertical translation of every bone, acceleration then rest, no joint rotation."""
    from tracks import clip

    t = np.arange(201)
    mat = np.repeat(clip("stand")[:1], len(t), axis=0)
    mat[:, :, 2, 3] += 1.6 * ease((t - 120) / 10)[:, None]
    return mat


if __name__ == "__main__":
    frames = np.load(root / "series.npz")["m"]
    arms = frames[[0, 135, 189, 231, 330]]
    travel, _ = drive(arms)
    np.testing.assert_allclose(travel[2:4], 0.0620087, atol=1e-6)
    np.testing.assert_allclose(travel[[0, 1, 4]], 0, atol=1e-7)
    np.testing.assert_allclose(drive(frames)[0][331:], 0, atol=1e-7)
    np.testing.assert_allclose(drive(pulse())[0], 0, atol=1e-7)
    # Hold the right shoulder fixed to check that the left and right drives are separate.
    right = list(rig["labels"]).index("upperarm01.R")
    arms[:, right] = arms[0, right]
    one_side, _ = drive(arms)
    np.testing.assert_allclose(one_side[:, 0], travel[:, 0])
    np.testing.assert_allclose(one_side[:, 1], 0, atol=1e-7)
    for name in ("shaped", "ramp"):
        field = targets(arms, 1, name)
        assert np.isfinite(field).all() and np.max(field) > 0
        assert not field[:, rig["mobility"] == 0].any()
        assert not targets(arms, 0, name).any()
        np.testing.assert_allclose(targets(arms, 0.5, name), field / 2)
