"""Summarise local gravity and the measured mean response during each transition."""
import csv
from pathlib import Path
import sys

import numpy as np

from measure import angle, norm, save


def sample(data, keys):
    return np.array([[float(r[k]) for k in keys] for r in data])


def summarize(folder):
    with (folder/'local.csv').open() as f:
        rows = list(csv.DictReader(f))
    with (folder/'directions.csv').open() as f:
        held = {(r['zone'],r['pose']):r for r in csv.DictReader(f)}
    contacts = {}
    for name in ('gravity','zero'):
        with (folder.parent/'contacts'/f'{folder.name}_{name}.csv').open() as f:
            contacts[name] = {int(r['frame']):int(r['new_arm']) for r in csv.DictReader(f)}
    result = []
    for zone in dict.fromkeys(r['zone'] for r in rows):
        part = [r for r in rows if r['zone']==zone]
        assert [int(r['frame']) for r in part] == list(range(531))
        g = sample(part, ('gx','gy','gz'))
        np.testing.assert_allclose(norm(g), 1, rtol=0, atol=1.e-6)
        g /= norm(g)[:, None]
        shift = sample(part, ('dx_mm','dy_mm','dz_mm'))
        along = (shift*g).sum(axis=1)
        across = norm(shift - along[:, None]*g)
        for pose in dict.fromkeys(r['pose'] for r in part):
            indices = [i for i,r in enumerate(part) if r['pose']==pose]
            first, end = indices[0], indices[-1]
            arrival, = [i for i in indices if int(part[i]['arrival'])==0]
            final = shift[end-9:end+1].mean(0)
            control = held[zone,pose]
            np.testing.assert_allclose(final, sample([control],('dx_mm','dy_mm','dz_mm'))[0],
                                       rtol=0, atol=1.1e-6)
            if not first:
                continue
            active = slice(first,arrival+1)
            peak = first+norm(shift[active]).argmax()
            lateral = first+across[active].argmax()
            result.append(dict(body=folder.name, zone=zone, pose=pose, first=first, arrival=arrival,
                               turn_deg=angle(g[first-1],g[arrival]),
                               min_along_mm=along[active].min(), max_along_mm=along[active].max(),
                               across_frame=lateral, max_across_mm=across[lateral],
                               peak_frame=peak, peak_mean_mm=norm(shift[peak]),
                               gx=g[peak,0], gy=g[peak,1], gz=g[peak,2],
                               dx_mm=shift[peak,0], dy_mm=shift[peak,1], dz_mm=shift[peak,2],
                               peak_new_arm_g=contacts['gravity'][peak],
                               peak_new_arm_zero=contacts['zero'][peak],
                               held_mean_mm=norm(final), held_along_mm=final@g[end]))
    assert len(result)==16*6
    return result


if __name__ == '__main__':
    analysis = Path(sys.argv[1])
    dest = analysis/'replay/axes_motion.csv'
    if dest.exists():
        raise FileExistsError(dest)
    save(dest, [r for b in 'BST' for r in summarize(analysis/b)])
