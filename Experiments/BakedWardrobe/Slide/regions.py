"""Localize P1 stretch violations and the hem rise in the UE peak poses."""
import sys
from pathlib import Path
import numpy as np
from model import Model, table


def regions(p, a, out):
    rows = []
    for k in 'BST':
        m = Model(p, a, k)
        g = m.g
        x, y, z = g.form[g.tri].mean(axis=1).T
        # Fixed cutting coordinates, independent of the posed shirt.
        groups = np.select([z < 35, abs(x) >= 14, z >= 50, y < -5],
                           ['lower', 'lateral', 'upper', 'front'], default='back')
        hem = g.form[m.hem]
        center = abs(hem[:, 0]) < 6
        with np.load(out/'turn'/k/'samples.npz') as samples:
            for clip, bend, lift in [('arms_up', 0, 113), ('bend_arms', 24, 78)]:
                up = m.directions(m.pose(bend, lift))[1]
                cloth = samples[clip+'_90'][len(m.rest):].astype(float).reshape(4,-1,3)
                for method, shirt in [('local42', cloth[1]), ('grid', cloth[3])]:
                    rise = (shirt[m.hem]-cloth[0,m.hem]) @ up * 10
                    bad = (g.stretch(shirt) > g.scale).any(axis=1)
                    counts = {name: int((bad & (groups == name)).sum())
                              for name in ('lower','lateral','upper','front','back')}
                    assert sum(counts.values()) == bad.sum()
                    rows.append(dict(body=k, clip=clip, method=method,
                                     front_mm=round(np.median(rise[center & (hem[:,1] < -5)]),2),
                                     back_mm=round(np.median(rise[center & (hem[:,1] >= -5)]),2),
                                     over=int(bad.sum()), **counts))
    table(out/'summary'/'regions.csv', rows)


if __name__ == '__main__':
    regions(*map(Path, sys.argv[1:]))
