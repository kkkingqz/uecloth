"""Use the original SF7 target motion with an extra coupling of soft pins to each shoulder."""

import sys

import numpy as np
from control import pulse, root, targets
from simulate import Motion, run, yup


class Lift(Motion):
    def __init__(self, amount, profile):
        self.variant = "follow"
        self.blend = 0.98
        data = np.load(root / "series.npz")
        if profile in ("pulse", "damping"):
            self.blend = amount if profile == "pulse" else 0.0
            self.pin_damping = amount if profile == "damping" else 0.2
            self.mat = pulse()
            self.steps = len(self.mat) - 1
            shift = self.mat[:, 0, :, 3][:, None, :] / 100.0
            self.core = yup(data["c"][:1] + shift)
            self.p = (data["p"][:1] + shift).astype("f")
            return
        self.steps = 330
        self.mat = data["m"][:331]
        self.core = yup(data["c"][:331])
        self.p = data["p"][:331].copy()
        self.p += targets(self.mat, amount, profile)


if __name__ == "__main__":
    run("strong_dense", Lift(float(sys.argv[1]), sys.argv[2]))
