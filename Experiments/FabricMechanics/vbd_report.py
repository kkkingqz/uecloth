"""Discrete B03 geometry, common-frame mechanics and reaction diagnostics."""
import csv
from pathlib import Path
import subprocess
import sys

import numpy as np

from cloth_exchange import deformation


def save(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def read(path):
    return np.memmap(path, '<f4', 'r').reshape(-1, 50, 24, 3)


def counts(out, path):
    txt = path.with_suffix('.txt')
    with txt.open('w') as f:
        subprocess.run([out/'hits', path], stdout=f, check=True)
    return np.loadtxt(txt, dtype=int)


def local_chart(rest, tri):
    e, f = (rest[tri[:, 1:]]-rest[tri[:, :1]]).transpose(1, 0, 2)
    length = np.linalg.norm(e, axis=1)
    uv = np.zeros((len(tri), 3, 2))
    uv[:, 1, 0] = length
    uv[:, 2, 0] = (e*f).sum(1)/length
    uv[:, 2, 1] = np.linalg.norm(np.cross(e, f), axis=1)/length
    assert np.abs(deformation(rest, tri, uv)[0]).max() < 1e-10
    return uv


def analyze(out, path, data, angles, reference):
    name, rate = path.stem.split('-')
    shared = name.startswith('restart_')
    rigid = 'legacy' not in name
    first, last = (240, 300) if shared else (0, 600)
    frames = np.arange(first, last+1)
    subs = np.full(last-first, 8 if rate == '480' else 4)
    if rate == 'burst':
        subs[240:295] = 8
    index = np.r_[0, subs.cumsum()]
    time = np.interp(np.arange(index[-1]+1), index, frames)/60
    x = read(path)
    assert len(x) == len(time) and np.isfinite(x).all()
    common = x[index]
    np.testing.assert_allclose(common[:, :30], reference[frames, :30], atol=2.e-5, rtol=0)
    if shared:
        np.testing.assert_allclose(x[0], read(out/'main/legacy-240.raw')[960], atol=2.e-5, rtol=0)
    # Compare every interpolated target, including half-steps.
    p = data['body_m']
    for sub in set(subs):
        j = frames[:-1][subs == sub]
        for k in range(1, sub+1):
            actual = x[index[j-first]+k, :29].reshape(len(j), -1, 3)
            np.testing.assert_allclose(actual, (p[j]+(p[j+1]-p[j])*(k/sub))*100, atol=2e-5, rtol=0)
    c = counts(out, path)
    assert len(c) == len(x) and not c[:, 2].any()
    pre, post, _, folds = c[:, :4].T
    new = (pre > 0) & np.r_[True, post[:-1] == 0]
    i = np.flatnonzero(new)
    j = np.flatnonzero(post)
    ct = c[index]
    axis = np.stack([np.sin(angles), angles*0, np.cos(angles)], axis=1)[frames]
    edge = 10*((common[:, 24]-common[:, -1]).mean(1)*axis).sum(1)
    perimeter = np.linalg.norm(common[:, -1]-np.roll(common[:, -1], 1, axis=1), axis=2).sum(1)*10
    tri = data['cloth_tri']
    uv = local_chart(data['rest_m'], tri)
    cloth = common[frames >= 60, 29:].reshape(-1, 504, 3).astype(float)*.01
    peak = 100*deformation(cloth, tri, uv)[0]
    disp = np.linalg.norm(np.diff(x[:, :29], axis=0), axis=-1).max(axis=(1, 2))*10
    label = path.stem if path.parent.name == 'main' else 'repeat_'+path.stem
    trace = np.load(path.with_suffix('.npy'))
    assert trace.shape == (len(x), 16) and np.isfinite(trace).all()
    r = dict(case=label, steps=len(x)-1, frames=len(index), pre_new=len(i),
             pre_first_s=time[i[0]] if len(i) else '', pre_repaired=np.count_nonzero(new & (post == 0)),
             post_steps=len(j), post_first_s=time[j[0]] if len(j) else '',
             post_frames=np.count_nonzero(ct[:, 1]), self_steps=np.count_nonzero(folds),
             fit_frames=np.count_nonzero(ct[frames <= 60, 1]),
             slow_frames=np.count_nonzero(ct[(frames > 60) & (frames <= 210), 1]),
             fast_frames=np.count_nonzero(ct[(frames >= 240) & (frames <= 295), 1]),
             late_frames=np.count_nonzero(ct[frames >= 480, 1]), max_arm_step_mm=disp.max(),
             first_pre_arm_face=c[i[0], 4] if len(i) else '', first_pre_sleeve_face=c[i[0], 5] if len(i) else '',
             first_post_arm_face=c[j[0], 6] if len(j) else '', first_post_sleeve_face=c[j[0], 7] if len(j) else '',
             fast_hem_mm=edge[266-first]-edge[240-first], return_mm=edge[-1]-edge[0 if shared else 60],
             end_perimeter_mm=perimeter[-1], peak_principal_pct=peak.max(),
             fast_peak_principal_pct=peak[frames[frames >= 60] >= 240][:56].max(),
             self_v_max=int(trace[:, 14].max()), self_e_max=int(trace[:, 15].max()))
    force = None
    if rigid:
        assert trace[:, 13].max() > 0 and (trace[:, :3] >= trace[:, 3:6]).all()
        assert (trace[:, 4:6].max(0) > 0).all() == ('vertex' not in name)
        fast = (time >= 4) & (time <= 295/60)
        force = dict(case=label, candidates_peak=int(trace[:, :3].sum(1).max()),
                     vertex_active_peak=int(trace[:, 3].max()), edge_active_peak=int(trace[:, 4].max()),
                     face_active_peak=int(trace[:, 5].max()), peak_contact_velocity_m_s=trace[:, 13].max(),
                     force_peak_N=np.linalg.norm(trace[:, 6:9], axis=1).max(),
                     My_before_Nm=trace[index[240-first], 10] if not shared else '',
                     My_fast_min_Nm=trace[fast, 10].min(), My_fast_max_Nm=trace[fast, 10].max(),
                     My_peak_abs_Nm=abs(trace[:, 10]).max(), valid_geometry=not len(j) and not folds.any())
    print(label, r['pre_new'], r['post_steps'], r['post_frames'], r['self_steps'], round(r['fast_hem_mm'], 3), flush=True)
    return r, force


def report(src, out):
    data = dict(np.load(src/'B03_A_sport.npz'))
    arm = src.parent/'arm'
    angles = np.genfromtxt(arm/'sport-T0.csv', names=True, delimiter=',')['angle']+np.load(arm/'close.npz')['angle']
    reference = read(arm/'sport-T0.f32')
    rows, force = [], []
    for folder in ('main', 'repeat'):
        for path in sorted((out/folder).glob('*.raw')):
            row, f = analyze(out, path, data, angles, reference)
            rows.append(row)
            if f:
                force.append(f)
    save(out/'vbd.csv', rows)
    save(out/'vbd-force.csv', force)
    loads = np.load(out/'main/loads.npy')
    save(out/'vbd-load.csv', [dict(full=i//2, weight_kg=(i%2)*.01, Fz_N=r[8], My_Nm=r[10])
                               for i, r in enumerate(loads)])
    # Independent replay of the CPU archive with the same intersection predicate.
    old = src/'B03_A_sport.raw'
    with (out/'cpu.txt').open('w') as f:
        subprocess.run([out/'hits', old], stdout=f, check=True)
    expected = np.loadtxt(src.parent/'A-sport-Newton-hits.txt', dtype=int)
    np.testing.assert_array_equal(np.loadtxt(out/'cpu.txt', dtype=int)[:, 1:4], expected)
    for path in sorted((out/'repeat').glob('*.raw')):
        d = np.linalg.norm(read(path)-read(out/'main'/path.name), axis=-1)
        print(path.name, 'repeat max mm', 10*d.max())


if __name__ == '__main__':
    report(*map(Path, sys.argv[1:]))
