"""01.1. Compare rest data and release, without fitting a material."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from measure import read
from rest_inputs import prepare
from samples import sample, strain
from solver_audit import check_schedule, read_constraints, vector_length as norm


def distances(x, springs):
    i, j, k, b = (springs[key] for key in ('i', 'j', 'k', 'bary'))
    h = np.where(k < 0, j, k)
    return norm(x[..., i, :] - x[..., h, :] - b[:, None]*(x[..., j, :] - x[..., h, :]))


def pattern_lengths(tri, uv, springs, average_shared=False):
    # Per corner UV also works at the cuff's shared seam.
    points = {}
    incident = {}
    for face, xy in zip(tri, uv):
        for ids in (face, face[:2], face[1:], face[::2]):
            key = tuple(sorted(ids))
            points[key] = dict(zip(face, xy))
            if average_shared and len(key)==2:
                incident.setdefault(key,[]).append(norm(points[key][key[0]]-points[key][key[1]]))
    lengths = []
    for s in springs:
        i, j, k = (s[key] for key in ('i', 'j', 'k'))
        if s['kind'] == 'edge':
            assert k == -1
            p = points[tuple(sorted((i, j)))]
            lengths.append(np.mean(incident[tuple(sorted((i,j)))]) if average_shared else norm(p[i]-p[j]))
        else:
            assert s['kind'] == 'axial' and 0 <= s['bary'] <= 1
            p = points[tuple(sorted((i, j, k)))]
            lengths.append(norm(p[i]-p[k]-s['bary']*(p[j]-p[k])))
    return np.array(lengths)


def aligned(springs, kind):
    selected = springs[springs['kind'] == kind]
    ids = np.sort(np.column_stack([selected[k] for k in ('i', 'j', 'k')]), axis=1)
    order = np.lexsort(ids.T)
    assert len(np.unique(ids, axis=0)) == len(ids)
    return ids[order], selected[order]


def compare(springs, reference):
    result = {}
    for kind in ('edge', 'axial'):
        ids, a = aligned(springs, kind)
        ref_ids, b = aligned(reference, kind)
        np.testing.assert_array_equal(ids, ref_ids)
        result[kind+'_rest_change_mm'] = abs(a['rest_cm']-b['rest_cm']).max()*10
        result[kind+'_mix_change'] = max(abs(a[key+'_mix']-b[key+'_mix']).max()
                                         for key in ('warp', 'weft', 'bias'))
        result[kind+'_k_change'] = abs(a['stiffness']-b['stiffness']).max()
        if kind == 'axial':
            def fraction(s):
                return np.where(s['j'] < s['k'], s['bary'], 1-s['bary'])
            same = a['i'] == b['i']
            delta = abs(fraction(a)[same]-fraction(b)[same])
            result.update(vertex_changed=int((~same).sum()), bary_changed=int((delta > 1e-5).sum()),
                          bary_change=delta.max(initial=0), axial_k_min=a['stiffness'].min(),
                          axial_k_max=a['stiffness'].max())
    return result


def geometry(x, result):
    grid = x.reshape(len(x), 17, 5, 3)
    length = norm(np.diff(grid, axis=1)).sum(axis=1).mean(axis=1)*10
    center = grid.mean(axis=2)
    chord = norm(center[:, -1]-center[:, 0])*10
    tangent = np.diff(center, axis=1)
    tangent /= norm(tangent)[..., None]
    def angle(a, b):
        return np.degrees(np.arccos(np.clip((a*b).sum(axis=-1), -1, 1)))
    turn = angle(tangent[:, 0], tangent[:, -1])
    local = angle(tangent[:, 1:], tangent[:, :-1])
    for frame in (0, 1, 75, 180, 255, 360):
        result[f'length{frame}_mm'] = length[frame]
        result[f'turn{frame}_deg'] = turn[frame]
        result[f'chord{frame}_mm'] = chord[frame]
        result[f'crease{frame}_deg'] = local[frame, 7]
        result[f'largest_turn{frame}_deg'] = local[frame].max()


def analyze(file, rep, reference):
    cfg, x, tri, uv, drive, prep, free_g, times, states = read(file, rep)
    m = cfg['metric']
    prefix = f'{file}.{rep}'
    live, steps, mass, springs, bend = read_constraints(file, rep, m['rest3d'])
    assert live['RestAngleType'] == 1 and live['FlatnessRatio'] == m['flatten']
    check_schedule(steps, cfg)
    np.testing.assert_array_equal(steps['delta_Ns'], 0)
    injected = drive[:, 0].astype(float)/60
    if np.any(injected):
        np.testing.assert_allclose(steps['force_Ns'][[74, 254]], injected[[74, 254]], rtol=1e-5)
    contacts = np.flatnonzero(steps['dynamic_max'])
    start, velocity = np.fromfile(prefix+'.initial', '<f4').reshape(2, len(x), 3)
    target = np.fromfile(str(file)+'.fold', '<f4', offset=4)
    np.testing.assert_array_equal(start, target.reshape(x.shape) if len(target) else x)
    np.testing.assert_array_equal(velocity, 0)
    names = Path(prefix+'.names').read_text().splitlines()
    ops = np.fromfile(prefix+'.ops', '<f4').reshape(len(names), len(x), 3).astype(float)
    assert names[0] == 'pre_input' and np.isfinite(ops).all()
    if not np.any(injected):
        np.testing.assert_array_equal(ops[0], start)
    stages = np.fromfile(prefix+'.stages', '<f4').reshape(360, 4, 3, len(x), 3)
    np.testing.assert_array_equal(stages[:, -1, -1], states[:, 1])
    assert np.isfinite(stages).all()
    x2 = pattern_lengths(tri, uv, springs)
    x3 = distances(x.astype(float), springs)
    rest = springs['rest_cm']
    expected = x3 if m['rest3d'] else x2
    np.testing.assert_allclose(rest, expected, atol=3e-6)
    angles = np.degrees(abs(bend['rest_rad']))
    area = abs(np.linalg.det(uv[:, 1:]-uv[:, :1]))/2
    flat_mass = np.bincount(tri.ravel(), weights=np.repeat(area*.17/30000, 3))
    change = (mass['mass_kg']/flat_mass-1)*100
    path = np.concatenate([start[None], states[:, 1]]).astype(float)
    peak = (strain(path, tri, uv)[0].max(axis=1)-1)*100
    signature = hashlib.sha256()
    for suffix in ('.mass.csv', '.springs.csv', '.bending.csv', '.initial'):
        signature.update(Path(prefix+suffix).read_bytes())
    result = dict(case=file.stem, rep=rep, **m, force_N=drive[:, 0].max(),
                  impulse75_Ns=steps['force_Ns'][74], external_residual_Ns=abs(steps['force_Ns']-injected).max(),
                  mass_g=mass['mass_kg'].sum()*1000, free_g=free_g, min_mass_delta_pct=change.min(),
                  max_mass_delta_pct=change.max(), rest_error_mm=abs(rest-expected).max()*10,
                  rest_angle_deg=angles.max(), nonzero_angles=int((angles > 1e-4).sum()),
                  first_contact=int(contacts[0]+1) if len(contacts) else 0, contact_frames=len(contacts),
                  peak_pct=peak[1:].max(), last_speed_mm_s=norm(states[-30:, 2]).max()*10,
                  prep_ms=prep, step_ms=np.median(times[:, 0]), p95_ms=np.percentile(times.sum(axis=1), 95),
                  init_sha256=signature.hexdigest(), xyz_sha256=hashlib.sha256(states[:, 1].tobytes()).hexdigest())
    result.update(compare(springs, reference))
    for rule in ('aniso_edge', 'bend', 'aniso_axial'):
        j = names.index(rule)
        result['first_'+rule+'_mm'] = norm(ops[j]-ops[j-1]).max()*10
    residual = (distances(path[[0, 1, 75, 255, 360]], springs)/rest-1)*100
    for kind in ('edge', 'axial'):
        mask = springs['kind'] == kind
        result[kind+'_uv_error_mm'] = abs(rest-x2)[mask].max()*10
        result[kind+'_3d_error_mm'] = abs(rest-x3)[mask].max()*10
        for row, frame in enumerate((0, 1, 75, 255, 360)):
            result[f'{kind}_abs{frame}_pct'] = abs(residual[row, mask]).max()
    for frame in (0, 1, 75, 180, 255, 360):
        result[f'peak{frame}_pct'] = peak[frame]
    if not cfg['ring']:
        geometry(path, result)
    if cfg['probe'] == 5:
        pair = stages[:, :, 1:].reshape(-1, 2, len(x), 3).astype(float)
        pre, post = ((strain(pair, tri, uv)[0].max(axis=-1)-1)*100).T
        for label, values in [('pre', pre), ('post', post)]:
            result[label+'_first_pct'] = values[0]
            result[label+'_last_pct'] = values[-1]
            result[label+'_tail_min_pct'] = values[-120:].min()
            result[label+'_tail_max_pct'] = values[-120:].max()
        result['rebound_tail_pp'] = (pre[-120:]-post[-121:-1]).mean()
        result['corrected_tail_mm'] = norm(pair[-120:, 0]-pair[-120:, 1]).max()*10
    return live, result


def compare_archive(root, prior, pairs):
    count = equal = 0
    worst_mm = 0.
    for new, old in pairs.items():
        left, right = root/(new+'.sample'), prior/(old+'.sample')
        assert left.read_bytes() == right.read_bytes()
        for rep in range(3):
            a, b = read(left, rep)[-1], read(right, rep)[-1]
            count += 1
            equal += int(a.tobytes() == b.tobytes())
            worst_mm = max(worst_mm, float(norm(a[:, 1]-b[:, 1]).max()*10))
    print(f'{prior.name}: identical trajectories {equal}/{count}, max position difference {worst_mm:g} mm')


def summarize(root):
    manifest = dict(engine=json.loads((root/'engine.json').read_text()),
                    project_head=(root/'head').read_text().strip(), sources='sources.sha256',
                    inputs_and_traces='data.sha256', frames=360, sampled_frames=[1, 75, 360], samples={})
    with tempfile.TemporaryDirectory(dir=root) as folder:
        expected = Path(folder)
        prepare(expected, sample)
        assert set(p.name for p in expected.glob('*.sample')) == set(p.name for p in root.glob('*.sample'))
        for file in expected.iterdir():
            assert file.read_bytes() == (root/file.name).read_bytes(), file.name
    refs = {name: read_constraints(root/(name+'.sample'), 0)[3] for name in ('flat', 'flat_corner', 'cuff')}
    results = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        key = 'cuff' if cfg['ring'] else 'flat_corner' if cfg['metric']['corner'] else 'flat'
        trials = [analyze(file, rep, refs[key]) for rep in range(3)]
        assert all(state == trials[0][0] for state, row in trials)
        manifest['samples'][file.stem] = dict(request=cfg, live=trials[0][0], repeats=3,
            initializations=len({row['init_sha256'] for state, row in trials}),
            trajectories=len({row['xyz_sha256'] for state, row in trials}))
        results.extend(row for state, row in trials)
    assert len(results) == 105
    (root/'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False)+'\n')
    with (root/'rest.csv').open('w') as stream:
        fields = list(dict.fromkeys(k for row in results for k in row))
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        for row in results:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v, (np.floating, float)))
            writer.writerow({k: f'{v:.9g}' if isinstance(v, (np.floating, float)) else v for k,v in row.items()})
    print(f'01.1: {len(results)} runs, {360*len(results)} frames')
    for key in ('initializations', 'trajectories'):
        print(key, 'with repeat differences:', [k for k,v in manifest['samples'].items() if v[key] > 1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--pilot', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(args.root)
    if args.audit:
        compare_archive(args.root, args.audit, dict(flat_load='distributed4', cuff='cuff'))
    if args.pilot:
        compare_archive(args.root, args.pilot, {f.stem:f.stem for f in args.pilot.glob('*.sample')})
