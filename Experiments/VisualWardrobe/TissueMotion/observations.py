"""Read bare pressure-shell captures. Positions in metres, diagnostics in mm, 60 Hz."""
import csv
import json
from pathlib import Path

import numpy as np


def save(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v
                        for k, v in row.items()})


def read(path):
    return json.loads(path.read_text())


def norm(x):
    return np.sqrt(np.einsum('...i,...i->...', x, x))


def rms(x):
    return np.sqrt(np.mean(norm(x)**2, axis=-1))


def masks(rig, ids):
    labels = np.array([k.split('.')[0] for k in rig['zones']])
    w = rig['region_weights'][ids]
    return {name: np.flatnonzero(w[:, labels == name].sum(1) > .35)
            for name in dict.fromkeys(labels[1:])}


class Recording:
    def __init__(self, path, source='reference'):
        t = np.load(path/'targets.npz')
        self.m, self.ix, self.tail = t['m'], t['index'].reshape(-1), t['tail']
        self.p, self.core = t['p'], t['c']
        self.path = path/source
        self.data = np.load(self.path/'trajectory.npz')
        self.ids = self.data['ids']
        self.x = self.positions(self.data)
        assert self.p.shape[1:] == (68558, 3) and len(self.ids) == 27069
        assert self.m.shape == (len(self.x), 104, 3, 4)
        assert len(self.ix) == len(self.x) == len(self.tail)
        np.testing.assert_allclose(self.x[0], self.p[self.ix[0], self.ids], rtol=0, atol=1e-7)
        assert read(self.path/'audit.json')['counts']['pressure'] == 1

    def positions(self, data):
        x = data['x']
        assert x.shape[1:] == (27074, 3) and np.isfinite(x).all()
        np.testing.assert_array_equal(self.ids, data['ids'])
        return x[:, :len(self.ids)]

    def delta(self, i):
        return (self.x[i].astype(float)-self.p[self.ix[i], self.ids])*1000


def phases(b):
    if b == 'S':
        return dict(stand=(0, 120), squat=(121, 261), turn=(262, 366), stop=(367, 436))
    return dict(stand=(0, 39), arms=(40, 163), squat=(164, 217), turn=(218, 247), stop=(248, 317))


def phase_at(b, i):
    return next(key for key, (lo, hi) in phases(b).items() if lo <= i <= hi)
