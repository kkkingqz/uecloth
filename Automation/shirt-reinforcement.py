"""Experimental slack tethers and an anti-fold strip in material coordinates."""
import struct,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
g=np.load(root/'shirt.npz')
links={}
for piece in g['pieces']:
    grid=g[piece]
    flat=g['flat'][grid]
    sleeve='_' in piece
    if sleeve and abs(flat[0,:,0].mean())>abs(flat[-1,:,0].mean()):
        grid=grid[::-1]
    def add(chart,n,mode,factor):
        x=g['flat'][chart]
        dist=np.linalg.norm(np.diff(x,axis=0),axis=-1)
        rest=np.lib.stride_tricks.sliding_window_view(dist,n,axis=0).sum(-1)*factor
        ids=g['weld'][chart]
        for a,b,r in zip(ids[:-n].flat,ids[n:].flat,rest.flat):
            key=(mode,min(a,b),max(a,b))
            assert a!=b and r>0
            links.setdefault(key,[]).append(r)
    add(grid,8,2 if sleeve else 1,1.05)
    if sleeve:
        add(grid[-7:],3,4,.92)
        add(grid[-7:].T,3,4,.92)
with (root/'reinforcement.bin').open('wb') as out:
    for key,values in sorted(links.items()):
        out.write(struct.pack('<iiif',*key,np.mean(values)))
