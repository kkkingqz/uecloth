"""Body-space gravity fields from pressure shells. All vector lengths in mm."""
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import Recording, masks, norm, read, rms, save


DOWN = np.array([0., 0., -1.])
DIRECTIONS = {'left': [1,0,0], 'supine': [0,1,0], 'stand': [0,0,-1],
              'right': [-1,0,0], 'prone': [0,-1,0]}
MODELS = ('carried', 'vertical', 'root3', 'zone3', 'zone5', 'skin3')


def validate(path, rec, old):
    controls = []
    errors = {}
    for name, g, ref in [('gravity', -9.81, 'passive'), ('zero', 0., 'zero')]:
        run = path/name
        audit = read(run/'audit.json')
        assert read(run/'exit.json')['exit'] == 0 and not audit['warnings']
        assert audit['steps']+1 == len(rec.m) and audit['counts']['pressure'] == 1
        audit.pop('seconds')
        assert audit['settings']['solve'].pop('gravityy') == g
        controls.append(audit)
        assert not np.load(run/'acceleration.npy').any()
        assert not np.load(run/'drive.npz')['acc'].any()
        data = np.load(run/'trajectory.npz')
        for k in ('ids','mass','stiffness','mobility','faces'):
            np.testing.assert_array_equal(rec.data[k], data[k])
        x = rec.positions(data)
        assert x.shape == rec.x.shape
        orig = np.load(old/ref/'trajectory.npz')
        np.testing.assert_array_equal(data['ids'], orig['ids'])
        errors[name+'_stand_replay_mm'] = norm(x[:40]-orig['x'][:40, :len(rec.ids)]).max()*1000
    assert controls[0] == controls[1]
    np.testing.assert_array_equal(rec.x[0], x[0])
    return x, errors


def windows(info, rec):
    step = 0
    for posture, (lo, start, end) in info['segments'].items():
        assert lo == step and end-start >= 30
        step = end+1
        assert np.ptp(rec.ix[start:step]) == 0
        if lo:
            assert not rec.tail[start:start+7].any() and rec.tail[start+7:step].all()
        if posture in DIRECTIONS:
            expected = np.broadcast_to(rec.m[end, 0, :, :3], (104,3,3))
            np.testing.assert_allclose(rec.m[end, :, :, :3], expected, rtol=0, atol=1.e-10)
            np.testing.assert_allclose(expected[0].T@DOWN, DIRECTIONS[posture], atol=1.e-10)
        yield posture, lo, start, end
    assert step == info['frames'] == len(rec.m)


def anchors(rig, ids):
    # No pose data is used in choosing the representative bone of a side or zone.
    labels = rig['zones'][1:]
    region = rig['region_weights'][ids, 1:].astype(float)
    region /= region.sum(1, keepdims=True)
    indexes = rig['indices'][ids]
    w = rig['weights'][ids].astype(float)
    w /= w.sum(1, keepdims=True)
    skin = csr_matrix((w.ravel(), indexes.ravel(), np.arange(len(ids)+1)*w.shape[1]),
                      shape=(len(ids), len(rig['labels'])))
    rep = np.asarray(skin.T@region).argmax(0)
    return labels, region, skin, rep


def fields(rec, seg, measured):
    result = {}
    for key in DIRECTIONS:
        end = seg[key][2]
        # At these five rigid poses every bone has the same rotation.
        result[key] = measured[end-9:end+1].mean(0) @ rec.m[end, 0, :, :3]
    return result


def predict(d, r, region, skin, reps):
    # r maps rest-world vectors into posed world. Compute the normalised gravity
    # coefficients before linear blend skinning. A morph delta has no translation.
    local = -r[:, 2, :]
    blended = (skin@r.reshape(len(r), 9)).reshape(-1,3,3)
    def rotate(v):
        return np.einsum('nij,nj->ni', blended, v)
    def linear(a):
        return a[..., 0:1]*d['left'] + a[..., 1:2]*d['supine'] - a[..., 2:3]*d['stand']
    def signed(a):
        return (np.maximum(a[..., 0:1], 0)*d['left'] + np.maximum(-a[..., 0:1], 0)*d['right']
                + np.maximum(a[..., 1:2], 0)*d['supine'] + np.maximum(-a[..., 1:2], 0)*d['prone']
                - a[..., 2:3]*d['stand'])
    zone = region@local[reps]
    return dict(carried=rotate(d['stand']), vertical=(-d['stand'][:, 2:3])*DOWN,
                root3=rotate(linear(local[0])), zone3=rotate(linear(zone)),
                zone5=rotate(signed(zone)), skin3=rotate(linear(skin@local)))


def angle(x, y):
    if norm(x) < 1.e-9 or norm(y) < 1.e-9:
        return ''
    return np.rad2deg(np.arccos(np.clip((x@y)/(norm(x)*norm(y)), -1, 1)))


def project(d, basis):
    return {k: rms(y-d) for k, y in basis.items()}


