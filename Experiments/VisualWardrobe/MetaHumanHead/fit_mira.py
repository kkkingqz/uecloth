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
# Подбородок не ближе 2 см к ключицам по высоте и сечение шва не шире 1,5 прежнего.
CHIN_CLEARANCE_CM = 2.
SECTION_JUMP = 1.5


def read_head(path, cut_cm=CUT_CM):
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
        raise ValueError('Нужен LOD0 Full Rig MetaHuman')
    # Координаты Anny. Схлопываем только дубли на швах UV.
    xyz, first, inv = np.unique(head[:, :3], axis=0, return_index=True, return_inverse=True)
    xyz *= [1, -1, 1]
    tri = inv[indices]
    v, faces, a, b, t, uv = neck_seam._clip(xyz, tri, cut_cm - xyz[:, 2], head[indices, 3:])
    loops = mt.boundary_loops(faces)
    if len(loops) != 1 or not np.allclose(v[loops[0], 2], cut_cm):
        raise ValueError(f'Срез LOD0 на {cut_cm} см не даёт одного контура шеи')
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


def head_mesh(head):
    """Кожа LOD0 выше среза, глаза и зубы MetaHuman в координатах Anny (см) и контур среза."""
    v, faces, *_, source, extra = head
    parts, tris = [v], [faces]
    for ids in extra.values():
        used, inv = np.unique(ids, return_inverse=True)
        tris.append(sum(map(len, parts)) + inv.reshape(-1, 3))
        parts.append(source[used, :3] * [1, -1, 1])
    loops = mt.boundary_loops(faces)
    return np.vstack(parts), np.vstack(tris), v[loops[0]]


def place(dense, rig, mira, cut_cm=CUT_CM, mode='height', head=None, report=None,
          factor=1., seat='neck', neck_offset_cm=0.):
    """Масштаб и положение головы MetaHuman в координатах Anny (см).

    mode='volume': масштаб равен кубическому корню из отношения объёмов головы Anny
    и головы MetaHuman выше их плоскостей среза (нужен head из read_head).
    mode='height': отношение высот от среза до макушки. factor умножает итоговый масштаб.
    seat='crown': шов на такой высоте шеи Anny, чтобы макушка MetaHuman совпала с макушкой
    Anny, рост фигуры сохраняется. seat='neck': шов на пятой части пути от neck02 к neck01.
    neck_offset_cm сдвигает шов по высоте: отрицательное значение укорачивает шею.
    Новый шов должен лежать между neck01 и neck03, сечение на нём не больше чем в полтора раза
    шире прежнего, а подбородок MetaHuman выше ключиц Anny хотя бы на CHIN_CLEARANCE_CM.
    """
    from sections import chain

    joints = dict(zip(rig['labels'], rig['heads']))
    # На B/S/T срез проходит примерно на пятой части пути от neck02 к neck01.
    center = .8 * joints['neck02'] + .2 * joints['neck01']
    v = dense['vertices_cm']
    top = v[:, 2].max()

    def contour(z):
        origin = np.array([center[0], center[1], z])
        section = chain(v * 10, dense['faces'], origin * 10, np.array([0., 0., 1.]))
        if section is None:
            raise ValueError(f'У шеи нет замкнутого контура на высоте {z:.2f} см')
        return section[0]['xyz'] / 10, section[1]['area_mm2'] / 100

    neck, neck_area = contour(center[2])
    border = mira[np.isclose(mira[:, 2], cut_cm, rtol=0, atol=1.e-7)]
    height = (top - center[2]) / (mira[:, 2].max() - cut_cm)
    info = dict(mode=mode, height_scale=float(height))
    if mode == 'volume':
        import head_volume
        if head is None:
            raise ValueError('Для масштаба по объёму нужна сетка головы MetaHuman')
        anny_cm3 = head_volume.volume_above(v, dense['faces'], center[2], neck)
        mh_v, mh_f, mh_ring = head_mesh(head)
        mh_cm3 = head_volume.volume_above(mh_v, mh_f, cut_cm, mh_ring)
        base = head_volume.scale(anny_cm3, mh_cm3)
        info.update(anny_head_cm3=round(anny_cm3, 1), metahuman_head_cm3=round(mh_cm3, 1), volume_scale=base)
    elif mode == 'height':
        base = height
    else:
        raise ValueError(f'Неизвестный способ масштаба головы {mode}')
    if not 0 < factor:
        raise ValueError('Множитель масштаба головы должен быть положительным')
    scale = float(base * factor)
    info.update(factor=float(factor), scale=scale)

    # Высота шва на шее Anny.
    if seat == 'crown':
        seam = top - scale * (mira[:, 2].max() - cut_cm) + neck_offset_cm
    elif seat == 'neck':
        seam = center[2] + neck_offset_cm
    else:
        raise ValueError(f'Неизвестная посадка головы {seat}')
    low = joints['neck01'][2]
    # Выше neck03 спереди начинается челюсть, поэтому кость head границей не служит.
    high = joints['neck03' if 'neck03' in joints else 'neck02'][2]
    hint = 'проверьте head_scale_factor, head_seat и neck_offset_cm'
    # Прежняя посадка без сдвига не проверяется, чтобы старые профили собирались как раньше.
    moved = seat != 'neck' or neck_offset_cm
    if moved and not low < seam < high:
        raise ValueError(f'Шов на {seam:.2f} см вне шеи Anny ({low:.2f}…{high:.2f} см): {hint}')
    area = neck_area
    if moved:
        neck, area = contour(seam)
        # Скачок площади выше прежнего среза означает, что сечение задело челюсть.
        if seam > center[2] and area > SECTION_JUMP * neck_area:
            raise ValueError(f'Сечение шеи на {seam:.2f} см в {area/neck_area:.2f} раза шире прежнего '
                             f'среза, шов задевает челюсть: {hint}')
    info.update(seat=seat, neck_offset_cm=float(neck_offset_cm), seam_cm=float(seam),
                seam_shift_cm=float(seam - center[2]), neck_cm=float(seam - low),
                crown_cm=float(seam + scale * (mira[:, 2].max() - cut_cm)), anny_crown_cm=float(top),
                section_ratio=float(area / neck_area))

    def midpoint(points):
        return .5 * (points.max(0) + points.min(0))

    shift = midpoint(neck) - scale * midpoint(border)
    clavicles = [joints[name][2] for name in ('clavicle.L', 'clavicle.R') if name in joints]
    if head is not None and clavicles:
        chin = chin_height(head[0], border, scale, shift)
        clearance = chin - max(clavicles)
        info.update(chin_cm=float(chin), chin_clearance_cm=float(clearance))
        if clearance < CHIN_CLEARANCE_CM:
            raise ValueError(f'Подбородок MetaHuman на {clearance:.2f} см выше ключиц Anny, '
                             f'нужно не меньше {CHIN_CLEARANCE_CM} см: {hint}')
    if report is not None:
        report.update(info)
    print('Масштаб и посадка головы', info, flush=True)
    return scale, shift


