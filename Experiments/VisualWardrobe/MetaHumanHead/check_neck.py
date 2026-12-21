"""Проверка полосы без мимики на всех кадрах шести записей с двумя слоями."""
import csv
from pathlib import Path
import sys

import numpy as np


def frame(pts):
    a, b, top = pts
    center = (a + b) / 2
    x = (b - a) / np.linalg.norm(b - a)
    y = np.cross(top - center, x)
    y /= np.linalg.norm(y)
    return np.array([x, y, np.cross(x, y)]), center


def normals(vertices, triangles):
    a, b, c = vertices[triangles].transpose(1, 0, 2)
    q = np.cross(b - a, c - a)
    return q / np.linalg.norm(q, axis=1)[:, None]


def recording(catalog, uid):
    path = catalog / uid / 'room' / uid / 'sf7.bin'
    with path.open('rb') as f:
        assert np.fromfile(f, '<i4', 4).tolist() == [0x31504653, 1, 60, 1]
        points = 0
        for _ in range(2):
            count, render, indices = np.fromfile(f, '<i4', 3)
            points += count
            f.seek(4 * (render * 5 + indices), 1)
        return np.memmap(path, dtype='<f4', offset=f.tell(), mode='r').reshape(-1, points, 3)


def check(root, catalog, key):
    with (root / f'Anny_{key}.bin').open('rb') as stream:
        def read(n, dtype='<i4'):
            return np.fromfile(stream, dtype, n)
        code, points, n, ring, count, render, corners = read(7)
        assert code == 0x3241524d and points == 68558
        weld = read(render)
        faces = weld[read(corners)].reshape(-1, 3)
        stream.seek(4 * render * 4, 1)
        anchors = read(3)
        ref = read(9, '<f4').reshape(-1, 3) * .01
        read(4)
        src = read(2*n).reshape(-1, 2)
        fraction = read(n, '<f4')
        read(n)
        follow = read(n, '<f4')
        v = read(3*count, '<f4').reshape(-1, 3)
    band = np.r_[follow > 0, np.ones(ring, bool), np.zeros(count-ring-n, bool)]
    selected = faces[(faces.max(1) < n+ring) & band[faces].any(1)]
    ids, tri = np.unique(selected, return_inverse=True)
    tri = tri.reshape(-1, 3)
    ref_n = normals(v[ids], tri)
    idx = ids[ids < n]
    rot, origin = frame(ref)
    for garment in ('W21', 'W44'):
        uid = garment + '_' + key + '_top'
        track = recording(catalog, uid)
        values = []
        for pose in track:
            # Переходим в систему головы, чтобы убрать общий поворот при наклоне.
            mat, center = frame(pose[anchors])
            local = (pose[src[idx]] - center) @ mat.T @ rot + origin
            z = local[:, 0] + (local[:, 1] - local[:, 0]) * fraction[idx, None]
            x = v[ids].copy()
            x[:len(idx)] = z + (x[:len(idx)] - z) * follow[idx, None]
            dot = (ref_n * normals(x, tri)).sum(1)
            assert np.isfinite(dot).all()
            values.append([(dot <= 0).sum(), dot.min()])
        values = np.array(values)
        yield uid, len(track), len(tri), int(values[:, 0].sum()), values[:, 1].min(), values[:, 1].argmin()


if __name__ == '__main__':
    root, catalog = map(Path, sys.argv[1:])
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['track', 'frames', 'triangles_per_frame', 'nonpositive_dots', 'min_dot', 'frame_min_dot'])
    for key in 'BST':
        writer.writerows(check(root, catalog, key))
