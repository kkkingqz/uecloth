"""Matched pairs with identical body, pose and inner boundary. No curve fitting."""
import sys
from pathlib import Path

import numpy as np

from observations import Recording, masks, norm, read, rms, save


def compare(b, name, src, other, a, c, groups, rows):
    np.testing.assert_array_equal(src.ids, other.ids)
    for i, j in zip(a, c, strict=True):
        # Numerical symmetry of P0 can produce different deduplication indices.
        np.testing.assert_allclose(src.m[i], other.m[j], rtol=0, atol=1e-10)
        e = max(np.abs(u[src.ix[i]].astype(float)-v[other.ix[j]]).max()*1000
                for u, v in [(src.p, other.p), (src.core, other.core)])
        assert e < 1e-6, (b, name, i, j, e)
        first, second = src.delta(i), other.delta(j)
        for zone, idx in groups.items():
            diff = second[idx]-first[idx]
            rows.append(dict(body=b, comparison=name, first=i, second=j, zone=zone,
                             pose_max_abs_mm=f'{e:.4g}', rms_mm=rms(diff), max_mm=norm(diff).max(),
                             first_z_mm=first[idx, 2].mean(), second_z_mm=second[idx, 2].mean(),
                             dx_mm=diff[:, 0].mean(), dy_mm=diff[:, 1].mean(), dz_mm=diff[:, 2].mean()))


def history(root, out, ue, old):
    pairs = []
    for b in 'BTS':
        rec = Recording(root/b)
        zones = masks(np.load(root/b/'rig.npz'), rec.ids)

        def match(name, a, c, src=rec, other=rec):
            compare(b, name, src, other, a, c, zones, pairs)

        if b != 'S':
            match('arms_up_down', range(40, 94), range(155, 101, -1))
            match('squat_down_up_3', range(164, 181), range(201, 184, -1))
        else:
            for start, end, pause in [(120, 156, 0), (156, 195, 3), (195, 246, 15)]:
                match('squat_down_up_'+str(pause), start+np.arange(1, 18), end-np.arange(1, 18))
            match('same_descent', range(121, 139), range(157, 175))
            match('same_ascent_0_15', range(139, 156), range(229, 246))
            match('turn_out_back', range(262, 291), range(320, 291, -1))
            match('same_turn', range(262, 292), range(337, 367))
            # Same arm poses, different history and time at the top from B and T.
            s = ue/'S/block0'
            arms = Recording(s, 'free')
            k = read(s/'clips.json')['arms_up'][0]
            match('arms_up_down', k+np.arange(16, 70), k+np.arange(164, 110, -1), arms, arms)
            del arms
            s = ue/'S/block1'
            slow = Recording(s, 'free')
            k = read(s/'clips.json')['squat'][0]
            match('slow_down_up', k+np.arange(16, 70), k+np.arange(164, 110, -1), slow, slow)
            match('fast_slow_descent', 120+np.arange(1, 19), k+15+3*np.arange(1, 19), rec, slow)
            del slow
            reference_347(rec, old, zones, out)
        stop = len(rec.ix)-71
        match('fixed_after_turn', [stop]*6, stop+np.array([1, 6, 15, 30, 60, 70]))
        del rec
    save(out/'matched_frames.csv', pairs)
    summary = []
    for body, name, zone in dict.fromkeys((r['body'], r['comparison'], r['zone']) for r in pairs):
        records = [r for r in pairs if (r['body'], r['comparison'], r['zone']) == (body, name, zone)]
        worst = max(records, key=lambda r: r['rms_mm'])
        summary.append(dict(body=body, comparison=name, zone=zone, pairs=len(records),
                            median_rms_mm=np.median([r['rms_mm'] for r in records]),
                            peak_rms_mm=worst['rms_mm'], first=worst['first'], second=worst['second'],
                            first_z_mm=worst['first_z_mm'], second_z_mm=worst['second_z_mm'],
                            peak_vertex_mm=max(r['max_mm'] for r in records)))
    save(out/'history.csv', summary)


def reference_347(rec, old, zones, out):
    t = np.load(old/'targets.npz')
    np.testing.assert_array_equal(rec.m, t['m'])
    np.testing.assert_array_equal(rec.ix, t['index'].reshape(-1))
    np.testing.assert_array_equal(rec.p, t['p'])
    np.testing.assert_array_equal(rec.core, t['c'])
    rows = []
    for mode, path in [('original_raw', old/'main'), ('original_display', old/'display/main'),
                       ('regional_forces', rec.path)]:
        x = rec.positions(np.load(path/'trajectory.npz'))
        for k in [39, 120, 138, 174, 213, 291, 347, 366, 372, 436]:
            d = (x[k].astype(float)-rec.p[rec.ix[k], rec.ids])*1000
            for name, idx in zones.items():
                rows.append(dict(mode=mode, frame=k, zone=name, rms_mm=rms(d[idx]),
                                 peak_mm=norm(d[idx]).max(), world_z_mm=d[idx, 2].mean(),
                                 distance_to_regional_rms_mm=rms((d-rec.delta(k))[idx])))
    save(out/'anchor_347.csv', rows)


if __name__ == '__main__':
    history(*map(Path, sys.argv[1:]))
