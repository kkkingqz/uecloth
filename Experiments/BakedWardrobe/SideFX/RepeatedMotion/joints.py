"""Local correction for SF7 squat targets. Units mm, transform translations cm."""

import numpy as np

from sequence import rig


def ease(x):
    x = x.clip(0, 1)
    return x * x * (3 - 2 * x)


def knees(points, m):
    # Use the same posterior weighting for Reserve and skin. Keep P0 files intact.
    v = points.copy()
    rest = points[0].astype(float) * 1000
    bones = list(rig["labels"])
    for sign, side in [(1, ".L"), (-1, ".R")]:
        lower = bones.index("lowerleg01" + side)
        upper = bones.index("upperleg02" + side)
        k = rig["bone_heads_cm"][lower] * 10
        _, y, h = (rest - k).T
        ids = np.where((rest[:, 0] * sign > 0) & (abs(h) < 145) & (y > 0))[0]
        w = ease((1 - h[ids] / 110) * 0.5)
        mix = ease(y[ids] / 50) * ease((145 - abs(h[ids])) / 30)
        pos = np.c_[rest[ids], np.ones(len(ids)) * 10]
        for t in np.flatnonzero(np.max(abs(m[:, upper] - m[:, lower]), axis=(1, 2)) > 1e-6):
            dst = (pos @ m[t, upper].T) * (1 - w[:, None]) + (pos @ m[t, lower].T) * w[:, None]
            v[t, ids] += (dst / 1000 - v[t, ids]) * mix[:, None]
    return v


def arm_weights(ids):
    rest = rig["vertices_cm"][ids] * 10
    strength = np.zeros(len(ids))
    for sign, side in [(1, ".L"), (-1, ".R")]:
        elbow = rig["bone_heads_cm"][list(rig["labels"]).index("lowerarm01" + side)] * 10
        wrist = rig["bone_heads_cm"][list(rig["labels"]).index("wrist" + side)] * 10
        axis = (wrist - elbow) / np.linalg.norm(wrist - elbow)
        projection = (rest - elbow) @ axis
        strength += ease((projection + 85) / 65) * (sign * rest[:, 0] > 160)
    bones = rig["labels"][rig["indices"][ids, np.argmax(rig["weights"][ids], axis=1)]]
    strength *= np.char.startswith(bones, "upperarm") | np.char.startswith(bones, "lowerarm")
    return strength


def bake_arms(ids, delta, limit_mm=6.0):
    """Soft limit for the exported residual only. No feedback into the solver."""
    if not np.isfinite(limit_mm) or limit_mm <= 0:
        raise ValueError(limit_mm)
    a = arm_weights(ids)
    scale = 1 / np.sqrt(1 + np.sum(delta**2, axis=2) / limit_mm**2)
    return delta * (1 + a * (scale - 1))[:, :, None]
