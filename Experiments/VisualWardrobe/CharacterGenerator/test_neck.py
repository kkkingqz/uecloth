"""Синтетический стык без зависимости от контента MetaHuman."""
import csv
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

import numpy as np

from Blender.geometry import surface
from head_skin import neck_table
import neck
from neck import project

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'MetaHumanHead'))
import fit_mira
from fit_mira import neck_seam


def tube(n, rx, ry, offset, levels):
    """Эллиптическая сетка с открытым первым и закрытым последним кольцом."""
    angle = 2*np.pi*np.arange(n)/n
    rings = [np.column_stack([rx*np.cos(angle), ry*np.sin(angle)+offset, np.full(n, z)])
             for z in levels]
    xyz = np.vstack([*rings, [0, offset, levels[-1]]])
    i = np.arange(n*(len(levels)-1))
    j = i//n*n + (i+1)%n
    k = np.arange(n) + len(i)
    faces = np.vstack([np.c_[i, j, i+n], np.c_[i+n, j, j+n],
                       np.c_[k, np.roll(k, -1), np.full(n, len(xyz)-1)]])
    return xyz, faces if levels[1] > levels[0] else faces[:, ::-1]


class NeckTests(unittest.TestCase):
    def test_band_stops_at_shoulders(self):
        # Шея r = 5 см от среза до −1 см, ниже резкий выход на плечи r = 15 см.
        n = 32
        xyz, faces = tube(n, .05, .05, 0., [0., -.005, -.01, -.02, -.025])
        xyz[3*n:5*n, :2] *= 3
        ring = np.arange(n)
        shoulder = np.all(np.isin(faces, np.arange(3*n, 5*n)), axis=1)
        _, _, used = neck.band(xyz, faces, ring, .036)
        self.assertTrue(used[:4*n].any())
        self.assertFalse(used[shoulder].any())
        limit = neck.RADIUS_LIMIT
        try:
            neck.RADIUS_LIMIT = 10.
            _, _, wide = neck.band(xyz, faces, ring, .036)
        finally:
            neck.RADIUS_LIMIT = limit
        self.assertTrue(wide[shoulder].any())

    def test_retries_cut_if_uv_projection_fails(self):
        # Синтетические контуры отличаются по длине и числу вершин.
        top, tri = tube(40, .040, .045, 0., [0., .04])
        body, faces = tube(32, .050, .053, 0., [.01, -.012, -.04, -.08])
        ids = np.arange(len(top))
        head = (top*100, tri, ids, ids, np.zeros(len(ids)), np.zeros((*tri.shape, 2)), None, {})
        mapping = Mock()
        mapping.extend.side_effect = lambda *args: args[-2]
        mapping.continue_neck.side_effect = [ValueError('ошибка UV'), dict(width_mm=36.)]
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            out = Path(tmp)
            (out/'Test').mkdir()
            np.savez(out/'Test/dense.npz', vertices_cm=100*body, faces=faces,
                     uv=np.zeros((len(body), 2)), uv_faces=faces)
            report = fit_mira.fit(out, out, 'Test', head, (1., np.zeros(3)), neck_mapping=mapping)
            self.assertEqual(mapping.continue_neck.call_count, 2)
            self.assertEqual(report['fit_method'], 'radial')
            self.assertEqual(report['cut_below_mm'], 5.)
            self.assertTrue((out/'Anny_Test.bin').is_file())

    def test_wide_asymmetric_neck_preserves_vertex_order(self):
        head, top = tube(80, .040, .045, 0., [0., .04])
        n = 96
        body, faces = tube(n, .060, .069, .007, [.01, -.006, -.016, -.026, -.05, -.08])
        angle = 2*np.pi*np.arange(n)/n
        body[n:2*n, 2] += .003*np.sin(5*angle)
        body[:3*n, 1] += np.tile(.006*np.cos(6*angle), 3)
        args = dict(min_edge_m=.001, falloff_m=.046)
        old = neck_seam.fit(body, faces, head, top, **args)
        self.assertGreater(old['report']['flipped_triangles'], 0)
        result = neck_seam.fit(body, faces, head, top, radial=True, **args)
        self.assertEqual(result['report']['flipped_triangles'], 0)
        self.assertEqual(result['report']['open_borders_after'], 1)
        np.testing.assert_array_equal(result['vertices'][result['border_vertices']], head[result['head_border']])
        ring = result['ring']
        source = (body[result['src_idx'][ring]]*result['src_w'][ring, :, None]).sum(1)
        before = neck_seam.cylindrical(source, result['frame'])
        after = neck_seam.cylindrical(result['vertices'][ring], result['frame'])
        np.testing.assert_allclose(before[0], after[0], atol=1e-12)
        np.testing.assert_allclose(np.exp(1j*before[1]), np.exp(1j*after[1]), atol=1e-12)

    def test_ray_interpolates_uv_on_nearest_surface(self):
        tri = np.array([[2., -1, 0], [2., 1, 0], [2., 0, 1]])
        vertices = np.concatenate([tri + [1, 0, 0], tri])
        uv = np.vstack([np.zeros((3, 2)), [[0, 0], [1, 0], [.5, 1]]])
        faces = np.arange(6).reshape(-1, 3)
        hits, mapped = project(vertices, faces, uv, np.array([[4., 0, .25]]), np.zeros(3))
        np.testing.assert_allclose(hits, [[2., 0, .25]])
        np.testing.assert_allclose(mapped, [[.5, .25]])
        with self.assertRaises(ValueError):
            project(vertices, faces, uv, np.array([[-1., 0, .25]]), np.zeros(3))

    def test_wide_material_keeps_two_calibration_edges(self):
        # Оба края стыка покрыты картой лица. Индекс позиции разделяет их однозначно.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'body.bin'
            csv_path = path.with_suffix('.csv')
            with path.open('wb') as f:
                np.array([0x3241524D, 0, 2, 180, 182, 3, 3], '<i4').tofile(f)
                np.array([0, 2, 1, 0, 1, 2], '<i4').tofile(f)
                np.zeros(6, '<f4').tofile(f)
                np.ones(6, '<f4').tofile(f)
                np.zeros(6, '<f4').tofile(f)
            neck_table(path, csv_path)
            with csv_path.open() as f:
                self.assertEqual([row['head_weight'] for row in csv.DictReader(f)], ['0', '1', '0'])

    def test_extended_band_in_blender(self):
        # Одна полоса геометрии, ещё одна полоса смешивания ниже неё.
        n = 180
        i = np.arange(n)
        j = (i+1) % n
        faces = np.vstack([np.c_[i, j, i+n], np.c_[i+n, j, j+n],
                           np.c_[i+n, j+n, i+2*n], np.c_[i+2*n, j+2*n, np.full(n, 3*n)]])
        corners = faces.size
        count = 3*n+1
        flags = np.zeros((corners, 2), '<f4')
        flags[:, 0] = np.where(faces.ravel() < n, 0., 1.)
        flags[6*n:9*n, 1] = 1
        fit = dict(points=count, triangles=len(faces), strip_triangles=n, neck_blend=dict(triangles=3*n))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'body.bin'
            with path.open('wb') as f:
                np.array([0x3241524D, 0, 2*n, n, count, corners, corners], '<i4').tofile(f)
                faces.astype('<i4').tofile(f)
                np.arange(corners, dtype='<i4').tofile(f)
                np.zeros(2*corners, '<f4').tofile(f)
                flags.tofile(f)
                f.write(bytes(64+20*2*n+12*count+12*(count-2*n)+8*corners))
            _, _, parts, *_ = surface(path, fit)
            np.testing.assert_array_equal(parts, [4]*(3*n)+[1]*n)


if __name__ == '__main__':
    unittest.main()
