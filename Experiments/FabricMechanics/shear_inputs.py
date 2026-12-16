"""01.4. Independent rotation of UV, reversal of load and triangulation."""
from tensile_inputs import PROFILES


def prepare(folder, sample):
    def add(profile, angle=0, diag='slash', mn=4, pitch=15, sub=None, strip=False, repeats=1,
            planar=False, reverse=False):
        warp, weft, bias = PROFILES[profile]
        n = (60 if strip else 120)//pitch
        sub = sub or 60//pitch
        kind = 'pull' if strip else 'plane' if planar else 'slide'
        layout = dict(profile=profile, diagonal=diag)
        name = f'{kind}_{profile}_{angle:+03}_{diag}_{mn:+03}mN_{pitch}mm_s{sub:02}'
        if reverse:
            name += '_reverse'
            layout['reverse'] = True
        sample(folder, name, cells=n, angle=angle, force=mn/1000, sub=sub, warp=warp, weft=weft,
               bias=bias, probe=1 if strip else 7 if planar else 6, clock=dict(hz=60, drive_hz=60, repeats=repeats),
               layout=layout)

    for profile in ('split', 'locked'):
        for diag in ('slash', 'back', 'check'):
            for angle in (0, 90, 45, -45):
                add(profile, angle, diag, repeats=3 if not angle and diag == 'slash' else 1)
                add(profile, angle, diag, strip=True)
            add(profile, diag=diag, mn=-4)
            add(profile, diag=diag, pitch=10)
            add(profile, diag=diag, sub=16)
        for mn in (1, 16, -16):
            add(profile, mn=mn)
    for profile in ('base', 'soft'):
        for angle in (0, 90, 45, -45):
            add(profile, angle)
        add(profile, diag='back')
    add('split', mn=0)
    add('swap', angle=90)

    # The in-plane controls isolate shear from out-of-plane buckling.
    for profile in ('split', 'locked'):
        for diag in ('slash', 'back', 'check'):
            for angle in (0, 45, -45):
                for mn in (-4, 4):
                    add(profile, angle, diag, mn, planar=True)
            add(profile, diag=diag, pitch=10, planar=True)
            add(profile, diag=diag, sub=16, planar=True)
        for mn in (1, 16, -16):
            add(profile, mn=mn, planar=True)
        for angle in (0, 45, -45):
            add(profile, angle, planar=True, reverse=True)
        add(profile, angle=90, planar=True)
        add(profile, angle=90, strip=True, reverse=True)
    add('split', mn=0, planar=True)

    # Check whether the benefit survives refinement or shifting the pattern.
    for profile in ('split', 'locked'):
        for diag in ('slash', 'back', 'check'):
            for angle in (45, -45):
                add(profile, angle, diag, pitch=10, planar=True)
                add(profile, angle, diag, sub=16, planar=True)
            add(profile, 90, diag, pitch=10, strip=True)
        for angle in (0, 45, -45):
            add(profile, angle, 'other', planar=True)
            add(profile, angle, 'other')
        add(profile, 90, 'other', strip=True)
