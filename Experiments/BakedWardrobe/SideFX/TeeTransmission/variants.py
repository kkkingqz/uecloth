"""Diagnostic perturbations of the collision mesh. No change to the tee or its initial placement."""

import numpy as np


def ramp(x, lo, hi):
    u = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def offset(body, mode):
    # Reference coordinates in metres. Negative Y is anterior in the P1 data.
    x, y, z = body[0].T
    displacement = np.linalg.norm(body[90] - body[0], axis=1)
    mask = ramp(z, -0.04, 0.035) * (1 - ramp(z, 0.315, 0.395)) * (1 - ramp(displacement, 0.012, 0.13))
    upper = ramp(z, 0.187, 0.227)
    front = 1 - ramp(y, -0.105, -0.045)
    zone = {
        "torso": 1.0,
        "upper": upper,
        "lower": 1 - upper,
        "front": upper * front,
        "sides": upper * (1 - front),
        "refS": 0.0,
        "refB": 0.0,
        "stiff": 0.0,
    }[mode]
    return -0.20 * (mask * zone)[:, None] * np.column_stack((x, y + 0.050, 0 * z))
