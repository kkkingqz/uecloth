"""Run an entire SF7 sequence with the knee weights and a given torso gain and damping."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "RepeatedMotion"))
from simulate_cycle import Cycle, run

if __name__ == "__main__":
    gain, damping, corrected = map(float, sys.argv[1:])
    assert 1 <= gain <= 11 and 0 <= damping <= 0.12 and corrected in (0, 1)
    trial = Cycle("knees" if corrected else "gated")
    trial.inertia_scale = (gain - 1) / 8
    trial.ratio = damping
    run("strong_dense", trial)
    np.savez_compressed("actual.npz", a=trial.acc_log, ratio=trial.history, mask=trial.masks)
