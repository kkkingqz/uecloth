"""Hython controls for the exact bare SF7 captures. Keep the damping mask and timing."""
import os
from pathlib import Path
import sys

import numpy as np

sf = Path(__file__).resolve().parents[2] / 'BakedWardrobe/SideFX'
sys.path.insert(0, str(sf / 'MovingChambers'))
from trial_motion import Moving, Dense, amplitude, material, read_preset, run


class Single(Moving):
    # Same cap precision fallback as BodyProfiles/simulate_body.py.
    def partition(self, x, t, m):
        self.original = t.copy()
        self.n = len(x)
        self.rest_shell = x
        return x, t, m


profile, mode = sys.argv[1:]
if profile == 'S':
    # ContactResponse/inertia.py, a single pressure constraint.
    cfg = read_preset(os.environ['SF7_PRESET'])
    trial = Dense(1, 1, 9, cfg['gain'], cfg['tail'], cfg['knee'])
    trial.inertia_weights = amplitude(cfg)
    material(trial, cfg)
else:
    trial = Single('body')
    trial.pressure_count = 1
assert trial.inertia_scale == 1.25
trial.inertia_scale = 0.
if mode == 'zero':
    trial.steps = 39
    trial.variant = 'zero'
else:
    assert mode == 'passive'
run('strong_dense', trial)
np.save('acceleration.npy', trial.samples)
assert not np.any(trial.samples)
