"""Measure the last iteration of each Chaos substep and the frame emitted by the editor."""
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from measure import band, measure, read
from samples import strain


def metrics(x, cfg, tri, uv):
    p = strain(x, tri, uv)[0]
    assert np.isfinite(p).all()
    excess = np.maximum(p - (1+cfg['cap']), 0)
    # The samples in this series all have equal pattern area per triangle.
    areas = np.abs(np.linalg.det(uv[:, 1:] - uv[:, :1]))
    np.testing.assert_allclose(areas, areas[0], rtol=1e-6)
    out = dict(peak_pct=100*(p.max(axis=1)-1), excess_pp=100*excess.mean(axis=1),
               area_pct=100*(excess > 0).mean(axis=1))
    if cfg['ring']:
        out['gap_mm'], out['circ_pct'] = band(x, cfg['columns'], cfg['ring'])
    if cfg['grip']:
        free = tri.min(axis=1) >= cfg['columns']
        out['free_pct'] = 100*(p[:, free].max(axis=1)-1)
    return out


def analyze(item):
    file, repeat = item
    cfg, x0, tri, uv, drive, _, _, times, states = read(file, repeat)
    sub, n = cfg['sub'], len(x0)
    stages = np.fromfile(str(file)+f'.{repeat}.stages', '<f4').reshape(360*sub, 3, n, 3)
    assert np.isfinite(stages).all()
    np.testing.assert_array_equal(stages[sub-1::sub, 2], states[:, 0])
    if cfg['probe'] == 1:
        np.testing.assert_array_equal(stages[:, 0], stages[:, 1])
    reverse = cfg['probe'] >= 3
    if not cfg['ring']:
        j = 0 if reverse else 1
        np.testing.assert_array_equal(stages[:, j], stages[:, j+1])
    if cfg['grip']:
        # A rigid translation of this ring preserves all fixed-edge lengths.
        cols = cfg['columns']
        fixed = x0[:cols].astype(float)
        edge = np.linalg.norm(fixed - np.roll(fixed, 1, axis=0), axis=1)
        ratio = edge.max()/(30/cols)
        if ratio > 1 + cfg['cap'] and (cfg['probe'] == 2 or cfg['passes']):
            # Keep the failure. Do not summarize surviving frames as a valid fit.
            x = states[:, 1].astype(float)
            xyz = x.reshape(len(x), -1, cols, 3)
            theta = np.arctan2(xyz[..., 1], xyz[..., 0])
            delta = theta-np.roll(theta, 1, axis=2)
            winding = np.rint(np.arctan2(np.sin(delta), np.cos(delta)).sum(axis=2)/(2*np.pi))
            lost = np.flatnonzero((winding != 1).any(axis=1) |
                                  (x[..., 2].min(axis=1) <= -18) | (x[..., 2].max(axis=1) >= 12))
            peak = 100*(strain(x, tri, uv)[0].max()-1)
            return dict(case=file.stem, rep=repeat, mode=cfg['name'].split('_')[-1],
                        status='incompatible_grip', fixed_pct=100*(ratio-1),
                        first_lost=int(lost[0]+1) if lost.size else '', lost_frames=lost.size,
                        max_post_pct=peak, max_radius_mm=10*np.linalg.norm(x[..., :2], axis=2).max())
    row = measure(file, repeat)
    row['status'] = 'recorded'
    if cfg['grip']:
        row['fixed_pct'] = 100*(ratio-1)
    if cfg['name'].startswith('pull_'):
        with file.open('rb') as f:
            f.seek(60+12*n+36*len(tri)+4*n)
            weights = np.fromfile(f, '<f4', n)
        np.testing.assert_allclose(weights.sum(), 1.)
        row['impulse_Ns'] = drive[:, 0].astype(float).sum()/60
    row['frame_ms'] = np.median(times.sum(axis=1))
    row['substeps'] = sub
    row['mode'] = cfg['name'].split('_')[-1]
    data = dict(frame=np.arange(len(stages))//sub+1, substep=np.arange(len(stages))%sub+1)
    order = ('contact', 'limited') if reverse else ('limited', 'contact')
    for idx, label in enumerate(('before', *order, 'out')):
        x = stages[:, idx] if idx < 3 else states[:, 1]
        values = metrics(x.astype(float), cfg, tri, uv)
        for key, y in values.items():
            row[f'{label}_{key}'] = y.min() if key == 'gap_mm' else y.max()
            if idx < 3:
                data[f'{label}_{key}'] = y
            else:
                row[f'last_{key}'] = y[-1]
        events = np.flatnonzero(values['area_pct'] > 0)
        row[f'{label}_first'] = events[0]+1 if events.size else ''
        row[f'{label}_over'] = events.size
    for idx, label in enumerate(order, 1):
        delta = stages[:, idx] - stages[:, idx-1]
        data[label+'_shift_mm'] = np.linalg.norm(delta, axis=2).max(axis=1)*10
        row[label+'_shift_mm'] = data[label+'_shift_mm'].max()
    with file.with_suffix(f'.{repeat}.substeps.csv').open('w') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(data)
        for line in zip(*data.values()):
            w.writerow([f'{v:.8g}' for v in line])
    return row


def main(folder):
    jobs = [(file, i) for root in folder for file in sorted(root.glob('*.sample')) for i in range(3)]
    assert jobs
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(analyze, jobs))
    fields = list(dict.fromkeys(k for row in rows for k in row))
    w = csv.DictWriter(sys.stdout, fields, lineterminator='\n')
    w.writeheader()
    for row in rows:
        w.writerow({k: f'{v:.9g}' if isinstance(v, (float, np.floating)) else v for k, v in row.items()})


if __name__ == '__main__':
    main([Path(arg) for arg in sys.argv[1:]])
