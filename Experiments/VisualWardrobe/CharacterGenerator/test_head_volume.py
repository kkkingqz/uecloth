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


def cylinder(radius, z0, z1, n=48, rings=26):
    """Закрытый цилиндр вдоль Z."""
    a = 2*np.pi*np.arange(n)/n
    zs = np.linspace(z0, z1, rings)
    v = np.vstack([np.c_[radius*np.cos(a), radius*np.sin(a), np.full(n, z)] for z in zs]
                  + [[[0, 0, z0]], [[0, 0, z1]]])
    f = []
    for r in range(rings - 1):
        for i in range(n):
            a0, a1, b0, b1 = r*n+i, r*n+(i+1) % n, (r+1)*n+i, (r+1)*n+(i+1) % n
            f += [[a0, a1, b1], [a0, b1, b0]]
    bottom, top = len(v) - 2, len(v) - 1
    f += [[bottom, (i+1) % n, i] for i in range(n)]
    f += [[top, (rings-1)*n+i, (rings-1)*n+(i+1) % n] for i in range(n)]
    return v, np.array(f)


class HeadSeatTests(unittest.TestCase):
    """Шея-цилиндр r = 5 см от 0 до 25 см и голова-сфера r = 10 см с центром на 32 см."""

    def setUp(self):
        neck, neck_f = cylinder(5., 0., 25.)
        head, head_f = icosphere(10., (0, 0, 32.))
        self.dense = dict(vertices_cm=np.r_[neck, head], faces=np.r_[neck_f, head_f + len(neck)])
        self.rig = dict(labels=['neck01', 'neck02', 'neck03', 'head'],
                        heads=np.array([[0, 0, 2.], [0, 0, 20.], [0, 0, 26.], [0, 0, 27.]]))
        mh, mh_f = icosphere(8., (0, 0, 100.))
        self.cut = 94.
        clipped = neck_seam._clip(mh, mh_f, self.cut - mh[:, 2], np.zeros((len(mh_f), 3, 2)))
        self.mira = clipped[0]
        self.head = (clipped[0], clipped[1], None, None, None, None, None, {})

    def place(self, rig=None, **args):
        info = {}
        scale, shift = fit_mira.place(self.dense, rig or self.rig, self.mira, self.cut, mode='volume',
                                      head=self.head, report=info, **args)
        return scale, shift, info

    def test_factor_multiplies_scale(self):
        base, _, info = self.place()
        bigger, _, more = self.place(factor=1.1)
        self.assertAlmostEqual(bigger, base*1.1)
        self.assertEqual(more['factor'], 1.1)
        self.assertAlmostEqual(more['volume_scale'], info['volume_scale'])

    def test_crown_seat_keeps_anny_height(self):
        scale, shift, info = self.place(factor=1.1, seat='crown')
        self.assertAlmostEqual(scale*self.mira[:, 2].max() + shift[2], 42., places=4)
        self.assertAlmostEqual(info['crown_cm'], info['anny_crown_cm'])
        self.assertTrue(2. < info['seam_cm'] < 26.)
        self.assertAlmostEqual(info['section_ratio'], 1., delta=.01)
        self.assertAlmostEqual(info['seam_shift_cm'], info['seam_cm'] - (.8*20 + .2*2))
        self.assertAlmostEqual(info['neck_cm'], info['seam_cm'] - 2.)
        _, lower, short = self.place(factor=1.1, seat='crown', neck_offset_cm=-1.)
        self.assertAlmostEqual(lower[2] - shift[2], -1.)
        self.assertAlmostEqual(short['seam_cm'], info['seam_cm'] - 1.)

    def test_seam_outside_neck_is_rejected(self):
        with self.assertRaises(ValueError):
            self.place(factor=1.1, seat='crown', neck_offset_cm=-30.)
        with self.assertRaises(ValueError):
            self.place(seat='hips')
        # Граница сверху — neck03, а не кость head.
        with self.assertRaisesRegex(ValueError, 'вне шеи'):
            self.place(factor=1.1, seat='crown', neck_offset_cm=4.6)

    def test_wide_section_above_old_cut_is_rejected(self):
        # На 25,5 см сечение проходит по сфере-голове r ≈ 7,6 см, а не по шее r = 5 см.
        _, _, info = self.place(factor=1.1, seat='crown')
        with self.assertRaisesRegex(ValueError, 'челюсть'):
            self.place(factor=1.1, seat='crown', neck_offset_cm=25.5 - info['seam_cm'])

    def test_legacy_neck_seat_is_unchanged(self):
        scale, shift, info = self.place()
        self.assertEqual(info['seat'], 'neck')
        self.assertAlmostEqual(info['seam_cm'], .8*20 + .2*2)
        self.assertAlmostEqual(info['seam_shift_cm'], 0.)

    def test_chin_must_clear_clavicles(self):
        _, _, info = self.place(factor=1.1, seat='crown')
        self.assertNotIn('chin_cm', info)
        rig = dict(labels=self.rig['labels'] + ['clavicle.L', 'clavicle.R'],
                   heads=np.r_[self.rig['heads'], [[3, 0, 0.], [-3, 0, 0.]]])
        _, _, info = self.place(rig, factor=1.1, seat='crown')
        # Нижняя точка сферы MetaHuman за контуром шеи лежит чуть выше шва.
        self.assertTrue(info['seam_cm'] < info['chin_cm'] < info['seam_cm'] + 3)
        self.assertAlmostEqual(info['chin_clearance_cm'], info['chin_cm'])
        rig['heads'][-2:, 2] = info['chin_cm'] - 1.
        with self.assertRaisesRegex(ValueError, 'ключиц'):
            self.place(rig, factor=1.1, seat='crown')


if __name__ == '__main__':
    unittest.main()