def chin_height(skin, border, scale, shift, margin_cm=1.):
    """Нижняя точка кожи MetaHuman, вынесенной за контур шеи больше чем на margin_cm (подбородок)."""
    points = skin * scale + shift
    ring = border * scale + shift
    middle = .5 * (ring.max(0) + ring.min(0))
    angle = np.arctan2(*(ring[:, :2] - middle[:2]).T[::-1])
    radius = np.linalg.norm(ring[:, :2] - middle[:2], axis=1)
    order = np.argsort(angle)
    d = points[:, :2] - middle[:2]
    limit = np.interp(np.arctan2(d[:, 1], d[:, 0]), angle[order], radius[order], period=2*np.pi)
    outside = np.linalg.norm(d, axis=1) > limit + margin_cm
    if not outside.any():
        return float(points[:, 2].max())
    return float(points[outside, 2].min())


def replay_offsets(before, after, faces, source, blend, follow):
    """Записать смещения в ортонормированном базисе самой большой смежной грани."""
    delta = (after - before) * .01
    changed = np.flatnonzero(delta.any(axis=1))
    points = np.flatnonzero(np.isin(source, changed))
    ids = source[points]
    np.testing.assert_array_equal(np.sort(ids), changed)
    if not len(ids) or blend[points].any() or follow[points].any():
        raise ValueError('Нужны изменённые вершины тела вне стыка с Мирой')
    incident = faces[np.isin(faces, changed).any(axis=1)]
    ordered = np.concatenate([np.roll(incident, i, axis=1) for i in range(3)])
    a, b, c = before[ordered].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b-a, c-a), axis=1)
    # Для каждой вершины выбрать грань с наибольшей площадью.
    order = np.lexsort((-area, ordered[:, 0]))
    edges = ordered[order[np.searchsorted(ordered[order, 0], ids)], 1:]
    x, y = (before[edges] - before[ids, None]).transpose(1, 0, 2)
    z = np.cross(x, y)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    z /= np.linalg.norm(z, axis=1, keepdims=True)
    basis = np.stack([x, np.cross(z, x), z], axis=1)
    local = np.einsum('nij,nj->ni', basis, delta[ids])
    np.testing.assert_allclose(np.einsum('ni,nij->nj', local, basis), delta[ids], atol=1.e-12)
    return points, edges, local