def measure(root, out, prev, b):
    path = root/b
    info = read(path/'sequence.json')
    rig = dict(np.load(path/'rig.npz'))
    rec = Recording(path, 'gravity')
    zero, test = validate(path, rec, prev/b)
    active = np.flatnonzero(rec.data['mobility'][:len(rec.ids)]>0)
    ids = rec.ids[active]
    assert len(ids) == 26767
    labels, region, skin, reps = anchors(rig, ids)
    groups = dict(all=np.arange(len(ids)), **masks(rig, ids))
    sides = {name:np.flatnonzero(rig['region_weights'][ids, i+1]>.35) for i,name in enumerate(labels)}
    actual = rec.x[:, active].astype(float)
    reference = zero[:, active].astype(float)
    delta = (actual-reference)*1000
    segments = info['segments']
    basis = fields(rec, segments, delta)
    np.savez(out/'basis.npz', ids=ids, zones=labels, bones=rig['labels'][reps], reps=reps,
             weights=region.astype('f'), **{key:x.astype('f') for key,x in basis.items()})
    with np.load(out/'basis.npz') as loaded:
        basis = {key:loaded[key].astype(float) for key in DIRECTIONS}
        region = loaded['weights'].astype(float)
        reps = loaded['reps']
    rows, axes, frames, changes, points = [], [], [], [], []
    for pose, lo, start, end in windows(info, rec):
        rot = rec.m[end, :, :, :3]
        pred = predict(basis, rot, region, skin, reps)
        sl = slice(end-9, end+1)
        diff = delta[sl].mean(0)
        # A centred tail measures settling independently of the skeletal target.
        drift = delta[end-4:end+1].mean(0)-delta[end-9:end-4].mean(0)
        passive = (reference[sl].mean(0)-rec.p[rec.ix[end], ids])*1000
        full = passive+diff
        for zone, idx in groups.items():
            mean = diff[idx].mean(0)
            err = project(diff[idx], {key:x[idx] for key,x in pred.items()})
            rows.append(dict(body=b, pose=pose, zone=zone, start=start, end=end, points=len(idx),
                             down_mm=-mean[2], angle_deg=angle(DOWN, mean), observed_rms_mm=rms(diff[idx]),
                             peak_mm=norm(diff[idx]).max(), drift_rms_mm=rms(drift[idx]),
                             zero_rms_mm=rms(passive[idx]), full_rms_mm=rms(full[idx]),
                             **{k+'_mm':v for k,v in err.items()}))
        for j, (name, idx) in enumerate(sides.items()):
            bone = reps[j]
            direction = rot[bone].T@DOWN
            shift = diff[idx].mean(0)@rot[bone]
            axes.append(dict(body=b, pose=pose, zone=name, bone=rig['labels'][bone],
                             gx=direction[0], gy=direction[1], gz=direction[2],
                             dx_mm=shift[0], dy_mm=shift[1], dz_mm=shift[2],
                             along_mm=shift@direction, angle_deg=angle(shift, direction),
                             transverse_mm=norm(shift-(shift@direction)*direction)))
        if pose in DIRECTIONS:
            assert rms(pred['zone5']-diff) < .0001
        for i in range(lo,end+1):
            estimate = pred if i>=start else predict(basis, rec.m[i,:,:,:3], region, skin, reps)
            frame = dict(body=b, pose=pose, frame=i, arrival=i-start, damping=int(rec.tail[i]))
            for zone in ('all', 'chest','abdomen','glute','upperarm','thigh'):
                idx = groups[zone]
                obs = delta[i, idx]
                errors = project(obs, {key:x[idx] for key,x in estimate.items()})
                frames.append(dict(**frame, zone=zone, down_mm=-obs[:, 2].mean(), observed_rms_mm=rms(obs),
                                   **{k+'_mm':v for k,v in errors.items()}))
            for j, name in enumerate(labels):
                r = rec.m[i,reps[j],:,:3]
                g = r.T@DOWN
                v = delta[i,sides[name]].mean(0)@r
                points.append(dict(**frame,zone=name,gx=g[0],gy=g[1],gz=g[2],
                                   dx_mm=v[0],dy_mm=v[1],dz_mm=v[2]))
        if lo:
            for zone in ('all','chest','abdomen','glute','upperarm','thigh'):
                trace = [row for row in frames if row['pose']==pose and row['zone']==zone]
                last = start-lo
                idx = groups[zone]
                settled = rms(delta[start:end+1,idx]-diff[idx])
                moving = trace[:last+1]
                errors = {k+'_mm':np.sqrt(np.mean([r[k+'_mm']**2 for r in moving])) for k in MODELS}
                worst = max(moving, key=lambda row:row['zone3_mm'])
                changes.append(dict(body=b, pose=pose, zone=zone, steps=len(moving),
                                    **errors, zone3_peak_mm=worst['zone3_mm'], worst_frame=worst['frame'],
                                    **{f'tail_{k}_mm':settled[k] for k in (0,6,15,30)}))
    save(out/'poses.csv', rows)
    save(out/'directions.csv', axes)
    save(out/'transitions.csv', changes)
    save(out/'frames.csv', frames)
    save(out/'local.csv', points)
    save(out/'checks.csv', [dict(body=b, frames=len(rec.m), angle_deg=info['angle_deg'],
                                  hand_knee_gap_mm=info['hand_knee_gap_mm'],
                                  joint_mm=f"{info['pivot_error_mm']:.4g}", **test)])
    print(b, test, flush=True)


if __name__ == '__main__':
    measure(*map(Path, sys.argv[1:4]), sys.argv[4])
