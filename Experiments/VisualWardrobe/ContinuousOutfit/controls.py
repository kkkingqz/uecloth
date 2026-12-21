"""Compare the shared free-surface query to two independent V09.6.2 evaluations."""
from pathlib import Path
from types import SimpleNamespace
import sys
import numpy as np
from package_io import Package
from drive import Equipped
from fit_surface import snapshot,free_surface
from model import save
from metrics import source,peak,read

def check(cache,out):
    p=Package(cache)
    rig=p.get('body')
    ids=rig['gravity_ids']
    cells=[]
    poses=np.load(out/'whole.npy')
    np.testing.assert_array_equal(poses,np.concatenate([np.load(out/(s['key']+'.npy')) for s in read(out/'segments.csv')]))
    np.testing.assert_array_equal(poses[-90:],np.broadcast_to(poses[-91],poses[-90:].shape))
    for uid in ['W09_W44','W09_W21']:
        models=[Equipped(p,uid,k) for k in uid.split('_')]
        patch=np.unique(np.concatenate([m.ids for m in models]))
        raw=source(out/'W09_W44_joined',len(poses))
        for i in [0,90,144,198,251,252,270,285,300,389]:
            t=poses[i].astype(float)
            data=raw[i,1248:].astype(float).reshape(-1,3)*10
            base,g,s=np.split(data,[68558,68558+len(ids)])
            x=base.copy()
            x[ids]+=g
            d=np.zeros_like(x)
            d[ids]=s-g
            if not i:
                bias=x-models[0].rest
                noise=d.copy()
            x-=bias
            d-=noise
            pose=SimpleNamespace(step=i,matrix_cm=t,reset=i==0)
            shared=free_surface(models[-1],pose,x,d,patch)
            for m in models:
                k=m.step(pose,base,x,d)
                a,b,r=snapshot(m,pose,x,d,k)[3]
                u,v,q=snapshot(m,pose,x,d,k,shared=shared)
                np.testing.assert_array_equal(a,u)
                np.testing.assert_array_equal(b,v)
                assert r==q
                cells.append(dict(uid=uid,component=m.key,tick=i,body_mm=peak(a-u),guide_mm=peak(b-v)))
    save(out/'equivalence.csv',cells)
    print('Verified',len(cells),'paired evaluations')
if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
