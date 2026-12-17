"""Measure how much a cached, zero-velocity pose changes in Chaos."""
import csv
from pathlib import Path
import sys

import numpy as np

from measure import band, read
from ppf_analysis import clearance, tests
from rest_metric import pattern_lengths
from samples import grid, strain
from solver_audit import numeric, rows, snapshot


def analyze(out, file, rep):
    fixture, mode, source = file.stem.split('_')
    cfg, build, tri, uv, drive, _, _, _, states = read(file, rep)
    prefix = f'{file}.{rep}'
    base = out/'first'/(fixture+'_'+mode+'_uniform.sample')
    assert base.read_bytes() == file.read_bytes()
    for suffix in ('.mass.csv', '.springs.csv', '.bending.csv'):
        assert Path(prefix+suffix).read_bytes() == Path(str(base)+'.0'+suffix).read_bytes()
    config = {r['key']:float(r['value']) for r in rows(Path(prefix+'.config.csv'))}
    assert config['rest3d'] == 0 and config['NumSubsteps'] == 2
    np.testing.assert_allclose([config['self_cm'], config['body_cm'], config['body_friction']], [.2,.2,.3])
    mass = numeric(prefix+'.mass.csv')
    np.testing.assert_allclose(mass['mass_kg'].sum()*1000, 3.06, rtol=1e-5)
    np.testing.assert_array_equal(np.flatnonzero(mass['inv_mass']==0), np.arange(32 if fixture=='held' else 0))
    springs = snapshot(np.genfromtxt(prefix+'.springs.csv', names=True, delimiter=',', dtype=None, encoding='utf8'))
    np.testing.assert_allclose(springs['rest_cm'], pattern_lengths(tri, uv, springs), atol=3e-6)
    steps = numeric(prefix+'.steps.csv')
    for k, v in [('iterations',8), ('substeps',2), ('inside_passes',12 if mode=='reverse' else 0)]:
        np.testing.assert_equal(steps[k], v)
    x0, v0 = np.fromfile(prefix+'.initial','<f4').reshape(2,-1,3)
    np.testing.assert_array_equal(v0, 0)
    np.testing.assert_array_equal(x0.ravel(), np.fromfile(str(file)+'.fold','<f4',offset=4))
    # pre_input is the first predicted position, after external acceleration.
    prediction = np.fromfile(prefix+'.ops','<f4',count=x0.size).reshape(x0.shape)
    delta = prediction-x0
    if fixture == 'held':
        np.testing.assert_array_equal(delta[:32], 0)
        np.testing.assert_array_equal(delta[32:, :2], 0)
        assert -981/120**2 <= delta[32:, 2].min() <= delta[32:, 2].max() < 0
        np.testing.assert_allclose(delta[32:, 2], delta[32, 2], atol=1e-6)
    else:
        np.testing.assert_array_equal(delta, 0)
    st = np.fromfile(prefix+'.stages','<f4').reshape(720,3,len(x0),3)
    np.testing.assert_array_equal(st[1::2,2],states[:,1])
    x = np.concatenate([x0[None], st[:,2]]).astype(float)
    assert np.isfinite(x).all()
    _, circ = band(x, 32, 30)
    # Exact projected edge distance for the finite prism, as in 01.8.3.
    xy = x[:,tri,:2]
    assert (np.sum(xy*xy.mean(axis=2,keepdims=True),axis=-1)>0).all()
    polygon = grid(32,30,.30,.30,.30,.12)[0][:32]
    gap = clearance(out/'gap.so',x*.01,tri,polygon)
    principal = (strain(x,tri,uv)[0].max(axis=1)-1)*100
    moved = np.linalg.norm(x-x0,axis=2)*10
    edge_z = 10*(x[:,-32:,2]-x0[-32:,2]).mean(1)
    peak = principal[1:].argmax()+1
    return dict(case=file.stem, rep=rep, source=source, mode=mode, fixture=fixture,
                start_gap_mm=gap[0], first_gap_mm=gap[2], min_gap_mm=gap[1:].min(), end_gap_mm=gap[-1],
                start_pct=principal[0], first_pct=principal[2], peak_pct=principal[peak], peak_step=peak,
                over10_steps=np.count_nonzero(principal[1:]>10), end_pct=principal[-1],
                first_step_max_mm=moved[1].max(), first_frame_max_mm=moved[2].max(),
                first_frame_rms_mm=np.sqrt((moved[2]**2).mean()), peak_move_mm=moved.max(),
                end_move_mm=moved[-1].max(), end_edge_z_mm=edge_z[-1],
                start_perimeter_mm=300+3*circ[0], end_perimeter_mm=300+3*circ[-1])


def report(out):
    tests(out)
    files = sorted(out.glob('*/*.sample'))
    assert len(files)==16
    with (out/'handoff.csv').open('w') as f:
        for i, file in enumerate(files):
            for rep in range(3):
                row = analyze(out, file, rep)
                if not i and not rep:
                    w = csv.DictWriter(f, list(row), lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                if not rep:
                    print(file.stem, *(round(row[k],4) for k in ('first_frame_max_mm','min_gap_mm','peak_pct','end_move_mm')), flush=True)


if __name__ == '__main__':
    report(Path(sys.argv[1]))
