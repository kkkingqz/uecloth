"""Адаптация парного клипа Creator к трём скелетам плотной Anny."""
from pathlib import Path
import sys
import json

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from check_neck import recording


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def rotate(r, v):
    return np.einsum('...ij,...j->...i', r, v)


def align(a, b):
    """Кратчайший поворот между направлениями без дополнительного скручивания."""
    a, b = np.broadcast_arrays(unit(a), unit(b))
    return Rotation.from_quat(np.c_[np.cross(a, b), 1 + (a*b).sum(-1)]).as_matrix()


def frame(x, y):
    x = unit(x)
    z = unit(np.cross(x, y))
    return np.stack([x, np.cross(z, x), z], axis=-1)


def source(path):
    names = (path/'body.bin.txt').read_text().splitlines()
    poses = np.fromfile(path/'body.bin', '<f4').reshape(-1, len(names), 7)
    # UE использует левую систему, Anny смотрит вдоль -Y.
    basis = np.diag([1., -1., 1.])
    pos = poses[:, :, :3] @ basis
    def joint(name):
        return pos[1:, names.index(name)]
    def delta(name):
        q = poses[:, names.index(name), 3:]
        r = Rotation.from_quat(q).as_matrix()
        return basis @ r[1:] @ r[0].T @ basis
    return joint, delta


def influences(vertices, t, weights, labels, catalog, key):
    # Веса одежды на кадре осадки. Порядок частиц сохраняется при смене свойств ткани.
    for uid in sorted(json.loads((catalog/'catalog.json').read_text())):
        if uid[4] != key or uid.endswith('_skin'):
            continue
        pose = recording(catalog, uid)[36]
        if len(vertices) != 68558 or len(pose) <= len(vertices):
            raise ValueError(uid)
        body, cloth = np.split(pose, [len(vertices)])
        d, nearest = cKDTree(body).query(cloth, k=8)
        alpha = 1 / (.002**2 + d*d)
        alpha /= alpha.sum(axis=1, keepdims=True)
        w = np.zeros((len(cloth), len(labels)))
        for j in range(8):
            indices = nearest[:, j]
            np.add.at(w, (np.arange(len(cloth))[:, None], t[indices]), weights[indices]*alpha[:, j, None])
        i, k = np.nonzero(w)
        yield uid, i, k, w[i, k]


