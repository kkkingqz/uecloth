"""Generate sleeve motion weights and a continuous wrist travel map for Anny."""
from pathlib import Path
import sys, struct
import numpy as np

out=Path(sys.argv[1])
half=float(sys.argv[2])
assert 0<=half<=10
src=Path((out/'input.txt').read_text().strip())
names=np.load(src/'topology.npz')['labels'].tolist()
heads=np.load(out/'rig.npz')['heads']
g=np.load(out/'shirt.npz')
n,m=np.fromfile(out/'whole.bin','<i4',2)
body=np.memmap(out/'whole.bin',mode='r+',dtype='<f4',offset=8,shape=(int(n),4))
def smooth(x):
    t=np.clip(x,0,1)
    return t*t*(3-2*t)
entries={}
for side in ('L','R'):
    upper,lower,wrist=[names.index(k+'.'+side) for k in ('upperarm01','lowerarm01','wrist')]
    if half:
        axis=heads[wrist]-heads[lower]
        axis/=np.linalg.norm(axis)
        q=body[:,:3]-heads[wrist]
        along=q@axis
        mask=(abs(along)<half)&(np.linalg.norm(q-along[:,None]*axis,axis=1)<6)
        body[mask,3]=.5*smooth((half-along[mask])/(2*half))
        print(side,'wrist vertices',mask.sum(),'transition cm',2*half)
    # Fade in below the armhole. Blend upper and lower arm velocity across
    # the elbow of this 42-row cut, using one set of weights on sewn edges.
    for panel in ('front','back'):
        rows=g['weld'][g[side+'_'+panel]]
        assert len(rows)==42
        for i,row in enumerate(rows):
            if i==0: continue
            for j in row:
                item=(upper,lower,float(smooth((i-16)/10)),float(smooth(i/12)))
                assert entries.setdefault(int(j),item)==item
body.flush()
with (out/'sleeves.bin').open('wb') as f:
    for j,values in sorted(entries.items()):
        f.write(struct.pack('<iiiff',j,*values))
