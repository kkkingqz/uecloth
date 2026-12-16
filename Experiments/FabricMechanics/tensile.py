"""01.3. Measure load, extension and recovery in both material directions."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from convergence import validate
from measure import read
from samples import sample, strain
from solver_audit import vector_length as norm
from tensile_inputs import prepare, PROFILES


def check_axes(springs, n, axis, profile):
    # An upright grid has vertical edges along the load and horizontal
    # crossbars. Check the live direction, even for equal input coefficients.
    edges = springs[springs['kind'] == 'edge']
    offsets = abs(edges['i']-edges['j'])
    across = 'weft' if axis == 'warp' else 'warp'
    for offset, direction in ((n+1, axis), (1, across), (n, 'bias')):
        rows = edges[offsets == offset]
        assert len(rows)
        np.testing.assert_allclose(rows[direction+'_mix'], 1, atol=1e-6)
        k = PROFILES[profile][('warp', 'weft', 'bias').index(direction)]
        np.testing.assert_allclose(rows['stiffness'], k, rtol=2e-6)


def measure(file, rep):
    cfg, x, tri, uv, drive, _, _, times, states = read(file, rep)
    clock, n, sub = cfg['clock'], cfg['cells'], cfg['sub']
    profile, fast = clock['profile'], cfg['ramp'] == 9
    axis = 'warp' if cfg['angle'] == 0 else 'weft'
    recovery = clock.get('recovery', False)
    live, steps, mass, springs, extra = validate(file, rep, cfg, x, tri, uv, drive, states)
    check_axes(springs, n, axis, profile)
    assert clock['hz'] == 60 and cfg['iterations'] == 4
    impulse = cfg['force']*1.25*(1 if recovery else 2)
    np.testing.assert_allclose(drive[:, 0].astype(float).sum()/60, impulse, atol=1e-8)
    np.testing.assert_allclose(steps['force_Ns'].sum(), impulse, atol=1e-7)
    positions = np.fromfile(f'{file}.{rep}.stages', '<f4').reshape(360, sub, len(x), 3)
    assert np.isfinite(positions).all()
    np.testing.assert_array_equal(positions[:, -1], states[:, 1])
    peaks = []
    for first in range(0, 360, 12):
        principal = strain(positions[first:first+12].astype(float), tri, uv)[0]
        peaks.append((principal.max(axis=-1)-1)*100)
    peaks = np.concatenate(peaks)
    path = states[:, 1].astype(float)
    _, u, v, _ = strain(path, tri, uv)
    along, across = (v, u) if axis == 'warp' else (u, v)
    grid = path.reshape(360, 4*n+1, n+1, 3)
    length = norm(np.diff(grid, axis=1)).sum(axis=1).mean(axis=1)*10
    width = norm(np.diff(grid[:, 2*n], axis=1)).sum(axis=1)*10
    extension = (length/240-1)*100
    transverse = (width/60-1)*100
    # Project the end edge onto the load direction. Its displacement can
    # differ from the increase in material length if the strip bows.
    end = (x[-n-1:, 2]-grid[:, -1, :, 2]).mean(axis=1)*10
    speed = norm(states[:, 2]).max(axis=-1)*10
    contacts = np.flatnonzero(steps['dynamic_max'])
    full, released = (27, 102) if fast else (45, 120)
    hold = slice(63, 75)  # identical physical time for both ramps
    np.testing.assert_allclose(drive[hold, 0], cfg['force'])
    np.testing.assert_equal(drive[released-1:180, 0], 0)
    # Half-force times are midpoints between two frames in either ramp.
    loading = extension[21:23].mean()
    unloading = extension[96:98].mean()
    for index in (21, 96):
        np.testing.assert_allclose(drive[index:index+2, 0].mean(), cfg['force']/2)
    frame_ms = times.sum(axis=1)
    result = dict(case=file.stem, rep=rep, profile=profile, axis=axis, peak_mN=cfg['force']*1000,
                  ramp_ms=1000*cfg['ramp']/60, cycles=1 if recovery else 2, pitch_mm=60/n, sub=sub,
                  warp=cfg['warp'], weft=cfg.get('weft',100), bias=cfg.get('bias',40),
                  mass_g=mass['mass_kg'].sum()*1000, impulse_Ns=steps['force_Ns'].sum(),
                  max_extra_Ns=abs(extra).max(), hold_pct=extension[hold].mean(),
                  hold_range_pp=np.ptp(extension[hold]), hold_width_pct=transverse[hold].mean(),
                  hold_end_mm=end[hold].mean(), load_half_pct=loading, unload_half_pct=unloading,
                  half_gap_pp=unloading-loading, first_full_pct=extension[full-1],
                  peak_length_pct=extension[:180].max(), peak_width_loss_pct=-transverse[:180].min(),
                  peak_along_pct=(along.max()-1)*100, peak_across_pct=(across.max()-1)*100,
                  frame_peak_pct=peaks[:, -1].max(), sub_peak_pct=peaks.max(),
                  peak_end_mm=end[:180].max(), rest1_pct=extension[released+59],
                  rest1_speed_mm_s=speed[released+59], final_pct=extension[-1],
                  final_local_pct=peaks[-1,-1], final_speed_mm_s=speed[-1],
                  first_contact=int(contacts[0]+1) if len(contacts) else 0, contact_frames=len(contacts),
                  median_ms=np.median(frame_ms), p95_ms=np.percentile(frame_ms,95),
                  first_sha256=hashlib.sha256(positions[:180].tobytes()).hexdigest(),
                  sha256=hashlib.sha256(positions.tobytes()).hexdigest())
    if recovery:
        # Exactly four seconds after the force has first reached zero.
        result.update(rest4_pct=extension[released+239], rest4_speed_mm_s=speed[released+239],
                      rest4_max_mm=norm(path[released+239]-x).max()*10)
    else:
        np.testing.assert_array_equal(drive[:180], drive[180:])
        result.update(hold2_pct=extension[243:255].mean(), peak_length2_pct=extension[180:].max(),
                      cycle_diff_pp=abs(extension[:180]-extension[180:]).max(),
                      rest2_pct=extension[180+released+59])
    curve = np.column_stack((np.arange(1,361)/60, drive[:,0]*1000, extension, transverse, end,
                             (along.max(axis=1)-1)*100, (across.max(axis=1)-1)*100,
                             peaks.max(axis=1), speed))
    np.savetxt(f'{file}.{rep}.curve.csv', curve, delimiter=',', fmt='%.9g', comments='',
               header='s,mN,length_pct,width_pct,end_mm,along_pct,across_pct,sub_peak_pct,speed_mm_s')
    return live, result


def summarize(root):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected, sample)
        assert {p.name for p in expected.glob('*.sample')} == {p.name for p in root.glob('*.sample')}
        for path in expected.iterdir():
            assert path.read_bytes() == (root/path.name).read_bytes(), path.name
    manifest = dict(engine=json.loads((root/'engine.json').read_text()),
                    project_head=(root/'head').read_text().strip(), samples={})
    results = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        trials = [measure(file, rep) for rep in range(cfg['clock']['repeats'])]
        assert all(live == trials[0][0] for live, row in trials)
        results.extend(row for live, row in trials)
        manifest['samples'][file.stem] = dict(request=cfg, live=trials[0][0],
            trajectories=len({row['sha256'] for live,row in trials}))
    cases = {r['case']:r for r in results if r['rep']==0}
    assert len(cases) == 84 and len(results) == 88
    for name, row in cases.items():
        if row['cycles'] == 1:
            assert row['first_sha256'] == cases[name.removesuffix('_rest')]['first_sha256']
        if row['peak_mN'] == 0:
            assert row['sub_peak_pct'] < 1e-5 and row['final_speed_mm_s'] == 0
    fields = list(dict.fromkeys(k for row in results for k in row))
    with (root/'tensile.csv').open('w') as stream:
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        for row in results:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v, (np.floating, float)))
            writer.writerow({k:f'{v:.9g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
    (root/'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False)+'\n')
    print('Cases, runs, frames, substeps:', len(cases),len(results),360*len(results),360*sum(r['sub'] for r in results))
    print('Recovery controls matched:', sum(r['cycles']==1 for r in results))
    print('Contacts:', [r['case'] for r in results if r['contact_frames']])
    print('Distinct repeats:', [k for k,v in manifest['samples'].items() if v['trajectories']>1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(args.root)
