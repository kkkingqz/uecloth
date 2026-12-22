"""Сборка кожи head_skin.generate с подменённым run_head: кеш запекания, место на диске, итог сборки."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image

import head_skin


class FakeRunHead:
    """Делает то же, что run_head, на уровне файлов: запекание, карты 4096, отчёт gen.py."""

    def __init__(self, report=None):
        self.baked = []
        self.report = report

    def __call__(self, log, *args, marker=None, **env):
        args = list(map(str, args))
        stage = Path(args[args.index('--bake-cache') + 1])
        out = Path(args[args.index('--out') + 1])
        res = int(args[args.index('--res') + 1])
        for r in sorted({res, 4096}):
            folder = stage / str(r)
            if not (folder / 'pos.npy').is_file():
                folder.mkdir()
                (folder / 'pos.npy').write_bytes(b'x')
                self.baked.append(r)
        if res != 4096:
            (out / str(res)).mkdir(exist_ok=True)
        for channel, mode in [('BaseColor', 'RGB'), ('Normal_DX', 'RGB'), ('Roughness', 'L')]:
            Image.new(mode, (4096, 4096)).save(out / f'Anny_Body_{channel}.png', compress_level=1)
        report = self.report or dict(resolution=res, body_only=True, tone=[175, 123, 99], bad_normals=0)
        (out / 'Anny_Body_report.json').write_text(json.dumps(report))
        log.write_text(marker + '\n')


class HeadSkinTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.kit = root / 'kit'
        (self.kit / 'Meshes').mkdir(parents=True)
        (self.kit / 'Meshes/Anny_S.glb').write_bytes(b'anny')
        self.out = root / 'out'
        self.out.mkdir()
        self.face = root / 'face.png'
        Image.new('RGB', (4096, 4096)).save(self.face, compress_level=1)
        patches = [mock.patch.dict(os.environ, TRP_SKIN_BAKE_CACHE=str(root / 'cache')),
                   mock.patch.object(head_skin, 'neck_table')]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def generate(self, run, resolution=8192):
        return head_skin.generate(run, self.kit, self.out, 'S', 1, 'Face', self.face, self.face, resolution)

    def test_bake_is_cached_between_runs(self):
        first = FakeRunHead()
        self.assertEqual(self.generate(first), [175, 123, 99])
        self.assertEqual(first.baked, [4096, 8192])
        self.assertFalse((self.out / '8192').exists())
        cache = next((Path(self.tmp.name) / 'cache').iterdir())
        self.assertEqual(sorted(p.name for p in cache.iterdir()), ['4096', '8192'])
        second = FakeRunHead()
        self.generate(second)
        self.assertEqual(second.baked, [])
        # Другая сетка — другой ключ кеша.
        (self.kit / 'Meshes/Anny_S.glb').write_bytes(b'other')
        third = FakeRunHead()
        self.generate(third, 4096)
        self.assertEqual(third.baked, [4096])

    def test_report_is_checked(self):
        for report in [dict(resolution=8192, body_only=True, tone=None, bad_normals=0),
                       dict(resolution=8192, body_only=True, tone=[1, 2, 3], bad_normals=5),
                       dict(resolution=4096, body_only=True, tone=[1, 2, 3], bad_normals=0)]:
            with self.subTest(report=report), self.assertRaises(ValueError):
                self.generate(FakeRunHead(report))

    def test_free_space_is_checked_before_start(self):
        run = FakeRunHead()
        usage = mock.Mock(return_value=mock.Mock(free=2**30))
        with mock.patch.object(head_skin.shutil, 'disk_usage', usage), \
                self.assertRaisesRegex(ValueError, 'свободного места'):
            self.generate(run)
        self.assertEqual(run.baked, [])


if __name__ == '__main__':
    unittest.main()
