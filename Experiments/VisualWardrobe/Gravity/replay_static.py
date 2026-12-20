"""Apply a cached gravity correction to unseen articulated poses, without per-frame fields."""
import csv
from pathlib import Path
import sys

import numpy as np

from measure import MODELS, Recording, read, rms, save, norm, masks
from check_contacts import inspect


def transport(cache, rig, rotation):
    # Only a rig, rest-space offsets and current rotations are required.
    ids = cache['ids']
    zone = cache['weights'].astype(float) @ (-rotation[cache['reps'], 2, :])
    fields = np.stack([cache['left'], cache['supine'], -cache['stand']], axis=1)
    w = rig['weights'][ids].astype(float)
    w /= w.sum(1, keepdims=True)
    rot = np.einsum('ni,nijk->njk', w, rotation[rig['indices'][ids]])
    def apply(v):
        return (rot@v[:, :, None])[:, :, 0]
    def linear(g):
        return apply(np.einsum('ni,nij->nj', g, fields))
    also = np.stack([cache['right'], cache['prone'], cache['stand']], axis=1)
    # Negative z represents the upright calibration. There is no upside-down sample.
    signed = np.where((zone < 0)[:, :, None], also, fields)
    vertical = np.zeros_like(zone)
    vertical[:, 2] = cache['stand'][:, 2]
    return dict(vertical=vertical, carried=apply(cache['stand']),
                root3=linear(np.broadcast_to(-rotation[0, 2, :], zone.shape)),
                skin3=linear(-rot[:, 2, :]), zone3=linear(zone),
                zone5=apply(np.einsum('ni,nij->nj', np.abs(zone), signed)))


def replay(path, analysis, out):
    b = path.name
    rig = dict(np.load(path/'rig.npz'))
    rec = Recording(path, 'gravity')
    zero = rec.positions(np.load(path/'zero/trajectory.npz'))
    cache = dict(np.load(analysis/b/'basis.npz'))
    ids = cache['ids']
    hit = np.searchsorted(rec.ids, ids)
    np.testing.assert_array_equal(rec.ids[hit], ids)
    measures = dict(all=np.arange(len(ids)), **masks(rig, ids))
    seq = read(path/'sequence.json')['segments']
    rows = []
    core, p, order = [], [], []
    models = {'gravity': [], 'zero': []}
    for mode in MODELS:
        models['skeleton_'+mode] = []
        models['zero_'+mode] = []
    with (analysis/b/'poses.csv').open() as f:
        expected = {(r['pose'], r['zone']):r for r in csv.DictReader(f)}
    for pose in ('bend','quadruped','prone','right'):
        end = seq[pose][2]
        key = rec.ix[end]
        index = slice(end-9, end+1)
        actual = rec.x[index].astype(float).mean(0)*1000
        off = zero[index].astype(float).mean(0)*1000
        target = rec.p[key, rec.ids].astype(float)*1000
        applied = transport(cache, rig, rec.m[end, :, :, :3])
        models['gravity'].append(actual)
        models['zero'].append(off)
        for mode, shift in applied.items():
            if mode == 'zone5' and pose in ('prone','right'):
                # This is a readback of a known calibration, not a prediction.
                np.testing.assert_allclose(shift, actual[hit]-off[hit], atol=1.e-5)
            skeleton, corrected = target.copy(), off.copy()
            skeleton[hit] += shift
            corrected[hit] += shift
            models['skeleton_'+mode].append(skeleton)
            models['zero_'+mode].append(corrected)
            for zone, selected in measures.items():
                k = hit[selected]
                value = rms(corrected[k]-actual[k])
                np.testing.assert_allclose(value, float(expected[pose, zone][mode+'_mm']), atol=1.e-5)
                rows.append(dict(body=b, pose=pose, mode=mode, zone=zone,
                                 raw_rms_mm=rms(actual[k]-target[k]), zero_shape_rms_mm=rms(off[k]-target[k]),
                                 skeleton_plus_map_mm=rms(skeleton[k]-actual[k]),
                                 zero_plus_map_mm=value,
                                 skeleton_plus_map_peak_mm=norm(skeleton[k]-actual[k]).max()))
        order.append(pose)
        p.append(rec.p[key])
        core.append(rec.core[key])
    # Reuse the SF7 surface checker on four static windows. Five auxiliary caps
    # are not part of skin triangles. They are never passed to the predicate.
    scratch = out/b
    scratch.mkdir()
    for f in ('Reserve.npz', 'rig.npz'):
        (scratch/f).symlink_to(path/f)
    np.savez(scratch/'targets.npz', p=p, c=core, index=np.arange(len(order)))
    checks = []
    for mode, positions in models.items():
        mode_path = scratch/mode
        mode_path.mkdir()
        x = np.pad(np.asarray(positions)*.001, ((0,0),(0,5),(0,0)))
        np.savez(mode_path/'trajectory.npz', x=x, ids=rec.ids)
        table = mode_path/'pairs.csv'
        inspect(mode_path, table, analysis/'contacts/pairs.so')
        with table.open() as stream:
            for r in csv.DictReader(stream):
                checks.append(dict(body=b, mode=mode, pose=order[int(r.pop('frame'))], **r))
    return rows, checks


if __name__ == '__main__':
    root, analysis, out = map(Path, sys.argv[1:4])
    out.mkdir()
    result, contacts = [], []
    for b in sys.argv[4:]:
        r, c = replay(root/b, analysis, out)
        result.extend(r)
        contacts.extend(c)
    save(out/'applied.csv', result)
    save(out/'applied_contacts.csv', contacts)
