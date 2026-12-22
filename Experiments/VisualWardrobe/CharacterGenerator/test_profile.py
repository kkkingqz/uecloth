import json
from pathlib import Path
import unittest

from profile_input import DEFAULTS, head_options, validate, with_defaults

LEGACY = json.loads(Path(__file__).with_name('example_legacy.json').read_text())
DIRECT = json.loads(Path(__file__).with_name('example.json').read_text())


class ProfileTests(unittest.TestCase):
    def test_existing_profile(self):
        data = {k: v for k, v in LEGACY.items() if k not in ('id', 'morphological_age', 'skin_seed')}
        p = validate(data, 'B')
        self.assertEqual((p['id'], p['morphological_age'], p['gender'], p['skin_seed']), ('B', 25, 1., 1729))

    def test_invalid(self):
        for change in [dict(id='../S'), dict(muscle=1.2), dict(weight=True), dict(height_cm=0),
                       dict(height_cm=float('nan')), dict(skin_seed=-1), dict(waist_mm=720),
                       dict(local_changes={'x': -2}), dict(head='New'), dict(heigth_cm=175),
                       dict(skin_resolution=2048), dict(skin_resolution=True), dict(skin_resolution='8192'),
                       dict(head_scale='mass'), dict(head_scale_factor=0.2), dict(head_scale_factor=True),
                       dict(neck_offset_cm=-15), dict(neck_offset_cm='1'), dict(head_seat='chin'),
                       dict(height_cm=1680), dict(height_cm=1.68), dict(morphological_age=250),
                       dict(waist_mm=72)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**LEGACY, **change}, 'D')

    def test_skin_and_head_options(self):
        p = validate({**LEGACY, 'skin_resolution': 4096, 'head_scale': 'height'}, 'D')
        self.assertEqual((p['skin_resolution'], p['head_scale']), (4096, 'height'))
        self.assertNotIn('skin_resolution', validate(LEGACY, 'D'))
        p = validate({**LEGACY, 'head_scale_factor': 1.2, 'neck_offset_cm': -1.5}, 'D')
        self.assertEqual((p['head_scale_factor'], p['neck_offset_cm']), (1.2, -1.5))

    def test_defaults_are_recorded(self):
        p = with_defaults(validate(LEGACY, 'D'))
        self.assertEqual({k: p[k] for k in DEFAULTS}, DEFAULTS)
        self.assertEqual(p['head_seat'], 'crown')
        p = with_defaults(validate({**LEGACY, 'head_seat': 'neck', 'head_scale_factor': 1}, 'D'))
        self.assertEqual((p['head_seat'], p['head_scale_factor']), ('neck', 1))
        self.assertEqual(validate(p, 'D'), p)

    def test_head_options_reach_place(self):
        profile = with_defaults(validate({**LEGACY, 'head_scale': 'height', 'head_scale_factor': 1.3,
                                          'head_seat': 'neck', 'neck_offset_cm': -2.}, 'D'))
        args = head_options(profile)
        self.assertEqual(args, dict(mode='height', factor=1.3, seat='neck', neck_offset_cm=-2.))
        self.assertFalse(set(DEFAULTS) & set(profile))
        self.assertEqual(head_options({}), dict(mode='volume', factor=1.1, seat='crown', neck_offset_cm=0.))

    def test_anny_profile(self):
        p = validate(DIRECT, 'Other')
        self.assertEqual(p, DIRECT)
        args = {k: DIRECT[k] for k in ('phenotype_kwargs', 'local_changes_kwargs')}
        p = validate(args, 'Ref')
        self.assertEqual(p['phenotype_kwargs'], args['phenotype_kwargs'])
        self.assertNotIn('morphological_age', p)
        self.assertNotIn('height_cm', p)

    def test_mixed_profile(self):
        p = validate(dict(LEGACY, model={'local_changes': 'all'},
                          phenotype_kwargs={'asian': .25}, local_changes_kwargs={'chin-width-incr': .2}), 'D')
        self.assertEqual(p['height_cm'], 168)
        self.assertEqual(p['phenotype_kwargs']['gender'], 1.)
        self.assertEqual(p['phenotype_kwargs']['weight'], LEGACY['weight'])
        self.assertEqual(p['phenotype_kwargs']['asian'], .25)
        self.assertEqual(p['local_changes_kwargs'], {**LEGACY['local_changes'], 'chin-width-incr': .2})
        self.assertEqual(validate(p, 'D'), p)

    def test_direct_defaults_and_limits(self):
        p = validate({'phenotype_kwargs': {'height': 0, 'age': 1}}, 'Sparse')
        self.assertEqual(p['phenotype_kwargs'], {'height': 0., 'age': 1.})
        p = validate({'phenotype_kwargs': {'weight': 1.1},
                      'model': {'extrapolate_phenotypes': True}}, 'Extra')
        self.assertEqual(p['phenotype_kwargs']['weight'], 1.1)

    def test_conflicting_channels(self):
        for extra in [dict(height_cm=168), dict(morphological_age=25), dict(weight=.48),
                      dict(local_changes={'measure-waist-circ-incr': 0}), dict(waist_mm=720)]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate({**DIRECT, **extra}, 'D')

    def test_invalid_anny_input(self):
        for change in [dict(phenotype_kwargs=4), dict(local_changes_kwargs=[]),
                       dict(phenotype_kwargs={'age': 25}), dict(phenotype_kwargs={'weight': False}),
                       dict(phenotype_kwargs={'height': float('inf')}), dict(phenotype_kwargs={'heigth': .5}),
                       dict(local_changes_kwargs={'chin-width-incr': 2}),
                       dict(model=None), dict(model={'unknown': 1}), dict(model={'topology': 'smpl'}),
                       dict(model={'rig': 'anny'}), dict(model={'skinning_method': 'dqs'}),
                       dict(model={'phenotypes': 'default'}), dict(model={'local_changes': 'none'}),
                       dict(model={'local_changes': ['chin-width-incr']}),
                       dict(model={'phenotype_blendshapes': True}), dict(model={'extrapolate_phenotypes': 1})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**DIRECT, **change}, 'D')

    def test_waist(self):
        p = validate(dict(LEGACY, waist_mm=720, local_changes={}), 'D')
        self.assertEqual(p['waist_mm'], 720)


if __name__ == '__main__':
    unittest.main()
