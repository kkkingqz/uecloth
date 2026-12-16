"""Frozen frame 75. Separate projection error from conflicts at fixed anchors/contact."""
import csv
import math
import sys
from pathlib import Path

import numpy as np

from measure import band, read, strain


def project_sweep(points, inv, rules, limit):
    """Project principal stretch in float64 with a supplied traversal order."""
    for i, j, k, a, b, c, d in rules:
        u = [x-y for x, y in zip(points[j], points[i])]
        v = [x-y for x, y in zip(points[k], points[i])]
        p = [a*x+b*y for x, y in zip(u, v)]
        q = [c*x+d*y for x, y in zip(u, v)]
        l = sum(x*x for x in p)
        m = sum(y*y for y in q)
        h = sum(x*y for x, y in zip(p, q))
        sigma = math.sqrt(.5*(l+m+math.hypot(l-m, 2*h)))
        if sigma <= limit:
            continue
        angle = .5*math.atan2(2*h, l-m)
        co, si = math.cos(angle), math.sin(angle)
        gj, gk = a*co+c*si, b*co+d*si
        grads = [(i, -gj-gk), (j, gj), (k, gk)]
        denom = sum(inv[idx]*g*g for idx, g in grads)
        if denom:
            delta = [(limit/sigma-1)*(co*x+si*y)/denom for x, y in zip(p, q)]
            for idx, g in grads:
                for axis in range(3):
                    points[idx][axis] += inv[idx]*g*delta[axis]


def replay(file, output):
    cfg, x0, tri, uv, drive, _, _, _, states = read(file, 0)
    n = len(x0)
    weights = np.fromfile(str(file)+'.0.raw', '<f4', count=n, offset=4).astype(float)
    inv = weights.tolist()
    points = states[74, 0].astype(float).tolist()
    coeff = np.linalg.inv(uv[:, 1:]-uv[:, :1])
    rules = [(*face, *ab) for face, ab in zip(tri.tolist(), coeff.reshape(-1, 4).tolist())]
    limit = 1 + cfg['cap']
    for sweep in range(193):
        if sweep in (0, 12, 192):
            x = np.array(points)
            eps = strain(x, tri, uv)[0]
            gap = band(x[None], cfg['columns'], cfg['ring'])[0][0] if cfg['ring'] else ''
            # All facets in each chosen sample have equal rest area.
            output.writerow([file.stem, sweep, 100*(max(eps)-1), 100*np.mean(eps > limit),
                             100*np.maximum(eps-limit, 0).mean(), gap,
                             10*np.linalg.norm(x-states[74, 1], axis=1).max()])
            if sweep == 192:
                break
        project_sweep(points, inv, reversed(rules) if sweep % 2 else rules, limit)


if __name__ == '__main__':
    w = csv.writer(sys.stdout, lineterminator='\n')
    w.writerow(['case', 'passes', 'peak_pct', 'area_pct', 'mean_excess_pp', 'min_gap_mm',
                'distance_from_recorded_post_mm'])
    for folder in sys.argv[1:]:
        for file in sorted(Path(folder).glob('*.sample')):
            if file.stem.split('_')[0] in {'41', '44', '25', '26', '27', '28', '54'}:
                replay(file, w)
