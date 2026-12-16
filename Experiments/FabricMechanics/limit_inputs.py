"""Fixed contrasts for 01.6. No search or garment fitting."""
import struct

import numpy as np


MODELS = ('stock','hard','early','combined','barrier')


def prepare(folder, sample):
    def add(kind, mn=0, axis=0, pitch=15, sub=None, seed=0, switch=False, cap=10, fast=False, repeats=1):
        panel = kind in ('slide','plane','biax')
        loaded = panel or kind=='pull'
        cells = (120 if panel else 60)//pitch
        sub = sub or 60//pitch
        ratio = 1-2*np.arcsin(pitch/50)/np.pi if switch else 0
        clock = dict(hz=60, drive_hz=60, repeats=repeats)
        if kind=='pull' and axis in (0,90):
            clock['profile'] = 'split'
        for i, law in enumerate(MODELS):
            layout = dict(fixture=kind, profile='switch' if switch else 'normal',
                          diagonal='check' if axis==-45 else 'slash', seed_mm=seed,
                          ratio=ratio, high=.75 if switch else .25, law_id=i,
                          law=law, onset=cap/200, gain=.25)
            name = (f'{kind}_{axis:+03}_{mn:02}mN_{pitch}mm_s{sub:02}_{seed:+.2f}_'
                    +layout['profile']+f'_cap{cap:02}'+('_fast' if fast else '')+'_'+law)
            sample(folder, name, gravity=kind in ('sag','cylinder'), layout=layout,
                   probe={'slide':6,'plane':7}.get(kind,1), sub=sub, cells=cells,
                   angle=axis, weft=1.25 if loaded else 100, bias=.5 if loaded else 40,
                   force=mn/1000, clock=clock, cap=cap/100, ramp=9 if fast else 45)
            (folder/(name+'.sample.law')).write_bytes(struct.pack(
                '<iiff',i,cells+1 if kind=='biax' else 0,layout['onset'],layout['gain']))

    for mn in (1,4,8,16,32):
        add('pull',mn,90,repeats=3 if mn==16 else 1)
    for mn in (4,16,32):
        add('pull',mn)
    add('pull',16,45)
    add('pull',16,90,fast=True)
    add('pull',16,90,pitch=10)
    add('pull',16,90,sub=6)
    for cap in (5,15):
        add('pull',16,90,cap=cap)
    for mn in (4,16,32):
        add('biax',mn)
    for mn in (4,16):
        add('slide',mn)
    for switch in (False,True):
        for seed in (0,.05,-.05):
            add('slide',4,-45,seed=seed,switch=switch)
        add('plane',4,-45,switch=switch)
        for kind in ('crush','plates'):
            add(kind,pitch=10,seed=.05,switch=switch)
        add('sag',switch=switch)
    add('cylinder',pitch=10,repeats=3)
