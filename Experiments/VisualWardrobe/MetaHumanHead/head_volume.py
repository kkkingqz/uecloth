"""Примерный объём головы выше плоскости среза шеи и масштаб головы MetaHuman по объёму.

Объём считается одинаково для Anny и для LOD0 MetaHuman, поэтому их отношение не зависит
от внутренних оболочек (глаза, зубы, полость рта) и мелких щелей сетки:
1. поверхность раскладывается на воксели (по умолчанию 2 мм) выше плоскости среза;
2. срез закрывается многоугольником контура шеи в нижнем слое;
3. наружное пространство заливается от границ сетки вокселей, щели до 2 вокселей
   при этом закрыты одним шагом расширения стенки;
4. объём — всё, что снаружи недостижимо, минус половина граничного слоя стенки.
Координаты в сантиметрах, ось Z направлена вверх.
"""
import numpy as np
from scipy import ndimage


def _triangles(vertices, faces):
    faces = np.asarray(faces)
    if faces.shape[1] == 4:                      # четырёхугольники делим на два треугольника
        faces = np.r_[faces[:, [0, 1, 2]], faces[:, [0, 2, 3]]]
    return np.asarray(vertices, float)[faces]


def _surface_points(tris, step):
    """Точки на треугольниках с шагом не больше step."""
    edges = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(1)
    k = np.maximum(1, np.ceil(edges / step)).astype(int)
    out = []
    for n in np.unique(k):
        sel = tris[k == n]
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing='ij')
        keep = i + j <= n
        w = np.stack([i[keep], j[keep], n - i[keep] - j[keep]], 1) / n
        out.append(np.einsum('pk,tkc->tpc', w, sel).reshape(-1, 3))
    return np.concatenate(out)


def _inside_polygon(points, polygon):
    """Чётность пересечений луча вдоль +X для точек (n,2) и замкнутого контура (m,2)."""
    x, y = points[:, 0, None], points[:, 1, None]
    a, b = polygon, np.roll(polygon, -1, axis=0)
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    t = (y - a[:, 1]) / np.where(b[:, 1] != a[:, 1], b[:, 1] - a[:, 1], 1)
    xs = a[:, 0] + t * (b[:, 0] - a[:, 0])
    return (cross & (xs > x)).sum(1) % 2 == 1


def volume_above(vertices, faces, cut_z, contour, voxel=0.2):
    """Объём замкнутой части сетки выше z = cut_z, см³. contour — упорядоченный контур среза (n,2|3)."""
    tris = _triangles(vertices, faces)
    tris = tris[tris[:, :, 2].max(1) > cut_z]
    if not len(tris):
        raise ValueError('Выше плоскости среза нет поверхности')
    pts = _surface_points(tris, voxel * .5)
    pts = pts[pts[:, 2] >= cut_z]
    contour = np.asarray(contour, float)[:, :2]
    lo = np.minimum(pts[:, :2].min(0), contour.min(0)) - 2 * voxel
    hi = np.maximum(pts[:, :2].max(0), contour.max(0)) + 2 * voxel
    top = pts[:, 2].max() + 2 * voxel
    shape = (*np.ceil((hi - lo) / voxel).astype(int), int(np.ceil((top - cut_z) / voxel)) + 1)
    wall = np.zeros(shape, bool)
    idx = np.floor((pts - [*lo, cut_z]) / voxel).astype(int)
    wall[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    # Крышка среза: нижний слой внутри контура шеи.
    gx, gy = np.meshgrid(lo[0] + (np.arange(shape[0]) + .5) * voxel,
                         lo[1] + (np.arange(shape[1]) + .5) * voxel, indexing='ij')
    wall[:, :, 0] |= _inside_polygon(np.c_[gx.ravel(), gy.ravel()], contour).reshape(shape[:2])
    # Наружу от границ сетки; стенка временно утолщена, чтобы не протечь через щели.
    thick = ndimage.binary_dilation(wall)
    labels, _ = ndimage.label(~thick)
    border = np.unique(np.r_[labels[0].ravel(), labels[-1].ravel(), labels[:, 0].ravel(),
                             labels[:, -1].ravel(), labels[:, :, -1].ravel()])
    outside = np.isin(labels, border[border > 0])
    outside = ndimage.binary_dilation(outside) & ~wall | outside
    shell = wall & ndimage.binary_dilation(outside)
    count = (~outside).sum() - .5 * shell.sum()
    return float(count * voxel ** 3)


def scale(anny_cm3, head_cm3):
    """Равномерный масштаб головы MetaHuman, при котором её объём совпадает с головой Anny."""
    if not (anny_cm3 > 0 and head_cm3 > 0):
        raise ValueError('Объёмы голов должны быть положительными')
    return float(np.cbrt(anny_cm3 / head_cm3))
