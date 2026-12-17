"""A second start without a Blender Cloth drape, on exactly the same compressed body."""
from pathlib import Path
import sys
import torch
import numpy as np
from initial import adjust, inverse, sigma
from model import Model, norm, table
from shape import Probe, describe, edit


def direct(p,a,v,k,mode='direct'):
    torch.set_num_threads(1)
    m=Model(p,a,k)
    probe=Probe(v,m)
    source=np.load(a/'soft'/k/'compressed.npz')
    np.testing.assert_allclose(m.rest,source['skin'],atol=1e-8)
    seed=source['start']
    data=np.load(v/k/'input.npz')
    key=inverse(data['rest']*100,m.g.tri)
    base=edit(m,probe,m.rest,seed,seed) if mode=='relaxed' else seed
    x=list(adjust(m,probe,key,base))[-1]
    row=dict(body=k,start=mode,**describe(m,probe,m.rest,x,m.pose(0,0)),
             principal=round(sigma(x,m.g,key).max(),7),
             delta95=round(np.percentile(norm(x-seed),95)*10,4),
             delta_max=round(norm(x-seed).max()*10,4))
    assert not any(row[s] for s in ['hits','folds','over','edges']) and row['principal']<1.30
    np.save(v/k/(mode+'.npy'),x*.01)
    table(v/k/(mode+'.csv'),[row])

if __name__=='__main__':
    direct(*map(Path,sys.argv[1:4]),*sys.argv[4:])
