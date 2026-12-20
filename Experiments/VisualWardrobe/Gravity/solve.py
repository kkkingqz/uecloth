"""Single SF7 shell, identical recorded targets, no gain or external contacts."""
from pathlib import Path
import sys

import numpy as np

sf = Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'
sys.path.insert(0, str(sf/'MovingChambers'))
from trial_motion import Moving, run


class Bare(Moving):
    def partition(self, x, t, m):
        self.original = t.copy()
        self.n = len(x)
        self.rest_shell = x
        return x, t, m


trial = Bare('body')
trial.pressure_count = 1
trial.inertia_scale = 0.
assert sys.argv[1] in ('gravity', 'zero')
if sys.argv[1] == 'zero':
    trial.variant = 'zero'
run('strong_dense', trial)
np.save('acceleration.npy', trial.samples)
assert not np.any(trial.samples)
