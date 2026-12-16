"""01.3. Fixed synthetic profiles. Direction changes rotate UV only."""

PROFILES = dict(base=(100, 100, 40), stiff=(400, 400, 160), soft=(1.25, 1.25, .5),
                split=(100, 1.25, .5), swap=(1.25, 100, .5), locked=(100, 1.25, 40))
MAIN = ('base', 'stiff', 'soft', 'split')


def prepare(folder, sample):
    def pair(profile, mn, cells=4, sub=4, fast=False, repeats=1, recovery=False):
        warp, weft, bias = PROFILES[profile]
        for axis, angle in [('warp', 0), ('weft', 90)]:
            name = f'{profile}_{axis}_{mn:02}mN_grid{cells}_s{sub:02}'+('_fast' if fast else '')
            clock = dict(hz=60, drive_hz=60, repeats=repeats, profile=profile)
            if recovery:
                name += '_rest'
                clock['recovery'] = True
            sample(folder, name, force=mn/1000, angle=angle, warp=warp, weft=weft, bias=bias,
                   cells=cells, probe=1, sub=sub, clock=clock, ramp=9 if fast else 45)

    for profile in MAIN:
        for mn in (1, 4, 16):
            pair(profile, mn, repeats=3 if profile == 'split' and mn == 4 else 1)
        for cells, sub in [(6, 6), (4, 16), (4, 32)]:
            pair(profile, 4, cells, sub)
        if profile != 'stiff':
            pair(profile, 4, fast=True)
    for profile in ('soft', 'split'):
        pair(profile, 16, 6, 6)
    for mn in (1, 4, 16):
        pair('locked', mn)
    pair('swap', 4)
    pair('split', 0)

    for profile in ('soft', 'split'):
        pair(profile, 16, recovery=True)
        pair(profile, 4, fast=True, recovery=True)
        pair(profile, 4, sub=32, recovery=True)
    pair('locked', 4, cells=6, sub=6)
    pair('locked', 4, sub=32)
