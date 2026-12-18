"""One pressure chamber. All auxiliary closures remain kinematic."""

import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "MovingChambers"))
from trial_motion import Moving, run


class Free(Moving):
    def __init__(self):
        super().__init__("body")
        self.pressure_count = 1

    def partition(self, x, t, m):
        self.original = t.copy()
        self.n = len(x)
        self.rest_shell = x
        return x, t, m


trial = Free()
run("strong_dense", trial)
np.save("acceleration.npy", trial.samples)
