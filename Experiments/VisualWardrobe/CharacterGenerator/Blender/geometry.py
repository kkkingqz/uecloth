"""Геометрия MRA2 в метрах и перенос карточек с исходной головы привязки."""
import numpy as np


def surface(path, fit):
    with path.open('rb') as f:
        code, _, body, ring, count, render, corners = map(int, np.fromfile(f, '<i4', 7))
        if (code != 0x3241524D or ring != 180 or count != fit['points']
                or corners != 3 * fit['triangles'] or not 0 < body < count):
            raise ValueError('Поверхность MRA2 не соответствует описанию')
        weld = np.fromfile(f, '<i4', render)
        index = np.fromfile(f, '<i4', corners)
        if weld.min() < 0 or weld.max() >= count or index.min() < 0 or index.max() >= render:
            raise ValueError('Неверные индексы MRA2')
        faces = weld[index].reshape(-1, 3)

        def channel():
            return np.fromfile(f, '<f4', 2 * render).reshape(render, 2)[index]

        uv, flags = channel(), channel()
        # Опоры, трансформация головы, привязка точек тела и веса шеи.
        f.seek(64 + 20 * body, 1)
        xyz = np.fromfile(f, '<f4', 3 * count).reshape(count, 3)
        f.seek(12 * (count - body), 1)
        head = channel()
        if f.read(1) or not all(np.isfinite(a).all() for a in (xyz, uv, flags, head)):
            raise ValueError('Повреждена поверхность MRA2')
    for array in (uv, head):
        array[:, 1] = 1 - array[:, 1]
    bridge = flags[:, 1].reshape(-1, 3).any(axis=1)
    parts = np.where(bridge, 4, flags[::3, 0]).astype('i')
    # Region.y помечает только геометрическую полосу. FaceMix в Region.x
    # продолжает материал шеи ниже этой полосы на связанных гранях тела.
    blend = (faces < body).all(1) & (flags[:, 0].reshape(-1, 3).max(1) > 0)
    parts[blend] = 4
    expected = fit.get('neck_blend', {}).get('triangles', fit['strip_triangles'])
    if (parts.min() < 0 or parts.max() > 4 or bridge.sum() != fit['strip_triangles']
            or (parts == 4).sum() != expected
            or len(np.intersect1d(faces[bridge], faces[parts == 1])) != ring):
        raise ValueError('Нарушен стык головы и тела')
    return xyz, faces, parts, uv, flags, head


def face(path):
    with path.open('rb') as f:
        count = int(np.fromfile(f, '<i4', 1)[0])
        data = np.fromfile(f, '<f4', count * 5).reshape(count, 5)
        section, triangles = np.fromfile(f, '<i4', 2)
        if section != 0 or not triangles:
            raise ValueError(f'Нет секции лица в {path}')
        indices = np.fromfile(f, '<i4', 3 * triangles)
    data[:, 1] *= -1
    return data[np.unique(indices)]


def tree(points):
    from mathutils.kdtree import KDTree
    result = KDTree(len(points))
    for i, point in enumerate(points):
        result.insert(point, i)
    result.balance()
    return result


def transfer(reference, target):
    # Общие UV позволяют сопоставить лица с разным числом вершин.
    uv = tree(np.column_stack((target[:, 3:], np.zeros(len(target)))))
    source = reference[reference[:, 2] > reference[:, 2].max() - 24]
    pairs = [uv.find((u, v, 0))[1:] for u, v in source[:, 3:]]
    keep = np.array([d < .003 for _, d in pairs])
    if keep.sum() < 16:
        raise ValueError('Несовместимые UV исходной и целевой головы')
    points = source[keep, :3]
    delta = target[[i for i, d in pairs if d < .003], :3] - points
    neighbors = tree(points)

    def apply(positions, fit, brows):
        # Смещения ближайших точек кожи в сантиметрах. Карточки уже в осях Blender.
        pos = positions * 100.
        for i, point in enumerate(pos):
            nearest = neighbors.find_n(point, 16)
            ids = [j for _, j, _ in nearest]
            dist = np.array([d for _, _, d in nearest])
            sigma = max(.24, .75 * dist[0])
            weights = np.exp((dist[0]**2 - dist**2) / (2 * sigma**2))
            pos[i] += (weights @ delta[ids]) / weights.sum()
        if brows:
            pos[:, 1] -= .045
        return ((pos * fit['scale'] + fit['shift_cm']) / 100).astype('f')

    return apply
