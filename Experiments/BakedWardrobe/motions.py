"""Body-only comparison tracks. Rest-world to posed-world matrices, column vectors in cm."""
from pathlib import Path
import csv
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'TissueKinematics'))
from prepare import rotation, smooth, unit

FPS = 60
CLIPS = ('stand', 'walk', 'wide_step', 'bend', 'turn', 'arms_up', 'elbow',
         'leg_out', 'squat', 'sit', 'bend_arms')
X, Y, Z = np.eye(3)


def table(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def track(name):
    end = 240 if name == 'walk' else 60 if name == 'stand' else 180
    t = np.arange(end+1) / FPS
    if name == 'stand':
        return t, t*0, 0
    if name == 'walk':
        return t, smooth(t/.5)*smooth((4-t)/.5), 75
    return t, smooth((t-.25)/.9)*smooth((2.75-t)/.9), 90


def leg_angles(chain, dy, dz):
    """Two links in the sagittal plane. Keep the original lateral distance between joints."""
    thigh, shin = np.diff(chain[:, 1:], axis=0)
    a, b = np.linalg.norm(thigh), np.linalg.norm(shin)
    angle = lambda v: np.arctan2(v[0], -v[1])
    target = (thigh+shin)[:, None]+np.array([dy, dz])
    d = np.linalg.norm(target, axis=0)
    assert np.all((abs(a-b) <= d) & (d <= a+b)), 'unreachable ankle'
    hip = angle(target)-np.arccos((a*a+d*d-b*b)/(2*a*d))
    knee = np.arccos((d*d-a*a-b*b)/(2*a*b))
    return np.rad2deg(hip-angle(thigh)), np.rad2deg(knee-angle(shin)+angle(thigh))


def matrices(name, top, body):
    labels = list(top['labels'])
    heads = body['bone_heads_cm'].astype(float)
    joint = dict(zip(labels, heads))
    t, u, peak = track(name)
    phase = 2*np.pi*t
    m = np.tile(np.eye(4), (len(t), len(heads), 1, 1))
    bend = dict(bend=38, bend_arms=24, squat=32, sit=12).get(name, 0)
    lift = dict(arms_up=113, bend_arms=78).get(name, 0)
    delta = {}
    for label in labels:
        if label.startswith('spine'):
            p = joint[label]
            delta[label] = rotation(X, bend*u/5, p) @ rotation(Z, (9 if name == 'turn' else 0)*u, p)
    distance = joint['upperleg01.L'][2]-joint['foot.L'][2]
    back, down = dict(squat=(.32, .36), sit=(.44, .50), wide_step=(0, .065),
                      walk=(0, .035)).get(name, (0, 0))
    m[:, 0, 1, 3] = back*distance*u
    m[:, 0, 2, 3] = -down*distance*u
    for sign, side in ((1, '.L'), (-1, '.R')):
        shoulder, elbow, wrist = [joint[k+side] for k in ('upperarm01', 'lowerarm01', 'wrist')]
        swing = sign*18*u*np.sin(phase) if name == 'walk' else u*0
        delta['clavicle'+side] = rotation(Y, -sign*.24*lift*u, joint['clavicle'+side])
        delta['upperarm01'+side] = rotation(Y, -sign*.76*lift*u, shoulder) @ rotation(X, swing, shoulder)
        if name == 'elbow' and sign == 1:
            axis = unit(np.cross(elbow-shoulder, wrist-elbow))
            delta['lowerarm01.L'] = rotation(axis, 85*u, elbow)
        hip, knee, ankle = [joint[k+side] for k in ('upperleg01', 'lowerleg01', 'foot')]
        if down:
            y, z = -m[:, 0, 1, 3], -m[:, 0, 2, 3]
            if name == 'walk':
                y -= sign*.18*distance*u*np.sin(phase)
                z += .09*distance*u*np.maximum(0, sign*np.cos(phase))**2
            elif name == 'wide_step':
                y -= sign*.30*distance*u
                if sign == 1:
                    z += .045*distance*4*u*(1-u)
            h, k = leg_angles(np.array([hip, knee, ankle]), y, z)
            delta['upperleg01'+side] = rotation(X, h, hip)
            delta['lowerleg01'+side] = rotation(X, k, knee)
            delta['foot'+side] = rotation(X, -h-k, ankle)
        elif name == 'leg_out' and sign == 1:
            delta['upperleg01.L'] = rotation(Y, -35*u, hip)
    if name == 'wide_step':
        # Shift the pelvis over the two ankles. The rear foot stays on its original spot.
        m[:, 0, 1, 3] -= .30*distance*u
    for i, parent in enumerate(top['parents']):
        if parent >= 0:
            m[:, i] = m[:, parent]
            if labels[i] in delta:
                m[:, i] = m[:, i] @ delta[labels[i]]
    assert np.allclose(m[[0, -1]], np.eye(4))
    m[u == 0] = np.eye(4)
    return t, u, peak, m[:, :, :3]


def skinner(top, rest):
    weights = top['weights'].astype(float)
    weights /= weights.sum(axis=1, keepdims=True)
    row, col = np.nonzero(weights)
    ids = top['indices'][row, col]
    points = np.column_stack([rest[row], np.ones(len(row))])*weights[row, col, None]
    start = np.searchsorted(row, np.arange(len(rest)))

    def apply(frame):
        return np.add.reduceat(np.einsum('nij,nj->ni', frame[ids], points), start, axis=0)
    return apply


def read_body(folder):
    return dict(np.load(folder/'topology.npz')), dict(np.load(folder/'neutral.npz'))


def replay(folder, clip, frame):
    top, body = read_body(folder)
    with np.load(folder/f'{clip}.npz') as f:
        return skinner(top, body['vertices_cm'])(f['transform_cm'][frame])


def camera_track(view, top, body, transforms):
    # Blender convention, in metres. Keep viewing direction fixed as the joint moves.
    world = np.tile(view['world_from_camera_m'], (len(transforms), 1, 1))
    if view['follow']:
        i = top['labels'].tolist().index(view['follow'])
        rest = body['bone_heads_cm'][i].astype(float)
        world[:, :3, 3] += (transforms[:, i] @ np.r_[rest, 1.]-rest)/100
    return world


def check(name, top, body, peak, m):
    heads = body['bone_heads_cm'].astype(float)
    r, tr = m[:, :, :, :3], m[:, :, :, 3]
    assert np.isfinite(m).all() and np.allclose(r.transpose(0, 1, 3, 2) @ r, np.eye(3), atol=1e-6)
    assert np.allclose(np.linalg.det(r), 1.)
    points = np.einsum('tnij,nj->tni', r, heads)+tr
    parents = top['parents'][1:]
    ref = np.einsum('tnij,nj->tni', r[:, parents], heads[1:])+tr[:, parents]
    pivot_mm = np.linalg.norm(ref-points[:, 1:], axis=-1).max()*10
    assert np.allclose(ref, points[:, 1:], atol=1e-5)
    labels = list(top['labels'])
    joint = lambda s: points[:, labels.index(s)]
    left = joint('foot.L')
    hand = joint('wrist.L')
    head = joint('head')
    if name in ('sit', 'squat'):
        for side in ('L', 'R'):
            foot = joint('foot.'+side)
            assert np.allclose(foot, foot[0], atol=1.e-5)
        assert head[peak, 2] < head[0, 2]
    if name in ('walk', 'wide_step'):
        assert left[peak, 1] < left[0, 1]
        if name == 'wide_step':
            assert np.allclose(joint('foot.R'), joint('foot.R')[0])
        else:
            assert left[0, 1] < joint('foot.R')[peak, 1]
        assert np.min(left[:, 2]-left[0, 2]) > -1e-5
    if name == 'leg_out':
        assert left[peak, 0] > left[0, 0] and left[peak, 2] > left[0, 2]
    if name in ('bend', 'bend_arms'):
        assert head[peak, 1] < head[0, 1]
    if name == 'turn':
        assert joint('upperarm01.L')[peak, 1] > joint('upperarm01.R')[peak, 1]
    if name == 'arms_up':
        assert all(joint('wrist.'+s)[peak, 2] > head[peak, 2] for s in 'LR')
    if name == 'elbow':
        length = np.linalg.norm(hand-joint('upperarm01.L'), axis=1)
        assert length[peak] < length[0]
    return pivot_mm


def generate(out):
    rows = []
    for k in 'BST':
        folder = out/k
        top, body = read_body(folder)
        v = body['vertices_cm']
        skin = skinner(top, v)
        for name in CLIPS:
            t, u, peak, m = matrices(name, top, body)
            path = folder / (name+'.npz')
            np.savez_compressed(path, seconds=t, envelope=u, peak=peak, transform_cm=m)
            m = np.load(path)['transform_cm']
            error = check(name, top, body, peak, m)
            lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
            floor = v[:, 2].min()
            for frame, transform in enumerate(m):
                posed = skin(transform)
                if frame in (0, len(t)-1):
                    assert np.allclose(posed, v, atol=1e-10, rtol=0)
                assert np.isfinite(posed).all()
                lo = np.minimum(lo, posed.min(axis=0))
                hi = np.maximum(hi, posed.max(axis=0))
                if name == 'sit' and frame == peak:
                    # A horizontal seat under the pelvis, well behind the shins.
                    back = transform[0, 1, 3]
                    under = (posed[:, 1] > back-12) & (v[:, 2] > body['hips_z']-15)
                    z = posed[under, 2].min()
                    chair = dict(center_cm=[0., float(back), float(z)], width_cm=54, depth_cm=24,
                                 height_above_floor_cm=float(z-floor), frame=frame)
                    (folder/'seat.json').write_text(json.dumps(chair, indent=2)+'\n')
            if name == 'sit':
                for transform in m:
                    posed = skin(transform)
                    inside = (abs(posed[:, 0]) < 27) & (abs(posed[:, 1]-back) < 12)
                    assert np.all(posed[inside, 2] >= z-1.e-9)
            rows.append(dict(body=k, clip=name, frames=len(t), peak=peak, pivot_mm=f'{error:.3g}',
                             min_floor_mm=round(float((lo[2]-floor)*10), 4),
                             max_height_cm=round(float(hi[2]-floor), 3),
                             max_abs_x_cm=round(float(max(-lo[0], hi[0])), 3),
                             min_y_cm=round(float(lo[1]), 3), max_y_cm=round(float(hi[1]), 3)))
        print(k, 'replayed', flush=True)
    table(out/'motion.csv', rows)


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
