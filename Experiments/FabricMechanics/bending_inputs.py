"""01.5. Prescribed fixtures and paired comparisons, dimensions in cm."""
import struct

import numpy as np


def configure(folder, name, layout, x, limits, weights, drive, columns, envelope):
    kind = layout['fixture']
    mode = {'twist': 1, 'plates': 2, 'cylinder': 3}.get(kind, 0)
    (folder/(name+'.sample.fixture')).write_bytes(
        struct.pack('<iff', mode, layout['ratio'], layout['high']))
    row = np.arange(len(x))//columns
    if layout.get('load'):
        # Disjoint end grips. Do not use seam vertices in either grip.
        sign = -1 if layout['load']=='left' else 1
        side = sign*(np.arange(len(x))%columns-columns//2)
        limits[:] = 150
        limits[(row==0) & (side<0)] = 0
        weights[:] = 0
        loaded = (row==row.max()) & (side>0)
        weights[loaded] = 1/loaded.sum()
    if kind == 'biax':
        limits[:] = 150
        limits[len(x)//2] = 0
        weights[:] = 0
    if kind in ('sag', 'cylinder'):
        x[:, 1], x[:, 2] = x[0, 1] + x[0, 2] - x[:, 2], x[0, 2]
        limits[:] = 150
        pins = row == row.max()//2 if kind == 'cylinder' else row <= row.max()//8
        limits[pins] = 0
    if kind in ('twist', 'crush', 'plates'):
        limits[-columns:] = 0
        weights[:] = 0
        weights[-columns:] = 1
        drive[:, 1] = envelope*(np.pi/2*layout['direction'] if kind == 'twist' else 6.)
    if layout.get('recover'):
        drive[180:] = 0
    if layout['seed_mm']:
        placed = x.copy()
        offset = layout['seed_mm']*.1*np.sin(np.pi*row/row.max())
        placed[(row>0) & (row<row.max()), 1] += offset[(row>0) & (row<row.max())]
        (folder/(name+'.sample.fold')).write_bytes(struct.pack('<i', 0)+placed.astype('<f4').tobytes())


def prepare(folder, sample):
    def add(kind, profile, pitch=15, diag='slash', seed=None, sub=None, direction=1, repeats=1, recover=False):
        panel = kind in ('slide', 'plane')
        if seed is None:
            seed = .05 if kind in ('crush', 'plates') else 0
        sub = sub or 60//pitch
        bend = dict(soft=.05, normal=.25, stiff=.75, switch=.25)[profile]
        ratio = 1-2*np.arcsin(pitch/50)/np.pi if profile == 'switch' else 0
        layout = dict(fixture=kind, profile=profile, diagonal=diag, seed_mm=seed,
                      direction=direction, ratio=ratio, high=.75 if ratio else bend)
        name = f'{kind}_{profile}_{pitch}mm_s{sub:02}_{diag}_{seed:+.2f}'+('_reverse' if direction < 0 else '')
        if recover:
            layout['recover'] = True
            name += '_recover'
        sample(folder, name, bend=bend, gravity=kind in ('sag','cylinder'), layout=layout,
               probe={'slide':6,'plane':7}.get(kind,1), sub=sub, cells=(120 if panel else 60)//pitch,
               angle=-45 if panel else 0, weft=1.25 if panel else 100, bias=.5 if panel else 40,
               force=.004 if panel else 0, clock=dict(hz=60,drive_hz=60,repeats=repeats))

    for kind in ('sag', 'crush', 'plates', 'twist', 'cylinder'):
        for profile in ('normal', 'stiff', 'switch'):
            for pitch in (15, 10):
                add(kind, profile, pitch, repeats=3 if (kind,profile,pitch)==('crush','normal',15) else 1)
            add(kind, profile, diag='check')
        add(kind, 'soft')
        add(kind, 'normal', sub=6)
        if kind == 'twist':
            add(kind, 'normal', direction=-1)
    for kind in ('crush','plates'):
        for seed in (0,-.05):
            add(kind, 'normal', seed=seed)
    for profile in ('normal','soft','stiff','switch'):
        for diag in ('check','other'):
            for seed in (0,.05,-.05):
                add('slide', profile, diag=diag, seed=seed,
                    repeats=3 if profile=='normal' and seed==0 else 1)
        add('plane',profile,diag='check')
        add('slide',profile,10,'check')
    for kind in ('crush','plates','twist'):
        for profile in ('normal','stiff','switch'):
            add(kind, profile, recover=True)