def retarget(poses, data, key):
    joint, delta = poses
    labels = list(data['labels'])
    h = dict(zip(labels, data['heads']))
    scale = (h['head'][2] - h['foot.L'][2]) / 136.
    pelvis = joint('pelvis')
    offset = scale * (pelvis - pelvis.mean(0))
    # У Anny стойка шире. Сохраняем опоры и оставляем колену запас для переноса веса.
    offset[:, 2] -= .55 * scale
    r = {'root': delta('pelvis')}
    for i in range(1, 6):
        r[f'spine0{6-i}'] = delta(f'spine_0{i}')
    r['neck01'] = delta('neck_01')
    r['neck03'] = delta('neck_02')
    r['neck02'] = Rotation.from_matrix(.5*(r['neck01'] + r['neck03'])).as_matrix()
    r['head'] = delta('head')
    if 'breast.L' in h:
        # У MakeHuman начало root сдвинуто назад. Переносим вращение таза к центру бёдер.
        arm = (h['upperleg01.L'] + h['upperleg01.R']) / 2 - h['root']
        offset += arm - rotate(r['root'], arm)
    identity = np.broadcast_to(np.eye(3), r['root'].shape)
    # Одна поза на плечо и предплечье с коррекцией разных осей A-поз.
    for side, sign in [('L', 1), ('R', -1)]:
        suffix = '.' + side
        def point(bone):
            return h[bone + suffix]
        def mh(bone):
            return joint(bone + '_' + side.lower())
        def rotation(bone):
            return delta(bone + '_' + side.lower())
        def aim(a, b, ma, mb, bias):
            base = rotation(ma)
            direction = unit(mh(mb) - mh(ma)) + [sign*bias, 0, 0]
            return align(rotate(base, point(b)-point(a)), direction) @ base

        r['clavicle'+suffix] = r['shoulder01'+suffix] = rotation('clavicle')
        # Оставляем кистям место у бёдер более широких фигур.
        spread = dict(B=.14, S=.055, T=.065)[key]
        r['upperarm01'+suffix] = r['upperarm02'+suffix] = aim(
            'upperarm01', 'lowerarm01', 'upperarm', 'lowerarm', spread)
        r['lowerarm01'+suffix] = r['lowerarm02'+suffix] = aim(
            'lowerarm01', 'wrist', 'lowerarm', 'hand', spread)
        palm = frame(mh('middle_01') - mh('hand'), mh('index_01') - mh('pinky_01'))
        bind = frame(point('finger3-1') - point('wrist'), point('finger2-1') - point('finger5-1'))
        wrist = r['wrist'+suffix] = palm @ bind.T
        for i, finger in enumerate(['thumb', 'index', 'middle', 'ring', 'pinky'], 1):
            for k in (1, 2):
                a, b = f'finger{i}-{k}', f'finger{i}-{k+1}'
                v = mh(f'{finger}_0{k+1}') - mh(f'{finger}_0{k}')
                r[a+suffix] = align(rotate(wrist, point(b)-point(a)), v) @ wrist

        hip, knee, foot = map(point, ['upperleg01', 'lowerleg01', 'foot'])
        start = h['root'] + offset + rotate(r['root'], hip-h['root'])
        shaft = foot-start
        length = np.linalg.norm(shaft, axis=1, keepdims=True)
        axis = unit(shaft)
        u, v = np.linalg.norm(knee-hip), np.linalg.norm(foot-knee)
        along = (u*u - v*v + length*length) / (2*length)
        # Двухзвенная IK. Внешний поворот колена следует за направлением в клипе.
        hint = unit(mh('calf') - (mh('thigh')+mh('foot'))/2)
        hint = hint - axis*(hint*axis).sum(1, keepdims=True)
        mid = start + axis*along + unit(hint)*np.sqrt(np.maximum(0, u*u-along*along))
        r['upperleg01'+suffix] = r['upperleg02'+suffix] = align(knee-hip, mid-start)
        r['lowerleg01'+suffix] = r['lowerleg02'+suffix] = align(foot-knee, foot-mid)
        r['foot'+suffix] = identity

    # Смещения и повороты из позы покоя в мировую позу каждой кости.
    mat = np.empty((len(pelvis), len(labels), 3, 4))
    for i, name in enumerate(labels):
        parent = labels[data['parents'][i]]
        if name not in r:
            r[name] = r[parent]
        target = h[name] + offset if i == 0 else rotate(r[parent], h[name]) + mat[:, data['parents'][i], :, 3]
        if name.startswith('foot.'):
            target = h[name]
        mat[:, i, :, :3] = r[name]
        mat[:, i, :, 3] = target - rotate(r[name], h[name])
    mat[:, :, :, 3] *= .01
    return mat


def prepare(out, body, catalog, key, poses):
    rig = np.load(body/key/'bind_cm.npz')
    skin = np.load(body/key/'dense.npz')
    mat = retarget(poses, rig, key)
    labels = list(rig['labels'])
    assert np.isfinite(mat).all() and len(labels) in (104, 163)
    v, indices, weights = skin['vertices_cm']*.01, skin['indices'], skin['weights']
    i, j = np.nonzero(weights)
    # Сжатая таблица весов по вершинам. Та же матрица применяется к одежде и телу.
    def write(w, ids, bones, values):
        count = int(ids.max()) + 1
        size = np.bincount(ids)
        assert size.min() > 0
        np.testing.assert_allclose(np.bincount(ids, values), 1, atol=1e-6)
        np.array([count, len(ids)], '<i4').tofile(w)
        np.r_[0, size.cumsum()].astype('<i4').tofile(w)
        np.rec.fromarrays([bones, values], formats=['<i4','<f4']).tofile(w)

    with (out/f'Idle_{key}.bin').open('wb') as f:
        np.array([0x314c4449, *mat.shape[:2], labels.index('neck01'), labels.index('neck02')], '<i4').tofile(f)
        mat.astype('<f4').tofile(f)
        write(f, i, indices[i, j], weights[i, j])
        for uid, a, b, w in influences(v, indices, weights, labels, catalog, key):
            with (out/f'Idle_{uid}.bin').open('wb') as cloth:
                write(cloth, a, b, w)
    result = {}
    for bone in ['root', 'head', 'wrist.L', 'wrist.R', 'foot.L', 'foot.R']:
        idx = labels.index(bone)
        pos = mat[:, idx] @ np.r_[rig['heads'][idx]*.01, 1]
        result[bone] = dict(span_mm=(np.ptp(pos, 0)*1000).round(3).tolist(),
                            loop_gap_mm=round(float(np.linalg.norm(pos[-1]-pos[0])*1000), 4))
    print(key, result, flush=True)
    return result


if __name__ == '__main__':
    out, body, catalog = map(Path, sys.argv[1:])
    poses = source(out)
    report = {key: prepare(out, body, catalog, key, poses) for key in 'BST'}
    (out/'body_idle.json').write_text(json.dumps(report, indent=2) + '\n')