def _surface(out, v, head, hv, scale, shift, result, neck_mapping):
    """Сварить контуры и проверить обе развёртки до записи поверхности."""
    _, tri, a, b, t, face_uv, source, extra = head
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
    side[start*3:end*3] = (strip >= nb).ravel()
    if neck_mapping is None:
        face_coords[start:end] = strip_uv(xyz, strip, faces[end:end+len(tri)], face_uv, result['border_vertices'])
    else:
        coords[start:end] = neck_mapping.extend(xyz, strip, faces[:start], coords[:start],
                                                result['ring'], coords[start:end], 0)
        original = (v[result['src_idx'][:nb, :2]] * result['src_w'][:nb, :2, None]).sum(1)
        # Берём UV точно на исходном верхнем контуре, включая шов на затылке.
        upper = faces[end:end+len(tri)] - nb
        mask = upper < len(ring)
        boundary = np.empty((len(ring), 2))
        boundary[upper[mask]] = face_uv[mask]
        side = side.astype(float)
        result['report']['neck_blend'] = neck_mapping.continue_neck(
            out / 'head.bin', xyz, faces[:end], face_coords[:end], side[:3*end],
            original[:, 0], result['border_vertices'], boundary, scale, shift)
        # Два допустимых по отдельности поворота могут вместе перевернуть грань.
        # Сверяем окончательную полосу с исходной Anny до обеих деформаций.
        patch = faces[:start][side[:3*start].reshape(-1, 3).any(1)]
        dots = (mt.face_normals(original, patch) * mt.face_normals(xyz, patch)).sum(1)
        if not np.all(dots > 0):
            raise ValueError('После продолжения шеи изменилась ориентация граней Anny')
    band = np.zeros(faces.size)
    band[start*3:end*3] = 1
    result['report']['strip_max_uv_span'] = float(max(np.ptp(uv[start:end], axis=1).max()
                                                      for uv in (coords, face_coords)))
    render, indices = np.unique(np.c_[faces.ravel(), coords.reshape(-1, 2), side, band, face_coords.reshape(-1, 2)],
                                axis=0, return_inverse=True)
    assert np.array_equal(np.unique(faces), np.arange(len(xyz)))
    return xyz, faces, render, indices, a, b, t


def fit(out, body, key, head, placement=None, replay_cm=None, neck_mapping=None):
    data = np.load(body / key / 'dense.npz')
    v, f = data['vertices_cm'], data['faces']
    uv = data['uv'][data['uv_faces']].copy()
    uv[:, :, 1] = 1 - uv[:, :, 1]
    mh, tri = head[:2]
    if placement is None:
        # Сохраняем прежнее размещение трёх контрольных фигур демосцены.
        scale = dict(B=.97, S=.94, T=1.08)[key]
        z = v[:, 2].max() - dict(S=21.3, B=21.7, T=23.55)[key]
        shift = np.array([0., dict(S=-3.7, B=-4.05, T=-4.2)[key], z - CUT_CM * scale])
    else:
        scale, shift = placement
    hv = (mh * scale + shift) * .01
    # Для генератора сначала сопоставляем точки по углу вокруг оси шеи.
    # Только старые контрольные ресурсы с фиксированным размещением головы
    # воспроизводим по прежнему способу.
    attempts = [(False, 4)] if placement is None else [
        (radial, mm) for radial in (True, False) for mm in (4, 5, 3, 6)]
    errors = []
    for radial, offset in attempts:
        method = 'radial' if radial else 'closest'
        try:
            result = neck_seam.fit(v * .01, f, hv, tri, uv, min_edge_m=.001, falloff_m=.046,
                                   cut_below_m=offset * .001, radial=radial)
            report = result['report']
            if placement is not None:
                report['fit_method'] = method
            print(key, shift, report, flush=True)
            if report['flipped_triangles'] or report['open_borders_after'] != 1:
                raise ValueError(f"перевёрнутых граней {report['flipped_triangles']}, "
                                 f"открытых контуров {report['open_borders_after']}")
            # Удачный срез должен пройти и продолжение UV, и проверку нормалей.
            xyz, faces, render, indices, a, b, t = _surface(
                out, v, head, hv, scale, shift, result, neck_mapping)
        except ValueError as exc:
            if placement is None:
                raise
            errors.append(f'{method} {offset} мм — {exc}')
            print(errors[-1], flush=True)
            continue
        break
    else:
        raise ValueError(f'Не удалось состыковать шею {key}\n' + '\n'.join(errors))
    ring = result['head_border']
    nb = int(result['border_vertices'][0])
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
        write([0x3241524d if replay_cm is None else 0x3341524d, len(v), nb, len(ring), len(xyz), len(render), indices.size])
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
        if replay_cm is not None:
            points, edges, local = replay_offsets(replay_cm, v, f, result['src_idx'][:nb, 0],
                                                   result['src_w'][:nb, 1], follow)
            write([len(points)])
            write(points)
            write(edges)
            write(local, '<f4')
            result['report']['replay_points'] = len(points)
    return dict(result['report'], scale=scale, shift_cm=shift.tolist(), points=len(xyz),
                triangles=len(faces), anchors=[int(i) for i in anchors])


if __name__ == '__main__':
    out, body = map(Path, sys.argv[1:])
    head = read_head(out / 'head.bin')
    report = {key: fit(out, body, key, head) for key in 'SBT'}
    (out / 'fit.json').write_text(json.dumps(report, indent=2) + '\n')
