"""Видимая оболочка для плотных сеток Anny в примерочной."""
from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'MetaHumanHead'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Reserve'))
import meshtools as mt
import neck_seam

CUT_CM = 146.5


def read_head(path):
    with path.open('rb') as f:
        n = np.fromfile(f, '<i4', 1)[0]
        head = np.fromfile(f, '<f4', n * 5).reshape(n, 5).astype(float)
        slot, count = np.fromfile(f, '<i4', 2)
        indices = np.fromfile(f, '<i4', 3 * count).reshape(count, 3)
        extra = {}
        for i in range(1, 9):
            section, ntri = np.fromfile(f, '<i4', 2)
            ids = np.fromfile(f, '<i4', 3 * ntri).reshape(ntri, 3)
            if section in (1, 3, 4):
                extra[section] = ids
    if slot != 0 or count != 48004:
        raise ValueError('Нужен LOD0 Full Rig Миры')
    # Координаты Anny. Схлопываем только дубли на швах UV.
    xyz, first, inv = np.unique(head[:, :3], axis=0, return_index=True, return_inverse=True)
    xyz *= [1, -1, 1]
    tri = inv[indices]
    v, faces, a, b, t, uv = neck_seam._clip(xyz, tri, CUT_CM - xyz[:, 2], head[indices, 3:])
    loops = mt.boundary_loops(faces)
    assert len(loops) == 1 and np.allclose(v[loops[0], 2], CUT_CM)
    return v, faces, first[a], first[b], t, uv, head, extra


def strip_uv(xyz, strip, faces, uv, edge):
    """Продлить UV ближайшего граничного ребра. Дубли шва остаются раздельными."""
    mask = np.isin(faces, edge)
    rows = np.flatnonzero(mask.sum(1) == 2)
    ids = faces[rows][mask[rows]].reshape(-1, 2)
    coords = uv[rows][mask[rows]].reshape(-1, 2, 2)
    ends = xyz[ids]
    segments = ends[:, 1] - ends[:, 0]
    centers = xyz[strip].mean(1)
    which = np.linalg.norm(centers[:, None] - ends.mean(1), axis=2).argmin(1)
    # Если треугольник имеет общее ребро с этой сеткой, берём именно его.
    lookup = {tuple(sorted(pair)): i for i, pair in enumerate(ids)}
    own = np.isin(strip, edge)
    for i in np.flatnonzero(own.sum(1) == 2):
        which[i] = lookup[tuple(sorted(strip[i, own[i]]))]
    d = segments[which, None]
    t = ((xyz[strip] - ends[which, :1]) * d).sum(2) / (d*d).sum(2)
    lo, hi = coords[which, 0], coords[which, 1]
    return lo[:, None] + np.clip(t, 0, 1)[:, :, None] * (hi - lo)[:, None]


def place(dense, rig, mira):
    """Совместить сечение шеи и высоту макушки в координатах Anny (см)."""
    from sections import chain

    joints = dict(zip(rig['labels'], rig['heads']))
    # На B/S/T срез проходит примерно на пятой части пути от neck02 к neck01.
    center = .8 * joints['neck02'] + .2 * joints['neck01']
    v = dense['vertices_cm']
    section = chain(v * 10, dense['faces'], center * 10, np.array([0., 0., 1.]))
    if section is None:
        raise ValueError('У шеи нет замкнутого контура вокруг оси скелета')
    neck = section[0]['xyz'] / 10
    border = mira[np.isclose(mira[:, 2], CUT_CM, rtol=0, atol=1.e-7)]
    scale = (v[:, 2].max() - center[2]) / (mira[:, 2].max() - CUT_CM)

    def midpoint(points):
        return .5 * (points.max(0) + points.min(0))

    return scale, midpoint(neck) - scale * midpoint(border)


