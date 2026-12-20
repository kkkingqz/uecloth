"""V02.1. Split signed displacements before computing any norms or regional means."""
import sys
from pathlib import Path

import numpy as np

from observations import Recording, masks, norm, phase_at, phases, read, rms, save


def verify(rec, folder, mode):
    a = read(rec.path/'audit.json')
    b = read(folder/'audit.json')
    assert read(folder/'exit.json')['exit'] == 0
    assert a['settings']['solve']['gravityy'] == -9.81
    if mode == 'zero':
        assert b['steps'] == 39
        a['steps'] = 39
        a['settings']['solve']['gravityy'] = 0.
    assert {k: a[k] for k in a if k != 'seconds'} == {k: b[k] for k in b if k != 'seconds'}
    assert (rec.path/'force.vfl').read_text().split() == (folder/'force.vfl').read_text().split()
    np.testing.assert_array_equal(np.load(rec.path/'inertia_factor.npy'), np.load(folder/'inertia_factor.npy'))
    off = np.load(folder/'trajectory.npz')
    for field in ('faces', 'ids', 'mass', 'stiffness', 'mobility'):
        np.testing.assert_array_equal(off[field], rec.data[field])
    np.testing.assert_array_equal(np.load(folder/'acceleration.npy'), np.zeros(b['steps']+1))
    drive = np.load(folder/'drive.npz')
    assert not drive['acc'].any()
    np.testing.assert_array_equal(drive['attrs'][:, :2], np.load(rec.path/'drive.npz')['attrs'][:, :2])
    assert not drive['attrs'][:, 2].any()
    x = rec.positions(off)
    assert len(x) == b['steps']+1
    np.testing.assert_array_equal(x[0], rec.x[0])
    return x


def static(rec, free, zero, masks_by_zone, key, rows):
    # At rest the input is constant and both acceleration settings agree.
    assert not np.ptp(rec.ix[:40]) and not rec.tail[:40].any()
    base = rec.p[rec.ix[0], rec.ids].astype(float)
    rest = (free[:40].astype(float)-base)*1000
    relaxed = (zero.astype(float)-base)*1000
    down = rest-relaxed
    for zone, ids in masks_by_zone.items():
        window = down[30:40, ids]
        z = -window[:, :, 2].mean(1)
        rows.append(dict(body=key, zone=zone, points=len(ids),
                         down39_mm=-rest[39, ids, 2].mean(), zero39_mm=-relaxed[39, ids, 2].mean(),
                         gravity_down_mm=z.mean(), min_down_mm=z.min(), max_down_mm=z.max(),
                         gravity_rms_mm=rms(window.mean(0)),
                         zero_rms_mm=rms(relaxed[30:40, ids].mean(0)),
                         rest_step_rms_mm=rms(np.diff(rest[30:40, ids], axis=0)).max(),
                         stand_to_end_rms_mm=rms(rest[30:40, ids].mean(0)-rest[39, ids])))
    return relaxed[30:40].mean(0), down[30:40].mean(0)


def sample(field, ids):
    x = field[ids]
    return [*x.mean(0), rms(x), norm(x).max()]


def stop_metrics(body, rec, free, baseline, groups):
    # Last 71 inputs are fixed. The last ten positions only estimate the final shape.
    n = len(rec.ix)
    k = n-71
    assert not np.ptp(rec.ix[k:]) and not rec.tail[k:k+7].any() and rec.tail[k+7:].all()
    t = rec.p[rec.ix[k], rec.ids].astype(float)
    rows = []
    for mode, x in [('reference', rec.x), ('passive', free)]:
        y = (x[k:].astype(float)-t)*1000
        for zone, ids in groups.items():
            data = y[:, ids]
            final = data[-10:].mean(0)
            recoil = rms(data-final)
            speed = rms(np.diff(data, axis=0))*60
            peak = int(recoil.argmax())
            rows.append(dict(body=body, zone=zone, mode=mode, start=k, peak_after=peak,
                             peak_rms_mm=recoil[peak], peak_step_mm_s=speed.max(),
                             last9_peak_step_mm_s=speed[-9:].max(),
                             final_minus_rest_rms_mm=rms(final-baseline[ids]),
                             **{f'after_{i}_mm': recoil[i] for i in (0, 1, 3, 6, 7, 15, 30, 60, 70)}))
    return rows


