"""Перенос среза по развёртке лица LOD0 и продолжение UV на сваренную полосу."""
import numpy as np
from scipy.spatial import cKDTree


def face(path):
    with path.open('rb') as stream:
        count = int(np.fromfile(stream, '<i4', 1)[0])
        values = np.fromfile(stream, '<f4', 5*count).reshape(count, 5).astype(float)
        slot, triangles = np.fromfile(stream, '<i4', 2)
        if slot != 0 or triangles != 48004:
            raise ValueError('Требуется стандартная секция лица MetaHuman LOD0')
        indices = np.fromfile(stream, '<i4', 3*triangles).reshape(-1, 3)
    return values, indices


def cut_height(reference, target, height):
    """Применить вес пересечения каждого ребра эталонной шеи к соответствующим UV новой."""
    base, tri = face(reference)
    dest, faces = face(target)
    a, b = tri.ravel(), np.roll(tri, -1, 1).ravel()
    edges = np.unique(np.sort(np.column_stack([a, b]), axis=1), axis=0)
    ab = base[edges]
    cross = ab[(ab[:, :, 2].min(1) < height) & (ab[:, :, 2].max(1) > height)]
    points = dest[np.unique(faces)]
    distances, index = cKDTree(points[:, 3:]).query(cross[:, :, 3:])
    if not len(cross) or distances.max() > .003:
        raise ValueError('Развёртка лица несовместима с эталоном MetaHuman LOD0')
    t = (height - cross[:, 0, 2]) / (cross[:, 1, 2] - cross[:, 0, 2])
    z = points[index, 2]
    samples = z[:, 0] + t * (z[:, 1] - z[:, 0])
    # Между соседними вершинами число пересечений постоянно. Предпочитаем 180
    # для совместимости с MiraSurface, затем наиболее широкий промежуток.
    low, high = samples.min(), samples.max()
    if high - low < 1e-6:
        return float(np.median(samples))
    heights = np.unique(np.clip(points[:, 2], low, high))
    levels = (heights[1:] + heights[:-1]) / 2
    spans = np.diff(heights)
    ends = dest[faces, 2]
    count = np.searchsorted(np.sort(ends.min(1)), levels) - np.searchsorted(np.sort(ends.max(1)), levels)
    valid = np.flatnonzero(count == 180)
    if not len(valid):
        raise ValueError(f'Нет среза на 180 точек в диапазоне {low:.4f}…{high:.4f} см')
    return float(levels[valid[spans[valid].argmax()]])


def area(uv):
    ab, ac = (uv[:, 1:] - uv[:, :1]).transpose(1, 0, 2)
    return ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]


def extend(xyz, band, faces, uv, ring, projected, side):
    """Экстраполировать UV по локальной касательной и высоте, сохраняя граничные рёбра."""
    old = projected
    touch = np.isin(faces, ring)
    near = touch.any(1)
    points = xyz[faces[near]].reshape(-1, 3).astype(float)
    samples = uv[near].reshape(-1, 2).astype(float)
    center = (xyz[ring].min(0) + xyz[ring].max(0)) / 2
    edges = {}
    for tri, active, values in zip(faces[near], touch[near], uv[near]):
        if active.sum() == 2:
            ids = tri[active]
            edges[tuple(sorted(ids))] = dict(zip(ids, values[active]))
    # На затылке один индекс позиции имеет два UV с противоположных сторон атласа.
    sigma = 5.0 if side == 0 else 3.0  # мм, более плотная сетка у головы
    result = old.astype(float)
    for i, (tri, own) in enumerate(zip(band, np.isin(band, ring))):
        edge = edges.get(tuple(sorted(tri[own])))
        for j, v in enumerate(tri):
            if own[j]:
                if edge is not None:
                    result[i, j] = edge[v]
                else:
                    options = samples[faces[near].ravel() == v]
                    result[i, j] = options[np.linalg.norm(options - old[i, j], axis=1).argmin()]
                continue
            x, y = (xyz[v] - center)[:2]
            if not np.hypot(x, y):
                raise ValueError("Вершина среза совпала с осью шеи")
            delta = (points - xyz[v]) * 1000
            dist = np.linalg.norm(delta, axis=1)
            allowed = (dist < 24) & (np.linalg.norm(samples - old[i].mean(0), axis=1) < .10)
            offsets = delta[allowed]
            tangent = offsets[:, :2] @ [-y, x] / np.hypot(x, y)
            design = np.column_stack([tangent, offsets[:, 2], np.ones(len(tangent))])
            weights = np.exp(-.5 * (dist[allowed, None]/sigma)**2)
            coeff, _, rank, _ = np.linalg.lstsq(design*weights, samples[allowed]*weights, rcond=None)
            if rank != 3:
                raise ValueError(f'Недостаточно данных для продолжения UV у вершины {v}')
            result[i, j] = coeff[-1]

    # В UE ось V направлена вниз. Для узких граней поправляем только дальний
    # конец развёртки и оставляем общее ребро исходной карты без изменений.
    for i in np.flatnonzero(area(result) >= 0):
        j = np.flatnonzero(~np.isin(band[i], ring))[0]
        a, b = result[i, (j+1)%3], result[i, (j+2)%3]
        d = b - a
        if not np.dot(d, d):
            raise ValueError('Вырожденное ребро UV на шее')
        result[i, j] += (area(result[i:i+1])[0] + 1/4096**2) * np.array([d[1], -d[0]]) / np.dot(d,d)
    result = result.astype('f')
    if (not np.isfinite(result).all() or np.any(area(result.astype(float)) >= 0)
            or np.ptp(result, axis=1).max() > .1):
        raise ValueError(f'Проверьте развёртку шеи, сторона {side}')
    return result