def fit(out, body, key, head, placement=None):
    data = np.load(body / key / 'dense.npz')
    v, f = data['vertices_cm'], data['faces']
    uv = data['uv'][data['uv_faces']].copy()
    uv[:, :, 1] = 1 - uv[:, :, 1]
    mh, tri, a, b, t, face_uv, source, extra = head
    if placement is None:
        # Сохраняем прежнее размещение трёх контрольных фигур демосцены.
        scale = dict(B=.97, S=.94, T=1.08)[key]
        z = v[:, 2].max() - dict(S=21.3, B=21.7, T=23.55)[key]
        shift = np.array([0., dict(S=-3.7, B=-4.05, T=-4.2)[key], z - CUT_CM * scale])
    else:
        scale, shift = placement
    hv = (mh * scale + shift) * .01
    result = neck_seam.fit(v * .01, f, hv, tri, uv, min_edge_m=.001, falloff_m=.046)
    print(key, shift, result['report'], flush=True)
    if result['report']['flipped_triangles'] or result['report']['open_borders_after'] != 1:
        raise ValueError('Неверный стык')
    # Один индекс положения на границе, по отдельному UV на каждой стороне.
    ring = result['head_border']
    nb = int(result['border_vertices'][0])
    order = np.r_[ring, np.setdiff1d(np.arange(len(hv)), ring)]
    xyz = np.vstack([result['vertices'][:nb], hv[order]])
    faces = np.vstack([result['faces'], nb + np.argsort(order)[tri]])
    coords = np.vstack([result['uv_corners'], face_uv])
    side = np.repeat([0, 1], [result['faces'].size, tri.size])
    a, b, t = a[order], b[order], t[order]
    # Зубы и оба глаза с исходными UV. Оболочки под прозрачные материалы исключены.
    for section, ids in extra.items():
        selected, inv = np.unique(ids, return_inverse=True)
        faces = np.vstack([faces, len(xyz) + inv.reshape(-1, 3)])
        coords = np.vstack([coords, source[ids, 3:]])
        side = np.r_[side, np.full(ids.size, 2 if section == 1 else 3)]
        xyz = np.vstack([xyz, (source[selected, :3] * [scale, -scale, scale] + shift) * .01])
        a, b, t = np.r_[a, selected], np.r_[b, selected], np.r_[t, np.zeros(len(selected))]
    # На полосе перехода каждая точка имеет две развёртки. Вес идёт от тела к лицу.
    end = len(result['faces'])
    start = end - result['report']['strip_triangles']
    strip = faces[start:end]
    coords[start:end] = strip_uv(xyz, strip, faces[:start], coords[:start], result['ring'])
    face_coords = coords.copy()
    face_coords[start:end] = strip_uv(xyz, strip, faces[end:end+len(tri)], face_uv, result['border_vertices'])
    side[start*3:end*3] = (strip >= nb).ravel()
    band = np.zeros(faces.size)
    band[start*3:end*3] = 1
    result['report']['strip_max_uv_span'] = float(max(np.ptp(uv[start:end], axis=1).max()
                                                      for uv in (coords, face_coords)))
    render, indices = np.unique(np.c_[faces.ravel(), coords.reshape(-1, 2), side, band, face_coords.reshape(-1, 2)],
                                axis=0, return_inverse=True)
    assert np.array_equal(np.unique(faces), np.arange(len(xyz)))
    # Точки жёсткой части черепа исходной Anny задают положение головы в каждой записи.
    top = v[:, 2].max()
    goals = [[-6, -5, top-6], [6, -5, top-6], [0, -5, top]]
    anchors = [np.argmin(np.linalg.norm(v - g, axis=1)) for g in goals]
    # За полосой стыка воспроизводим исходный поток без поправок.
    from scipy.spatial import cKDTree
    dist, nearest = cKDTree(hv[ring]).query(xyz[:nb])
    x = np.clip((.046 - dist) / .04, 0, 1)
    follow = x*x*(3-2*x)
    follow[result['ring']] = 1.
    with (out / f'Anny_{key}.bin').open('wb') as stream:
        def write(arr, dtype='<i4'):
            np.asarray(arr, dtype=dtype).tofile(stream)
        write([0x3241524d, len(v), nb, len(ring), len(xyz), len(render), indices.size])
        write(render[:, 0])
        write(indices)
        write(render[:, 1:3], '<f4')
        write(render[:, 3:5], '<f4')
        write(anchors)
        write(v[anchors], '<f4')
        write([scale, *shift], '<f4')
        write(result['src_idx'][:nb, :2])
        write(result['src_w'][:nb, 1], '<f4')
        write(nearest)
        write(follow, '<f4')
        write(xyz, '<f4')
        write(np.c_[a, b])
        write(t, '<f4')
        write(render[:, 5:7], '<f4')
    return dict(result['report'], scale=scale, shift_cm=shift.tolist(), points=len(xyz),
                triangles=len(faces), anchors=[int(i) for i in anchors])


if __name__ == '__main__':
    out, body = map(Path, sys.argv[1:])
    head = read_head(out / 'head.bin')
    report = {key: fit(out, body, key, head) for key in 'SBT'}
    (out / 'fit.json').write_text(json.dumps(report, indent=2) + '\n')
