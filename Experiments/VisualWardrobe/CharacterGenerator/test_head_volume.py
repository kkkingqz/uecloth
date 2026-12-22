"""Объём головы выше среза и масштаб головы MetaHuman по объёму на синтетических сетках."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'MetaHumanHead'))
import fit_mira
import head_volume
from fit_mira import neck_seam


def icosphere(radius, center=(0., 0., 0.), level=4):
    t = (1 + 5**.5) / 2
    v = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t],
         [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]]
    f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4],
         [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8],
         [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
    v = [np.array(p, float) / np.linalg.norm(p) for p in v]
    for _ in range(level):
        middle, nf = {}, []

        def mid(a, b):
            key = min(a, b), max(a, b)
            if key not in middle:
                p = v[a] + v[b]
                v.append(p / np.linalg.norm(p))
                middle[key] = len(v) - 1
            return middle[key]
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        f = nf
    return np.array(v) * radius + center, np.array(f)


def circle(radius, n=256):
    a = np.linspace(0, 2*np.pi, n, endpoint=False)
    return np.c_[radius*np.cos(a), radius*np.sin(a)]


def cap(radius, h):
    """Объём шарового сегмента высотой h."""
    return np.pi * h * h * (3*radius - h) / 3


class HeadVolumeTests(unittest.TestCase):
    def test_sphere_and_cap(self):
        v, f = icosphere(10.)
        self.assertAlmostEqual(head_volume.volume_above(v, f, -20, circle(1)) / (4/3*np.pi*1000), 1, delta=.02)
        self.assertAlmostEqual(head_volume.volume_above(v, f, 4, circle(np.sqrt(84))) / cap(10, 6), 1, delta=.03)

    def test_open_cut_inner_shells_and_small_holes(self):
        v, f = icosphere(10.)
        open_bottom = f[v[f].max(1)[:, 2] > -.5]
        reference = head_volume.volume_above(v, open_bottom, 0, circle(10))
        self.assertAlmostEqual(reference / (2/3*np.pi*1000), 1, delta=.02)
        eye, eye_f = icosphere(2., (0, 6, 5), 3)
        both = head_volume.volume_above(np.r_[v, eye], np.r_[open_bottom, eye_f + len(v)], 0, circle(10))
        self.assertAlmostEqual(both, reference, delta=reference*.002)
        hole = np.linalg.norm(v[open_bottom].mean(1) - [0, 0, 10], axis=1) < .3
        self.assertAlmostEqual(head_volume.volume_above(v, open_bottom[~hole], 0, circle(10)),
                               reference, delta=reference*.002)

    def test_scale_follows_cube_root(self):
        v, f = icosphere(10.)
        small = head_volume.volume_above(v, f, -30, circle(1))
        large = head_volume.volume_above(v*1.1, f, -30, circle(1))
        self.assertAlmostEqual(head_volume.scale(large, small), 1.1, delta=.005)
        with self.assertRaises(ValueError):
            head_volume.scale(0, small)

    def test_place_scales_metahuman_head_by_volume(self):
        # Голова Anny — сфера r = 10 см с центром на 10 см, срез на 5 см.
        body, body_f = icosphere(10., (0, 0, 10.))
        rig = dict(labels=['neck02', 'neck01'], heads=np.array([[0, 0, 5.], [0, 0, 5.]]))
        dense = dict(vertices_cm=body, faces=body_f)
        # Голова MetaHuman вдвое меньше по объёму: r = 10 / ∛2, срез на той же доле высоты.
        r = 10 / 2**(1/3)
        head, head_f = icosphere(r, (0, 0, 100.))
        cut = 100 - r/2
        clipped = neck_seam._clip(head, head_f, cut - head[:, 2], np.zeros((len(head_f), 3, 2)))
        mira = (clipped[0], clipped[1], None, None, None, None, None, {})
        info = {}
        scale, shift = fit_mira.place(dense, rig, clipped[0], cut, mode='volume', head=mira, report=info)
        self.assertAlmostEqual(scale, 2**(1/3), delta=.02)
        self.assertAlmostEqual(info['anny_head_cm3'] / info['metahuman_head_cm3'], 2, delta=.1)
        self.assertEqual(info['mode'], 'volume')
        # Прежний способ по высоте от среза до макушки остаётся доступным.
        old, _ = fit_mira.place(dense, rig, clipped[0], cut, mode='height')
        self.assertAlmostEqual(old, info['height_scale'])
        with self.assertRaises(ValueError):
            fit_mira.place(dense, rig, clipped[0], cut, mode='mass', head=mira)


if __name__ == '__main__':
    unittest.main()
