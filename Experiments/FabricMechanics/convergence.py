"""01.2. Replay a fixed set of six-second strip runs; no material fitting."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from convergence_inputs import prepare
from measure import read
from rest_metric import distances, pattern_lengths
from samples import sample, strain
from solver_audit import check_schedule, read_constraints, vector_length as norm


def validate(file, rep, cfg, x, tri, uv, drive, states):
    n, sub, it, hz = cfg['cells'], cfg['sub'], cfg['iterations'], cfg['clock']['hz']
    live, steps, masses, springs, bends = read_constraints(file, rep)
    check_schedule(steps, cfg)
    assert live['p.ChaosCloth.Solver.DisableTimeDependentNumIterations'] == 1
    assert live['NumIterations'] == live['MaxNumIterations'] == it and live['NumSubsteps'] == sub
    np.testing.assert_allclose(bends['rest_rad'], 0)
    np.testing.assert_allclose(pattern_lengths(tri, uv, springs), springs['rest_cm'], atol=3e-6)
    np.testing.assert_allclose(distances(x.astype(float), springs), springs['rest_cm'], atol=3e-6)
    width, height = (12, 12) if cfg['probe'] in (6, 7) else (6, 24)
    angle = np.radians(cfg['angle'])
    c, s = abs(np.cos(angle)), abs(np.sin(angle))
    extent = [width*c+height*s, width*s+height*c]
    np.testing.assert_allclose(np.ptp(uv.reshape(-1, 2), axis=0), extent, rtol=2e-7)
    np.testing.assert_allclose(np.ptp(x, axis=0), [width, 0, height])
    np.testing.assert_allclose(np.abs(np.linalg.det(uv[:, 1:]-uv[:, :1])).sum()/2, 144)
    pins = np.flatnonzero(masses['inv_mass'] == 0)
    np.testing.assert_array_equal(pins, np.arange(n+1))
    np.testing.assert_allclose(states[:, 1, pins]-x[pins], 0, atol=1e-6)
    weight_offset = 60 + 4*(4*len(x)+9*len(tri))
    weights = np.fromfile(file, '<f4', len(x), offset=weight_offset)
    expected = np.zeros(len(x))
    expected[-n-1:] = 1/n
    expected[[-n-1, -1]] /= 2
    np.testing.assert_allclose(weights, expected)
    np.testing.assert_array_equal(steps['delta_Ns'], 0)
    # Readback includes native accelerations. Record the residual separately.
    extra = steps['force_Ns']-drive[:, 0].astype(float)/hz
    np.testing.assert_allclose(steps['elapsed'].sum(), 6, rtol=1e-6)
    level = np.flatnonzero(abs(drive[:, 0]) == abs(drive[:, 0]).max())
    np.testing.assert_allclose(steps['force_Ns'][level].mean()*hz, cfg['force'], atol=1e-6)
    return live, steps, masses, springs, extra


def analyze(file, rep):
    cfg, x, tri, uv, drive, prep, free_g, times, states = read(file, rep)
    n, sub, it, clock = cfg['cells'], cfg['sub'], cfg['iterations'], cfg['clock']
    hz = clock['hz']
    live, steps, masses, springs, extra = validate(file, rep, cfg, x, tri, uv, drive, states)
    samples = np.fromfile(f'{file}.{rep}.stages', '<f4').reshape(len(drive), sub, len(x), 3)
    assert np.isfinite(samples).all()
    np.testing.assert_array_equal(samples[:, -1], states[:, 1])
    # Chunk to keep the fine grids bounded. Measure even between rendered frames.
    chunks = []
    for offset in range(0, len(samples), 12):
        positions = samples[offset:offset+12].astype(float)
        chunks.append((strain(positions, tri, uv)[0]-1)*100)
    values = np.concatenate(chunks)
    end = values[:, -1]
    peak = end.max(axis=1)
    grid = states[:, 1].astype(float).reshape(len(states), 4*n+1, n+1, 3)
    length = (norm(np.diff(grid, axis=1)).sum(axis=1).mean(axis=1)/24-1)*100
    speed = norm(states[:, 2]).max(axis=1)*10
    time = np.arange(1, len(states)+1)/hz
    # Last full drive interval on the plateau. At 30 Hz the boundary
    # falls halfway through the next interval, which already unloads.
    last = (5*clock['drive_hz']//4)*(hz//clock['drive_hz'])
    flat = (np.arange(len(time)) >= last-hz//5) & (np.arange(len(time)) < last)
    repeat = np.roll(flat, 3*hz)
    np.testing.assert_allclose(drive[flat | repeat, 0], cfg['force'])
    assert flat.sum() == repeat.sum() == hz//5
    i, j, k = np.unravel_index(values.argmax(), values.shape)
    centers = uv.mean(axis=1)*10
    spring_error = abs(distances(grid[flat].reshape(flat.sum(), -1, 3), springs)/springs['rest_cm']-1)*100
    contacts = np.flatnonzero(steps['dynamic_max'])
    frame_ms = times.sum(axis=1)
    actual_ms = 1000*steps['dt_min'][0]
    result = dict(case=file.stem, rep=rep, cells=n, pitch_mm=60/n, hz=hz, drive_hz=clock['drive_hz'],
                  sub=sub, iterations=it, sub_ms=actual_ms, nodes=len(x), faces=len(tri),
                  mass_g=masses['mass_kg'].sum()*1000, free_g=free_g, min_nodes=(masses['mass_kg']<=1e-6).sum(),
                  force_N=drive[:, 0].max(), multiplier=cfg['multiplier'], impulse_Ns=steps['force_Ns'].sum(),
                  target_Ns=drive[:, 0].astype(float).sum()/hz, max_extra_Ns=abs(extra).max(),
                  frame_peak_pct=peak.max(), sub_peak_pct=values[i, j, k], peak_s=(i+(j+1)/sub)/hz,
                  peak_u_mm=centers[k, 0], peak_v_mm=centers[k, 1], max_length_pct=length.max(),
                  hold_length_pct=length[flat].mean(), hold_range_pp=np.ptp(length[flat]),
                  hold_peak_pct=peak[flat].mean(), hold_peak_range_pp=np.ptp(peak[flat]),
                  hold2_length_pct=length[repeat].mean(), hold2_peak_pct=peak[repeat].mean(),
                  residual1_pct=length[3*hz-1], residual2_pct=length[-1], last_peak_pct=peak[-1],
                  rest_speed_mm_s=speed[-hz//2:].max(), first_contact=int(contacts[0]+1) if len(contacts) else 0,
                  contact_frames=len(contacts), prep_ms=prep, median_ms=np.median(frame_ms),
                  p95_ms=np.percentile(frame_ms, 95), us_per_substep=np.median(frame_ms)*1000/sub,
                  substeps_sha256=hashlib.sha256(samples.tobytes()).hexdigest())
    for kind in ('edge', 'axial'):
        err = spring_error[:, springs['kind'] == kind]
        result[kind+'_max_pct'] = err.max()
        result[kind+'_rms_pct'] = np.sqrt(np.mean(err**2))
    for band in range(4):
        use = (centers[:, 1] >= 60*band) & (centers[:, 1] < 60*(band+1))
        result[f'quarter{band+1}_pct'] = end[flat][:, use].mean()
    # Keep a per-face map for local inspection, plus the compact band averages.
    np.savez_compressed(f'{file}.{rep}.uv.npz', centers_mm=centers,
                        hold_pct=end[flat].mean(axis=0), max_pct=values.max(axis=(0, 1)))
    curve = np.column_stack((time, drive[:, 0], length, peak, values.max(axis=(1, 2)), speed))
    np.savetxt(f'{file}.{rep}.curve.csv', curve, delimiter=',', fmt='%.9g', comments='',
               header='s,force_N,length_pct,frame_peak_pct,sub_peak_pct,speed_mm_s')
    return live, result


def summarize(root):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected, sample)
        assert sorted(p.name for p in expected.glob('*.sample')) == sorted(p.name for p in root.glob('*.sample'))
        for path in expected.iterdir():
            assert path.read_bytes() == (root/path.name).read_bytes(), path.name
    results = []
    manifest = dict(engine=json.loads((root/'engine.json').read_text()),
                    project_head=(root/'head').read_text().strip(), samples={})
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        runs = [analyze(file, i) for i in range(cfg['clock']['repeats'])]
        assert all(live == runs[0][0] for live, row in runs)
        results.extend(row for live, row in runs)
        manifest['samples'][file.stem] = dict(request=cfg, live=runs[0][0],
            trajectories=len({row['substeps_sha256'] for live, row in runs}))
    assert len(results) == 65 and len(manifest['samples']) == 57
    for rate in (240, 360):
        held = [r for r in results if r['drive_hz'] == 30 and r['hz']*r['sub'] == rate]
        assert len(held) == 3
        print(f'Distinct trajectories at {rate} Hz, shared 30 Hz drive:', len({r['substeps_sha256'] for r in held}))
    print('Contacts:', [(r['case'], r['contact_frames']) for r in results if r['contact_frames']])
    print('Distinct repeats:', [k for k,v in manifest['samples'].items() if v['trajectories'] > 1])
    print('Cases, runs, frames, substeps:', len(manifest['samples']), len(results),
          sum(6*r['hz'] for r in results), sum(6*r['hz']*r['sub'] for r in results))
    with (root/'convergence.csv').open('w') as stream:
        writer = csv.DictWriter(stream, results[0], lineterminator='\n')
        writer.writeheader()
        for row in results:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v, (np.floating, float)))
            writer.writerow({k:f'{v:.9g}' if isinstance(v, (np.floating, float)) else v for k,v in row.items()})
    (root/'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(args.root)
