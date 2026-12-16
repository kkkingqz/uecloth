"""Replay recorded pattern vertices without the editor. Produces descriptive data only."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from samples import strain


def read(file, repeat):
    cfg = json.loads(file.with_suffix('.json').read_text())
    with file.open('rb') as f:
        n, t, b, m, steps, sub, it, passes, reps = np.fromfile(f, '<i4', 9)
        g, cap, *_ = np.fromfile(f, '<f4', 6)
        x0 = np.fromfile(f, '<f4', 3*n).reshape(n, 3)
        tri = np.fromfile(f, '<u4', 3*t).reshape(t, 3)
        uv = np.fromfile(f, '<f4', 6*t).reshape(t, 3, 2).astype(float)
        f.seek((2*n + 3*b + 3*m)*4, 1)
        drive = np.fromfile(f, '<f4', 2*steps).reshape(steps, 2)
        if 'probe' in cfg:
            assert np.fromfile(f, '<i4', 1).tolist() == [cfg['probe']]
        if cfg.get('track'):
            assert len(f.read(12*b*steps)) == 12*b*steps
        assert not f.read(1)
    clock = cfg.get('clock', dict(hz=60, repeats=3))
    assert (steps, reps) == (6*clock['hz'], clock['repeats'])
    assert (sub, it, passes) == (cfg['sub'], cfg['iterations'], cfg['passes'])
    assert abs(cfg['cap'] - cap) < 1e-7
    raw = np.fromfile(str(file)+f'.{repeat}.raw', '<f4')
    assert np.isfinite(raw).all()
    inv = raw[1:n+1]
    frame = raw[1+n:].reshape(steps, 2+9*n)
    x = frame[:, 2:].reshape(steps, 3, n, 3)
    if not passes:
        np.testing.assert_array_equal(x[:, 0], x[:, 1])
    return cfg, x0, tri, uv, drive, raw[0], (1000./inv[inv > 0]).sum(), frame[:, :2], x


def band(x, cols, perimeter):
    # Maximum signed distance to the supporting planes. Negative inside the
    # polygon. Sample vertices and circumferential edge midpoints, not faces.
    rows = x.reshape(len(x), -1, cols, 3)
    xy = rows[..., :2]
    other = np.roll(xy, 1, axis=2)
    delta = np.arctan2(xy[..., 1], xy[..., 0]) - np.arctan2(other[..., 1], other[..., 0])
    winding = np.rint(np.arctan2(np.sin(delta), np.cos(delta)).sum(axis=2)/(2*np.pi))
    assert (winding == 1).all() and x[..., 2].min() > -18 and x[..., 2].max() < 12
    points = np.concatenate([xy, .5*(other+xy)], axis=2)
    theta = np.arctan2(points[..., 1], points[..., 0])
    angle = theta % (2*np.pi/cols) - np.pi/cols
    apothem = perimeter/(2*cols*np.tan(np.pi/cols))
    gap = (np.linalg.norm(points, axis=-1)*np.cos(angle)-apothem)*10
    lengths = np.linalg.norm(rows-np.roll(rows, 1, axis=2), axis=3).sum(axis=2)
    return gap.min(axis=(1, 2)), (lengths.mean(axis=1)/30-1)*100


def measure(file, repeat):
    cfg, x0, tri, uv, drive, prep, mass, times, states = read(file, repeat)
    before, x, vel = states.astype(float).transpose(1, 0, 2, 3)
    cols = cfg['columns']
    cap = cfg['cap']
    areas = abs(np.linalg.det(uv[:, 1:]-uv[:, :1]))/2
    np.testing.assert_allclose(areas.sum(), 180 if cfg['ring'] else 144, rtol=1e-6)
    p, u, v, shear = strain(x, tri, uv)
    pre = strain(before, tri, uv)[0] if cfg['passes'] else p
    assert np.isfinite([p, u, v, shear, pre]).all()
    start = strain(x0.astype(float), tri, uv)[0].max()
    def first(d):
        indices = np.flatnonzero(d.max(axis=1) > 1+cap)
        return int(indices[0]+1) if len(indices) else ''
    def first_face(d):
        f = first(d)
        return int(d[f-1].argmax()) if f else ''
    def peak(d):
        return (d.max(axis=1)-1)*100
    grid = x.reshape(len(x), -1, cols, 3)
    length = np.linalg.norm(np.diff(grid, axis=1), axis=-1).sum(axis=1).mean(axis=1)
    length0 = 6 if cfg['ring'] else 24
    z = (grid[..., 2] - x0.reshape(-1, cols, 3)[None, ..., 2]).mean(axis=2)*10
    change = np.linalg.norm(x-before, axis=-1).max(axis=1)*10
    area = (p > 1+cap) @ (areas/areas.sum())*100
    speed = np.linalg.norm(vel, axis=-1).max(axis=1)*10
    motion = np.linalg.norm(np.diff(x, axis=0, prepend=x0[None]), axis=-1).max(axis=1)*600
    series = dict(force_N=drive[:, 0], grip_mm=drive[:, 1]*10, pre_pct=peak(pre),
                  peak_pct=peak(p), area_pct=area, weft_pct=peak(u), warp_pct=peak(v),
                  mean_excess_pp=np.maximum(p-1-cap, 0) @ (areas/areas.sum())*100,
                  pre_area_pct=(pre > 1+cap) @ (areas/areas.sum())*100, motion_mm_s=motion,
                  shear_deg=abs(shear).max(axis=1), length_pct=(length/length0-1)*100,
                  top_mm=z[:, 0], middle_mm=z[:, z.shape[1]//2], end_mm=z[:, -1],
                  correction_mm=change, speed_mm_s=speed, solve_ms=times[:, 0], extra_ms=times[:, 1])
    info = dict(case=file.stem, rep=repeat, nodes=len(x0), free_mass_g=mass, prep_ms=prep,
                cap_pct=100*cap, start_pct=100*(start-1), first_pre=first(pre), first_post=first(p),
                face_first_pre=first_face(pre), face_first_post=first_face(p),
                rest_motion_mm_s=motion[-30:].max(), frames_over=(area > 0).sum(), max_area_pct=area.max(), max_pre_pct=peak(pre).max(),
                max_post_pct=peak(p).max(), peak_frame=peak(p).argmax()+1,
                peak_face=p.max(axis=0).argmax(), max_weft_pct=peak(u).max(), max_warp_pct=peak(v).max(),
                max_shear_deg=abs(shear).max(), max_correction_mm=change.max(),
                rest_speed_mm_s=speed[-30:].max(), step_ms=np.median(times[:, 0]),
                extra_ms=np.median(times[:, 1]), p95_ms=np.percentile(times.sum(axis=1), 95),
                xyz_sha256=hashlib.sha256(states[:, 1].tobytes()).hexdigest())
    for f in (75, 180, 255, 360):
        for key in ('peak_pct', 'length_pct', 'end_mm'):
            info[f'{key}_{f}'] = series[key][f-1]
    if cfg['ring']:
        gap, circumference = band(x, cols, cfg['ring'])
        gap0, _ = band(before, cols, cfg['ring'])
        series.update(gap_mm=gap, pre_gap_mm=gap0, ring_pct=circumference)
        info.update(min_gap_mm=gap.min(), min_pre_gap_mm=gap0.min(), last_gap_mm=gap[-1],
                    last_ring_pct=circumference[-1])
    with file.with_suffix(f'.{repeat}.csv').open('w') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['frame', *series])
        for i, row in enumerate(zip(*series.values()), 1):
            w.writerow([i, *(f'{v:.8g}' for v in row)])
    return info


def main(folders):
    rows = [measure(file, i) for folder in folders for file in sorted(Path(folder).glob('*.sample'))
            for i in range(3)]
    fields = list(dict.fromkeys(k for row in rows for k in row))
    w = csv.DictWriter(sys.stdout, fields, lineterminator='\n')
    w.writeheader()
    for row in rows:
        w.writerow({k: f'{v:.8g}' if isinstance(v, (float, np.floating)) else v for k, v in row.items()})


if __name__ == '__main__':
    main(sys.argv[1:])
