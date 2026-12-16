"""Replay both mesh and reversal series. All displacements and distances are in mm."""
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from measure import band, measure, read
from samples import strain


def rest_motion(mm):
    # Last 60 frames. Coordinates along the cylinder unwrap rotation at the
    # starting radius of each vertex. Fit independent linear trends per vertex.
    r = np.linalg.norm(mm[..., :2], axis=-1)
    angle = np.unwrap(np.arctan2(mm[..., 1], mm[..., 0]), axis=0)
    arc = (angle - angle[0]) * r[0]
    u = np.stack([r-r[0], arc, mm[..., 2]-mm[0, :, 2]], axis=-1)
    t = (np.arange(len(mm))-(len(mm)-1)*.5)/60
    trend = (t[:, None, None]*u).sum(axis=0) / (t@t)
    residual = u-u.mean(axis=0)-t[:, None, None]*trend
    return dict(z_mm_s=trend[:, 2].mean(), arc_mm_s=trend[:, 1].mean(),
                drift_max_mm_s=np.linalg.norm(trend, axis=-1).max(),
                residual_max_mm=np.linalg.norm(residual, axis=-1).max(),
                residual_rms_mm=np.sqrt((residual**2).sum(axis=-1).mean()),
                span_mm=np.ptp(u, axis=0).max(),
                path_max_mm=np.linalg.norm(np.diff(mm, axis=0), axis=-1).sum(axis=0).max())


def check_motion():
    t = np.arange(60)/60
    x = np.stack([50*np.cos(t/10), 50*np.sin(t/10), -2*t], axis=-1)[:, None]
    d = rest_motion(x)
    np.testing.assert_allclose([d['z_mm_s'], d['arc_mm_s'], d['residual_max_mm']], [-2, 5, 0], atol=1e-10)
    x[:, 0, 2] += .25*np.cos(2*np.pi*(np.arange(60)+.5)/10)
    np.testing.assert_allclose(rest_motion(x)['residual_rms_mm'], .25/np.sqrt(2), atol=1e-10)


def analyze(job):
    file, rep, origin = job
    cfg, x0, tri, uv, drive, _, _, timing, states = read(file, rep)
    n, sub = len(x0), cfg['sub']
    seq = np.fromfile(f'{file}.{rep}.stages', '<f4').reshape(360*sub, 3, n, 3)
    assert np.isfinite(seq).all()
    np.testing.assert_array_equal(seq[sub-1::sub, 2], states[:, 1])
    if cfg['probe'] == 1:  # No length correction before stock contact.
        np.testing.assert_array_equal(seq[:, 0], seq[:, 1])
    if not cfg['ring']:  # Contact has no effect on an isolated flat strip.
        k = 0 if cfg['probe'] >= 3 else 1
        np.testing.assert_array_equal(seq[:, k], seq[:, k+1])
    z = seq[:, 2].astype(float)
    # Same pattern metric as the original frame reader, also between frames.
    peak = (strain(z, tri, uv)[0].max(axis=1)-1)*100
    assert np.isfinite(peak).all()
    row = measure(file, rep)
    np.testing.assert_allclose(row['max_post_pct'], peak[sub-1::sub].max(), atol=1e-8)
    row.update(sub=sub, pitch_mm=np.linalg.norm(uv-np.roll(uv, 1, axis=1), axis=2).min()*10,
               sub_peak_pct=peak.max(), sub_over=(peak > cfg['cap']*100).sum(),
               last60_peak_pct=peak[-60*sub:].max(), frame_ms=np.median(timing.sum(axis=1)))
    if cfg.get('automatic'):
        assert sub == (7 if cfg['ring'] else cfg['cells'])
    if not cfg['ring']:
        # Distance from the pinned edge along the original rectangular pattern.
        row['peak_from_top_mm'] = 10*uv[row['peak_face'], :, 1].mean()
        if origin:
            ref = read(origin/file.name, rep)
            np.testing.assert_array_equal(ref[2], tri)
            np.testing.assert_array_equal(ref[3], uv)
            np.testing.assert_array_equal(ref[4], drive)
            ref_x = ref[-1][:, 1].astype(float)
            row['origin_peak_pct'] = (strain(ref_x, tri, uv)[0].max()-1)*100
            delta = states[:, 1].astype(float)-ref_x-cfg['translation_cm']
            row['origin_diff_mm'] = 10*np.linalg.norm(delta, axis=-1).max()
        return row
    row['sub_gap_mm'] = band(z, cfg['columns'], cfg['ring'])[0].min()
    mm = states[:, 1].astype(float)*10
    row.update(rest_motion(mm[-60:]))
    row.update({'late_'+k: v for k, v in rest_motion(mm[-30:]).items()})
    row['axial_rest_mm'] = mm[-1, :, 2].mean()-mm[-60, :, 2].mean()
    row['first_rest_max_mm'] = rest_motion(mm[120:180])['residual_max_mm']
    if cfg.get('turn'):
        baseline = file.with_name('still_'+file.name.split('_', 1)[1])
        ref = read(baseline, rep)
        np.testing.assert_array_equal(x0, ref[1])
        cols = cfg['columns']
        response = (mm[:, -cols:, 2] - 10*ref[-1][:, 1, -cols:, 2].astype(float)).mean(axis=1)
        target = drive[:, 1].astype(float)*10
        np.testing.assert_allclose((mm[:, :cols, 2]-mm[0, :cols, 2]).mean(axis=1), target, atol=.01)
        row['settled_mm'] = np.abs(response[-30:]).max()
        row['reversal_error_mm'] = max(abs(response[i-1:i+10]-target[i-1:i+10]).max()
                                       for i in (45, 95, 225, 275))
        for frame in (45, 95, 120, 180, 225, 275, 300, 360):
            row[f'response_{frame}_mm'] = response[frame-1]
        row.update(error_max_mm=abs(response-target).max(), edge_speed_mm_s=abs(np.diff(response)).max()*60,
                   cycle_diff_mm=abs(response[:180]-response[180:]).max(),
                   peak_reverse_pct=max(peak[(i-1)*sub:(i+10)*sub].max() for i in (45, 95, 225, 275)))
        np.savetxt(file.with_suffix(f'.{rep}.edge.csv'), np.column_stack([np.arange(1,361), target, response]),
                   fmt=['%d','%.6f','%.8f'], header='frame,target_mm,response_mm', comments='', delimiter=',')
    return row


def main():
    check_motion()
    folder = Path(sys.argv[1])
    origin = Path(sys.argv[2]) if len(sys.argv) == 3 else None
    jobs = [(f, rep, origin) for f in sorted(folder.glob('*.sample')) for rep in range(3)]
    assert jobs
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(analyze, jobs))
    fields = list(dict.fromkeys(k for row in rows for k in row))
    writer = csv.DictWriter(sys.stdout, fields, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f'{v:.9g}' if isinstance(v, (float, np.floating)) else v for k,v in row.items()})


if __name__ == '__main__':
    main()