def project(vertices, faces, uv, points, axis):
    """Пересечь горизонтальные лучи из оси шеи с исходным LOD0 и перенести UV."""
    tri = vertices[faces] - axis
    q = points - axis
    # Для луча важны только треугольники в интервале высот этой полосы.
    mask = (tri[:, :, 2].min(1) <= q[:, 2].max()) & (tri[:, :, 2].max(1) >= q[:, 2].min())
    a, b, c = tri[mask].transpose(1, 0, 2)
    tex = uv[faces[mask]]
    ab, ac = b-a, c-a
    normal = np.cross(ab, ac)
    radii = np.linalg.norm(q[:, :2], axis=1)
    if not len(a) or not radii.all():
        raise ValueError('Нет пересечения с исходной шеей MetaHuman')
    dirs = q.copy()
    dirs[:, :2] /= radii[:, None]
    dirs[:, 2] = 0
    hits, samples = [], []
    # Двумерные барицентрические координаты в плоскости, перпендикулярной лучу.
    for i in range(0, len(q), 64):
        dx, dy = dirs[i:i+64, :2].T[:, :, None]
        z = q[i:i+64, 2, None]
        det = normal[:, 0]*dx + normal[:, 1]*dy
        rx, ry = a[:, 0]*dy - a[:, 1]*dx, z - a[:, 2]
        denom = np.where(abs(det) > 1e-14, det, 1)
        u = (rx*ac[:, 2] - ry*(ac[:, 1]*dx - ac[:, 0]*dy)) / denom
        v = (ry*(ab[:, 1]*dx - ab[:, 0]*dy) - rx*ab[:, 2]) / denom
        r = ((a[:, 0]+u*ab[:, 0]+v*ac[:, 0])*dx + (a[:, 1]+u*ab[:, 1]+v*ac[:, 1])*dy)
        valid = (abs(det) > 1e-14) & (u >= -1e-7) & (v >= -1e-7) & (u+v <= 1+1e-7) & (r > 0)
        if not valid.any(1).all():
            raise ValueError('Полоса переходит за пределы шеи MetaHuman')
        index = np.argmin(np.where(valid, r, np.inf), axis=1)
        rows = np.arange(len(index))
        hits.append(r[rows, index])
        u, v = u[rows, index], v[rows, index]
        samples.append(np.einsum('ij,ijk->ik', np.stack((1-u-v, u, v), 1), tex[index]))
    return points + (np.concatenate(hits) - radii)[:, None]*dirs, np.concatenate(samples)


# Полоса продолжения шеи не дальше этой доли от наибольшего радиуса среза.
RADIUS_LIMIT = 1.3


