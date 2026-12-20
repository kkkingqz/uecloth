"""Independently read each stored field, recover both captures, and join paired motion."""
import csv
from pathlib import Path
import sys

import numpy as np

from observations import Recording, masks, norm, phases, rms, save


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def checks(root, out, b):
    rec = Recording(root/b)
    control = np.load(root/b/'passive/trajectory.npz')['x'][:, :len(rec.ids)]
    dst = out/b
    rest = np.load(dst/'rest.npz')
    force = np.load(dst/'drive.npy', mmap_mode='r')
    residual = np.load(dst/'residual.npy', mmap_mode='r')
    np.testing.assert_array_equal(rest['index'], rec.ix)
    np.testing.assert_array_equal(rest['ids'], rec.ids)
    assert force.shape == residual.shape == rec.x.shape
    error = np.zeros(2)
    groups = masks(np.load(root/b/'rig.npz'), rec.ids)
    for i in range(len(rec.x)):
        rotation = rec.m[i, rest['bone'], :, :3]
        p = rec.p[rec.ix[i], rec.ids].astype(float)*1000
        for part in ('gravity', 'zero'):
            p += (rotation @ rest[part][..., None])[..., 0]
        p += residual[i]
        error[0] = max(error[0], norm(p-control[i].astype(float)*1000).max())
        p += force[i]
        error[1] = max(error[1], norm(p-rec.x[i].astype(float)*1000).max())
    assert max(error) < 1e-4 and np.isfinite(error).all()
    print(b, 'passive and reference maxima mm', *error, flush=True)
    result = []
    for row in rows(out/'history.csv'):
        # Source of the two standard-speed clips on S has no matched gain=1 run.
        if row['body'] != b or (b == 'S' and row['comparison'] in
                                ('arms_up_down', 'slow_down_up', 'fast_slow_descent')):
            continue
        i, j = int(row['first']), int(row['second'])
        ids = groups[row['zone']]
        extra = force[j, ids].astype(float)-force[i, ids]
        other = residual[j, ids].astype(float)-residual[i, ids]
        np.testing.assert_allclose(rms(other+extra), float(row['peak_rms_mm']), rtol=0, atol=1e-4)
        result.append(dict(body=b, comparison=row['comparison'], zone=row['zone'], first=i, second=j,
                           pair_rms_mm=rms(other+extra), passive_pair_rms_mm=rms(other),
                           drive_pair_rms_mm=rms(extra), passive_dz_mm=other[:, 2].mean(),
                           drive_dz_mm=extra[:, 2].mean()))
    return result


def contact_summary(folder, b):
    totals = []
    for mode in ('reference', 'passive'):
        table = rows(folder/(b+'_'+mode+'.csv'))
        assert len(table) == phases(b)['stop'][1]+1
        for stage, (lo, hi) in phases(b).items():
            item = dict(body=b, mode=mode, phase=stage, frames=hi-lo+1)
            for field in list(table[0])[1:]:
                data = np.array([int(row[field]) for row in table[lo:hi+1]])
                item[field+'_frames'] = np.count_nonzero(data)
                item[field+'_pairs'] = data.sum()
                item[field+'_max'] = data.max()
            totals.append(item)
    return totals


def main(root, out, contacts):
    pairs, hits = [], []
    for b in 'BST':
        pairs.extend(checks(root, out, b))
        hits.extend(contact_summary(contacts, b))
    save(out/'history_split.csv', pairs)
    save(out/'contacts.csv', hits)
    for name in ('response', 'rest', 'stop', 'checks'):
        save(out/(name+'.csv'), [r for b in 'BST' for r in rows(out/(b+'_'+name+'.csv'))])


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
