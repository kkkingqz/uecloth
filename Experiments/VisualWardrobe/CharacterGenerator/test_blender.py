"""Проверка входов экспорта без установки UE и Blender."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import export_blender


class BlenderExportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.src = Path(directory.name)
        hashes = {}
        for filename in ['Face_1_Color.png', 'Face_1_Normal.png', 'Anny_Body_BaseColor.png',
                         'Anny_Body_Normal_DX.png', 'Anny_Body_Roughness.png', 'Anny_Test_1.bin', 'head.bin']:
            raw = filename.encode()
            (self.src / filename).write_bytes(raw)
            hashes[filename] = hashlib.sha256(raw).hexdigest()
        self.data = dict(profile=dict(id='Test_1'), sha256=hashes, surface='Anny_Test_1.bin',
                         body=dict(version=2403, fit={}), package=dict(grooms=dict(Hair={})),
                         editor=dict(verified=True))
        self.manifest = self.src / 'manifest.json'
        self.manifest.write_text(json.dumps(self.data))

    def test_no_hair_without_head_or_editor(self):
        (self.src / 'head.bin').unlink()
        with patch('export_blender.subprocess.run') as run:
            job = export_blender.plan(self.src, False)
            export_blender.prepare_cards(job, self.src)
            run.assert_not_called()
        self.assertEqual(job['face'], 'Face_1')
        self.assertEqual(job['cards'], {})
        with self.assertRaisesRegex(ValueError, 'head.bin'):
            export_blender.plan(self.src, True)

    def test_modified_map(self):
        (self.src / 'Face_1_Normal.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Face_1_Normal'):
            export_blender.plan(self.src, True)

    def test_unverified_package(self):
        self.data['editor'] = None
        self.manifest.write_text(json.dumps(self.data))
        with self.assertRaisesRegex(ValueError, 'проверка UE'):
            export_blender.plan(self.src, True)

    def test_legacy_profile(self):
        del self.data['package']
        self.data['editor'] = None
        self.manifest.write_text(json.dumps(self.data))
        self.assertEqual(export_blender.plan(self.src, True)['grooms'], {})


if __name__ == '__main__':
    unittest.main()