def band(xyz, faces, ring, width):
    """Грани тела ниже среза на глубину width и не дальше RADIUS_LIMIT радиуса среза от оси шеи."""
    border = xyz[ring]
    axis = (border.min(0) + border.max(0)) / 2
    depth = axis[2] - xyz[:, 2]
    # Трапеция и плечи у короткой шеи лежат дальше от оси шеи, чем контур среза.
    radial = np.linalg.norm(xyz[:, :2] - axis[:2], axis=1)
    reach = RADIUS_LIMIT * np.linalg.norm(border[:, :2] - axis[:2], axis=1).max()
    # Растём от среза по связным граням тела. Это исключает соседние части тела.
    active = np.zeros(len(xyz), bool)
    active[ring] = True
    while True:
        used = active[faces].any(1)
        nxt = np.unique(faces[used])
        nxt = nxt[(depth[nxt] < width) & (radial[nxt] < reach)]
        if active[nxt].all():
            break
        active[nxt] = True
    return axis, depth, used


def blend(xyz, faces, ring, border_uv, source_x, full, triangles, uv, width):
    """Сохранить общий срез и плавно продолжить шею MetaHuman на сетке тела."""
    axis, depth, used = band(xyz, faces, ring, width)
    ids = np.unique(faces[used])
    ids = ids[ids < len(source_x)]
    fitted, samples = project(full, triangles, uv, xyz[ids], axis)
    coord = np.zeros((len(xyz), 2))
    coord[ids] = samples
    coord[ring] = border_uv
    # Разрез на затылке идёт по средней линии исходной Anny. У каждого ребра
    # собственная сторона атласа, интерполяция через всю карту исключена.
    lo, hi = uv[:, 0].min(), uv[:, 0].max()
    mid = np.zeros(len(xyz), bool)
    mid[ids] = (abs(source_x[ids]) < 1e-7) & (xyz[ids, 1] > axis[1])
    mid[ring] = np.minimum(abs(border_uv[:, 0]-lo), abs(border_uv[:, 0]-hi)) < 1e-6
    patch = faces[used]
    mapped = coord[patch]
    seam = mid[patch]
    for i in np.flatnonzero(seam.any(1)):
        u = mapped[i, :, 0]
        u[seam[i]] = lo if u[~seam[i]].mean() < .5 else hi
    if (not np.isfinite(mapped).all() or np.ptp(mapped, axis=1).max() > .1
            or np.any(area(mapped.astype('f').astype(float)) >= 0)):
        raise ValueError('Неверная развёртка продолжения шеи')
    # Первые 8 мм полностью покрыты картой головы. Шейдер применяет smoothstep.
    weights = np.zeros(len(xyz))
    weights[ring] = 1
    weights[ids] = np.clip((width-depth[ids]) / (width-.008), 0, 1)
    # Изменяем только видимую поверхность, оставляя исходные веса и кости.
    shape = np.clip((width-.002-depth[ids]) / (width-.003), 0, 1)
    candidate = xyz.copy()
    candidate[ids] += (shape**2*(3-2*shape))[:, None]*(fitted-xyz[ids])

    def normals(points):
        a, b, c = points[patch].transpose(1, 0, 2)
        n = np.cross(b-a, c-a)
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    dot = (normals(xyz)*normals(candidate)).sum(1)
    if not np.all(dot > 0):
        raise ValueError('Изменилось направление грани при продолжении шеи')
    report = dict(width_mm=round(width*1000, 2), triangles=len(patch), min_normal_dot=float(dot.min()),
                  max_shift_mm=float(np.linalg.norm(candidate[ids]-xyz[ids], axis=1).max()*1000))
    return candidate, used, mapped, weights[patch], report


def continue_neck(path, xyz, faces, face_uv, region, source_x, ring, boundary, scale, shift):
    """Продлить анатомию и материал ниже общей границы без изменения индексов."""
    head, triangles = face(path)
    full = (head[:, :3] * [scale, -scale, scale] + shift) * .01
    for width in (.036, .030, .024, .018):
        try:
            result = blend(xyz, faces, ring, boundary, source_x, full, triangles, head[:, 3:], width)
        except ValueError as exc:
            print('Ширина перехода шеи, мм', width*1000, exc, flush=True)
            continue
        candidate, used, mapped, weights, report = result
        xyz[:] = candidate
        face_uv[used] = mapped
        region.reshape(-1, 3)[used] = weights
        return report
    raise ValueError('Не удалось продолжить шею MetaHuman, см. body.log')
