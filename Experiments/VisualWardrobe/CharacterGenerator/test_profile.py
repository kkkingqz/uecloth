import json
from pathlib import Path
import unittest

from profile_input import validate

EXAMPLE = json.loads(Path(__file__).with_name('example.json').read_text())


class ProfileTests(unittest.TestCase):
    def test_existing_profile(self):
        data = {k: v for k, v in EXAMPLE.items() if k not in ('id', 'morphological_age', 'skin_seed')}
        p = validate(data, 'B')
        self.assertEqual((p['id'], p['morphological_age'], p['gender'], p['skin_seed']), ('B', 25, 1., 1729))

    def test_invalid(self):
        for change in [dict(id='../S'), dict(muscle=1.2), dict(weight=True), dict(height_cm=0),
                       dict(height_cm=float('nan')), dict(skin_seed=-1), dict(waist_mm=720),
                       dict(local_changes={'x': -2}), dict(head='New'), dict(heigth_cm=175)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**EXAMPLE, **change}, 'D')

    def test_waist(self):
        p = validate(dict(EXAMPLE, waist_mm=720, local_changes={}), 'D')
        self.assertEqual(p['waist_mm'], 720)


if __name__ == '__main__':
    unittest.main()
