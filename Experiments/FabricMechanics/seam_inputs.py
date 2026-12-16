"""01.7. Two UV charts, one welded mesh. Lengths in cm, loads in N."""
import struct

import numpy as np

from limit_inputs import MODELS


def chart(folder,name,layout,uv,nx):
    along = layout['join']=='along'
    axis = 0 if along else 1
    cut = 3 if along else 12
    side = uv[:,:,axis].mean(axis=1)>cut
    if layout['join']!='plain':
        second = uv[side].copy()
        second[:, :, axis] -= cut
        second[:, :, 1-axis] *= layout['ratio_b']
        if layout['rotate']:
            second = second @ np.array([[0,1],[-1,0]])
        uv[side] = second+[30,30]
    if layout['mapped']:
        rows,cols = np.mgrid[:4*nx+1,:nx+1]
        d = cols-nx//2 if along else rows-2*nx
        a,b = [float(p=='B') for p in layout['panels']]
        mix = np.where(d<0,a,np.where(d>0,b,layout['shared']))
        mix.astype('<f4').tofile(folder/(name+'.sample.mix'))
    if layout['separate']:
        pair = np.array([.02 if p=='B' else .1 for p in layout['panels']])
        pair[side.astype(int)].astype('<f4').tofile(folder/(name+'.sample.caps'))


def prepare(folder,sample):
    def add(join,panels='AA',mn=16,fast=False,pitch=15,sub=None,shared=.5,rotate=False,
            separate=False,ratio=1,recover=False,reps=1,uniform_map=False,load=None,diag="slash"):
        sub = sub or 60//pitch
        same = panels[0]==panels[1]
        mapped = not same or uniform_map
        if same:
            shared = int(panels=='BB')
        for law in ('stock','hard','barrier'):
            name = (f'{join}_{panels}_{mn:02}mN_{pitch}mm_s{sub:02}'
                    +('_fast' if fast else '')+('_turn' if rotate else '')
                    +(f'_w{int(shared*100)}' if mapped else '')+('_two' if separate else '')
                    +(f'_width{round(60*ratio)}' if ratio!=1 else '')
                    +('_rest' if recover else '')+('_'+load if load else '')
                    +('_back' if diag=='back' else '')+'_'+law)
            layout = dict(fixture='pull',profile='normal',diagonal=diag,ratio=0,high=.25,
                          seed_mm=0,law_id=MODELS.index(law),law=law,onset=.05,gain=.25,
                          join=join,panels=panels,shared=shared,mapped=mapped,separate=separate,
                          rotate=rotate,ratio_b=ratio,recover=recover)
            if load:
                layout['load'] = load
            stiff = panels=='BB' and not mapped
            sample(folder,name,cells=60//pitch,angle=90,probe=1,sub=sub,cap=.1,force=mn/1000,
                   weft=100 if stiff else 1.25,bias=40 if stiff else .5,ramp=9 if fast else 45,
                   clock=dict(hz=60,drive_hz=60,repeats=reps,profile='split',recovery=recover),
                   layout=layout)
            (folder/(name+'.sample.law')).write_bytes(struct.pack('<iiff',layout['law_id'],0,.05,.25))

    for fast in (False,True):
        for panels in ('AA','BB'):
            add('plain',panels,fast=fast)
        for join in ('across','along'):
            for panels in ('AA','AB','BA'):
                add(join,panels,fast=fast,reps=3 if join=='across' and panels=='AB' else 1)
            add(join,'AB',fast=fast,separate=True)
        add('across',fast=fast,rotate=True)
    for join in ('across','along'):
        for mn in (0,4):
            add(join,'AB',mn)
        for shared in (0,1):
            add(join,'AB',shared=shared)
        add(join,'AB',sub=6)
        add(join,'AB',pitch=10)
        add(join,'AB',pitch=10,separate=True)
        add(join,'AB',fast=True,recover=True)
    for panels in ('AA','BB'):
        add('across',panels,uniform_map=True)
    for ratio in (.9,1.1):
        for mn in (0,16):
            add('across',mn=mn,ratio=ratio)

    for load in ('left','right'):
        add('along','AB',load=load)
        add('along','AB',4,load=load)
        add('along','AB',fast=True,load=load)
        add('along','AA',load=load)
        add('along','AB',pitch=10,load=load)
    add('along','BA',diag='back')
    add('along','AB',diag='back')
