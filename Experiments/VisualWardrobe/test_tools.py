"""Small isolated failures. Never modify archived inputs or the working tree."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import baseline
import session


class Checks(unittest.TestCase):
    def test_dependency_cycle(self):
        stages = session.read('stages.csv', 'id')
        stages['V00']['requires'] = 'V01'
        with self.assertRaisesRegex(ValueError, 'dependency'):
            session.verify(stages, session.read('modules.csv', 'module'))

    def test_duplicate_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'clips.csv'
            path.write_text('name,frames\nstand,61\nstand,121\n')
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                baseline.keyed(path, 'name')

    def test_changed_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = baseline.UPDATE / baseline.ARCHIVE
            file = root / rel
            file.parent.mkdir(parents=True)
            file.write_bytes(b'abc')
            manifest = root / 'files.csv'
            with patch.object(baseline, 'files', return_value=[rel]), \
                    patch.object(baseline, 'REPORT', root), \
                    patch.object(baseline, 'RELEASE', baseline.digest(file)):
                baseline.snapshot(root, manifest)
                with self.assertRaises(FileExistsError):
                    baseline.snapshot(root, manifest)
                for payload in (b'abd', b'ab'):
                    file.write_bytes(payload)
                    with self.assertRaisesRegex(ValueError, baseline.ARCHIVE):
                        baseline.verify_files(root, full=True)
                file.unlink()
                with self.assertRaises(FileNotFoundError):
                    baseline.verify_files(root, full=False)


if __name__ == '__main__':
    unittest.main()