def extract(root, out, body):
    folder = root/body
    rec = Recording(folder)
    rig = np.load(folder/'rig.npz')
    free = verify(rec, folder/'passive', 'passive')
    zero = verify(rec, folder/'zero', 'zero')
    groups = masks(rig, rec.ids)
    n = len(free)
    acc = np.load(rec.path/'drive.npz')['acc']
    assert acc.shape == rec.x.shape and not acc[-71:].any()
    inp = np.flatnonzero(acc.any((1, 2)))
    first = int(inp[0])
    actual = np.load(rec.path/('peak_accel.npy' if body == 'S' else 'acceleration.npy'))
    assert len(actual) == n and not actual[:first].any() and not actual[-70:].any()
    before = norm((rec.x[:first]-free[:first])*1000).max()
    # A replay of the same input before the first forced step is a noise check.
    rows = []
    offset, gravity = static(rec, free, zero, groups, body, rows)
    save(out/(body+'_rest.csv'), rows)
    bone = rig['indices'][rec.ids, rig['weights'][rec.ids].argmax(1)]
    rot = rec.m[:, :, :, :3]
    np.testing.assert_allclose(rot[0], np.broadcast_to(np.eye(3), rot[0].shape), atol=1e-12)
    np.testing.assert_allclose(rot @ rot.swapaxes(-1, -2), np.broadcast_to(np.eye(3), rot.shape), atol=1e-10)
    # Local analysis cache. Keep the exact source target IDs and rest basis for reconstruction.
    dst = out/body
    dst.mkdir(exist_ok=True)
    np.savez(dst/'rest.npz', ids=rec.ids, bone=bone, index=rec.ix, zero=offset, gravity=gravity)
    buffers = {k: np.lib.format.open_memmap(dst/(k+'.npy'), mode='w+', dtype='f', shape=rec.x.shape)
               for k in ('drive', 'residual')}
    frames = []
    max_error = 0.
    for i in range(n):
        target = rec.p[rec.ix[i], rec.ids].astype(float)*1000
        basis = rot[i, bone]
        base = np.einsum('nij,nj->ni', basis, offset+gravity)
        total = rec.x[i].astype(float)*1000-target
        driven = (rec.x[i].astype(float)-free[i])*1000
        residual = free[i].astype(float)*1000-target-base
        buffers['drive'][i] = driven
        buffers['residual'][i] = residual
        error = norm(total-base-buffers['drive'][i]-buffers['residual'][i]).max()
        max_error = max(max_error, error)
        for zone, ids in groups.items():
            row = dict(body=body, zone=zone, phase=phase_at(body, i), frame=i, tail=int(rec.tail[i]),
                       input_m_s2=rms(acc[i, ids]), measured_max_m_s2=actual[i])
            for name, field in [('total', total), ('drive', driven), ('residual', residual),
                                ('moving', total-base)]:
                row.update({name+'_'+key+'_mm': v for key, v in
                            zip(['x', 'y', 'z', 'rms', 'peak'], sample(field, ids))})
            frames.append(row)
    assert max_error < 1.e-4
    save(dst/'regional.csv', frames)
    save(out/(body+'_stop.csv'), stop_metrics(body, rec, free, base, groups))
    save(out/(body+'_checks.csv'), [dict(body=body, frames=n, first_input=first, last_input=inp[-1],
         pre_input_max_mm=before, cache_max_mm=f'{max_error:.4g}', measured_max_m_s2=actual.max(),
         moving_particles=np.count_nonzero(rec.data['mobility']),
         controls_s=sum(read(folder/k/'exit.json')['elapsed_s'] for k in ('passive', 'zero')))])
    summary = []
    for phase, (lo, hi) in phases(body).items():
        for zone in groups:
            selected = [r for r in frames if r['zone'] == zone and lo <= r['frame'] <= hi]
            assert len(selected) == hi-lo+1
            peak = max(selected, key=lambda r: r['moving_rms_mm'])
            row = dict(body=body, phase=phase, zone=zone, frames=len(selected),
                       max_input_m_s2=max(r['input_m_s2'] for r in selected),
                       moving_peak_frame=peak['frame'], moving_rms_mm=peak['moving_rms_mm'],
                       drive_at_peak_mm=peak['drive_rms_mm'], residual_at_peak_mm=peak['residual_rms_mm'])
            for name in ('total', 'drive', 'residual'):
                high = max(selected, key=lambda r: r[name+'_rms_mm'])
                row[name+'_max_rms_mm'] = high[name+'_rms_mm']
                row[name+'_frame'] = high['frame']
                row[name+'_peak_vertex_mm'] = max(r[name+'_peak_mm'] for r in selected)
            summary.append(row)
    save(out/(body+'_response.csv'), summary)
    print(body, 'frames', n, 'input starts', first, 'pre-input', before, 'cache error', max_error, flush=True)


if __name__ == '__main__':
    for b in sys.argv[3:]:
        extract(Path(sys.argv[1]), Path(sys.argv[2]), b)
