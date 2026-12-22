"""Локальные проверки без запуска редактора или загрузки исходных персонажей."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

from package_head import assemble, describe
from Natasha.inputs import face_blocks
from neck import area, extend

SKIN = Path(__file__).resolve().parents[1] / 'SkinTexture'
sys.path[:0] = [str(SKIN / 'tools'), str(SKIN / 'MetaHumanHeads')]
import neckcsv
from underwear import paint


class PackageTests(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'renamed.mhpkg'
            for member, kind, valid in [('Hair/WI_Hair.uasset', 'Character', True),
                                        ('../file.uasset', 'Character', False),
                                        ('Hair/WI_Hair.uasset', 'CharacterAssembly', False)]:
                with self.subTest(member=member, kind=kind):
                    spec = dict(name='Face42', assetType=kind, assetData=dict(objectPath='/Game/Test/Face42.Face42'),
                                dependentPackages=['/Game/Test/Face42', '/Game/Test/Hair/WI_Hair'],
                                details=dict(numUniqueCharacters=1, bIsEditableCharacter=True, engineVersion='5.8'))
                    entries = ['Face42.uasset', member]
                    with zipfile.ZipFile(path, 'w') as f:
                        f.writestr('Manifest.json', json.dumps(spec))
                        f.writestr('FileList.json', json.dumps(dict(files=[dict(path=n) for n in entries])))
                        for name in entries:
                            f.writestr(name, b'asset')
                    if valid:
                        self.assertEqual(describe(path)['name'], 'Face42')
                    else:
                        with self.assertRaises(ValueError):
                            describe(path)

    def test_missing_bulk_table(self):
        with self.assertRaises(ValueError):
            face_blocks(b'\xb7\x75\x63\x62' * 20)

    def test_face_table_with_optional_body_dna(self):
        for has_body in (True, False):
            rows, buffers = bytearray(), bytearray()
            offsets = {}
            for index in range(13):
                if index == 3 and not has_body:
                    rows.extend(bytes(48))
                    continue
                token = bytes([index+1])*20
                rows.extend(token + struct.pack('<Q', 1) + bytes(20))
                offsets[index] = 13*48 + len(buffers)
                buffers.extend(b'\xb7\x75\x63\x62' + bytes(12) + struct.pack('>QQ', 1, 65)
                               + token + bytes(13))
            self.assertEqual(face_blocks(bytes(rows + buffers)), [offsets[4], offsets[8]])

    def test_failed_blueprint_reload_leaves_only_pending_plan(self):
        info = dict(profile=dict(id='Demo'), package=dict(name='MHC_Face', root='/Game/Faces'),
                    editor=dict(material='/Game/Output/M_Test'))
        with tempfile.TemporaryDirectory() as tmp, patch('package_head.stage') as stage:
            stage.side_effect = [None, RuntimeError('check failed')]
            folder = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, 'check failed'):
                assemble(folder, info)
            self.assertEqual([call.args[2] for call in stage.call_args_list], ['assemble', 'check'])
            self.assertNotIn('verified', info['editor'])
            self.assertTrue((folder / 'assembly.json').exists())
            self.assertFalse((folder / 'manifest.json').exists())

    def test_custom_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'Anny_Demo_168_NewFace.csv'
            path.write_text('anny_u,anny_v_down,head_u,head_v_down,head_weight\n.2,.4,.1,.5,1\n')
            table = neckcsv.load(str(path), np.zeros((10,10,3)))
            np.testing.assert_array_equal(table['w'], [1])
            path.write_text('')
            with self.assertRaises(ValueError):
                neckcsv.load(str(path), np.zeros((10,10,3)))

    def test_uv(self):
        # Нулевая площадь проекции. Два собственных угла должны остаться на месте.
        points = np.array([[.05,-.001,0],[.05,.001,0],[.05,0,-.003],[.05,0,.004],[-.05,0,0]])
        faces = np.array([[0,2,1]])
        uv = np.array([[[.49,.5],[.50,.53],[.51,.5]]])
        projected = np.array([[[.49,.5],[.51,.5],[.50,.5]]])
        result = extend(points, np.array([[0,1,3]]), faces, uv, np.array([0,1,4]), projected, 0)
        self.assertLess(area(result)[0], 0)
        np.testing.assert_allclose(result[0,:2], projected[0,:2])

    def test_opaque_fabric(self):
        pos = np.array([[[.092,.261,.191],[-.092,.261,.191],[.102,.46,-.01],
                         [0,0,.15],[.08,-.08,-.1],[0,.103,.158],[0,.47,.08]]], dtype='f')
        def run(value, coords):
            base = np.full_like(coords, value)
            normals = np.zeros_like(base)
            normals[...,2] = 1
            normals[...,0] = value
            rough = np.full(coords.shape[:2], value, dtype='f')
            paint(coords, np.ones_like(rough,dtype=bool), base, normals, rough, 4096)
            return np.concatenate((base, normals, rough[...,None]), axis=2)
        a, b = run(0, pos), run(1, pos)
        np.testing.assert_array_equal(a[:,:5], b[:,:5])
        np.testing.assert_array_equal(a[:,5:,0], 0)
        np.testing.assert_array_equal(b[:,5:,0], 1)
        np.testing.assert_allclose(np.linalg.norm(a[...,3:6], axis=2), 1, atol=1e-6)
        np.testing.assert_array_equal(a, np.concatenate([run(0,pos[:,:4]), run(0,pos[:,4:])], 1))


if __name__ == '__main__':
    unittest.main()
