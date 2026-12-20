"""Common posture sequence with stationary pelvis and 60 Hz sampling."""
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sf = Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'
sys.path.insert(0, str(sf/'BodyProfiles'))
from poses import clip, rig, targets, schedule, stand
from quadruped import pose, hands

heads = rig['bone_heads_cm']
parents = rig['parents']
labels = rig['labels'].tolist()


def from_local(rot):
    m = np.empty((len(rot), len(heads), 3, 4))
    for i, parent in enumerate(parents):
        if parent < 0:
            m[:, i, :, :3] = rot[:, i]
            center = heads[i]
        else:
            m[:, i, :, :3] = m[:, parent, :, :3] @ rot[:, i]
            center = m[:, parent] @ np.r_[heads[i], 1.]
        m[:, i, :, 3] = center - m[:, i, :, :3] @ heads[i]
    return m


def local(m):
    r = m[:, :, :3]
    result = r.copy()
    result[1:] = r[parents[1:]].swapaxes(1, 2) @ r[1:]
    return result


def transition(a, b, count):
    first, last = local(a), local(b)
    d = Rotation.from_matrix(first.swapaxes(1, 2)@last).as_rotvec()
    u = np.arange(1, count+1)/count
    u = u*u*(3-2*u)
    delta = Rotation.from_rotvec((u[:, None, None]*d).reshape(-1, 3)).as_matrix()
    m = from_local(first@delta.reshape(count, len(heads), 3, 3))
    np.testing.assert_allclose(m[-1], b, atol=1e-8)
    m[-1] = b
    return m


def level():
    rest = rig['vertices_cm']
    knee = np.logical_or.reduce([np.linalg.norm(rest-heads[labels.index('lowerleg01.'+s)], axis=1)<12
                                 for s in ('L','R')])
    def gap(deg):
        v = targets(pose(np.array([100]), deg))[0][0]
        return float(v[hands, 2].min()-v[knee, 2].min())*1000
    low, high = 60., 100.
    assert gap(low)>0 and gap(high)<0
    for _ in range(17):
        mid = .5*(low+high)
        if gap(mid)>0:
            low = mid
        else:
            high = mid
    return pose(np.array([100]), mid)[0], mid, gap(mid)


def roll(deg):
    # Rest +X is anatomical left, -Y is anterior. Roll around the long axis.
    r = Rotation.from_euler('X', 90, degrees=True)*Rotation.from_euler('Z', deg, degrees=True)
    local_pose = local(stand[0])
    local_pose[0] = r.as_matrix()
    return from_local(local_pose[None])[0]


def build():
    quad, angle, gap = level()
    print('quadruped', angle, gap, flush=True)
    keys = [('bend', clip('bend')[90], 30, 39), ('quadruped', quad, 50, 42),
            ('prone', roll(0), 48, 42), ('left', roll(-90), 38, 42),
            ('supine', roll(-180), 38, 42), ('right', roll(-270), 38, 42)]
    segments = {'stand':[0, 0, 39]}
    frames = [stand.repeat(40, 0)]
    n = 40
    for name, goal, steps, hold in keys:
        frames.extend([transition(frames[-1][-1], goal, steps), np.repeat(goal[None], hold, axis=0)])
        segments[name] = [n, n+steps-1, n+steps+hold-1]
        n += steps+hold
    m = np.concatenate(frames)
    joint = np.einsum('tnij,nj->tni', m[:, :, :, :3], heads) + m[:, :, :, 3]
    pivot = m[:, parents[1:], :, :3] @ heads[1:, :, None]
    defect = np.max(np.abs(joint[:, 1:] - pivot[..., 0] - m[:, parents[1:]][..., 3]))*10
    assert defect < 1.e-5 and np.ptp(joint[:, 0], axis=0).max() < 1.e-6
    unique, index = np.unique(m, axis=0, return_inverse=True)
    index = index.reshape(-1)
    p, c, coarse = map(np.concatenate, zip(*(targets(unique[i:i+20]) for i in range(0,len(unique),20))))
    tail = schedule(coarse[index])[1]
    np.testing.assert_allclose(p[index[0]], rig['vertices_cm']/100, atol=1.e-7)
    np.savez('targets.npz', p=p, c=c, m=m, index=index, tail=tail)
    summary = dict(segments=segments, angle_deg=angle, hand_knee_gap_mm=gap,
                   pivot_error_mm=defect, frames=len(m), unique=len(unique))
    Path('sequence.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(summary, flush=True)


if __name__ == '__main__':
    build()
