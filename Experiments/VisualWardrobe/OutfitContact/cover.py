"""A single closed collision surface through the fitted inner garment."""
from pathlib import Path
import sys
import shutil
from scipy.spatial import cKDTree
import numpy as np
from catalog import view, rigs, SETTLE, garment, item, patterns, COUNT, belt, SEG
from inputs import Geometry, previous
from tracks import save
from model import field


class Cover:
    def __init__(self,rig,top):
        f=rig['faces']
        # Preserve vertex IDs and ignore remote skin (arms raised over the chest).
        ids=rig['indices'][np.arange(len(rig['indices'])),rig['weights'].argmax(1)]
        labels=rig['labels'][ids]
        active=np.logical_or.reduce([np.char.startswith(labels,k) for k in
                                      ['spine','pelvis','shoulder','neck','upperarm','clavicle']])
        self.ids=np.where(active&(cKDTree(top).query(rig['vertices_cm']*10)[0]<75))[0]
        self.f=f[np.isin(f,self.ids).any(1)]
        self.smooth=field(rig['vertices_cm'][self.ids]*10,rig['vertices_cm'][self.ids]*10,10,4.)

    def __call__(self,x,top):
        a,b,c=x[self.f].transpose(1,0,2)
        normal=np.cross(b-a,c-a)
        n=np.zeros_like(x)
        for j in self.f.T:
            np.add.at(n,j,normal)
        n=n[self.ids]
        n/=np.maximum(1.e-9,np.linalg.norm(n,axis=1,keepdims=True))
        p=x[self.ids]
        d,ids=cKDTree(top).query(p,12)
        along=((top[ids]-p[:,None])*n[:,None]).sum(2)
        tangent=np.maximum(0,d*d-along*along)
        # Allow for unsampled gaps between vertices. Fade at the open hem.
        reach=np.clip((along+2.-.027*tangent).max(1),0.,22.)
        height=np.maximum(reach,self.smooth@reach)
        env=x.copy()
        env[self.ids]+=n*height[:,None]
        return env


def make(out,ax,pair,frames=None):
    code,b=pair.split('_')
    src=out/'prepared'/pair
    skin,top,guide=[np.load(src/(key+'.npy'),mmap_mode='r') for key in ['skin','top','outer']]
    rig=np.load(rigs/b/'rig.npz')
    t,_=item(patterns,'W09')
    g,mask=garment(ax,code,b)
    cover=Cover(rig,top[0])
    geo=Geometry(previous/'geometry.so',rig['faces'],g)
    check=Geometry(previous/'geometry.so',t['f'],g)
    batch=isinstance(frames,range)
    if batch:
        dst=out/'cover'/pair
        dst.mkdir(parents=True,exist_ok=True)

    for i in frames:
        x,y,q=[r[i].astype(float) for r in (skin,guide,top)]
        shell=cover(x,q)
        z=geo.correct(shell,y,g['work_ratio'])
        if batch:
            np.save(dst/f'{i}.npy',np.vstack((shell,z)).astype('f'))
        else:
            print(pair,i,'samples',len(cover.ids),'max',np.linalg.norm(shell-x,axis=1).max(),
                  'top/self',check.pairs(q,[y,z])[:,:2].tolist(),'body',geo.pairs(x,[z])[0,0],flush=True)
    print('cover',pair,flush=True)



def job(args):
    make(*args)


def prepare(out,ax):
    from concurrent.futures import ProcessPoolExecutor
    pending=[]
    for pair,n in [('W44_S',96),('W44_B',96),('W21_S',181)]:
        for lo in range(0,n,20):
            pending.append((out,ax,pair,range(lo,min(n,lo+20))))
    with ProcessPoolExecutor(max_workers=7) as pool:
        list(pool.map(job,pending))


if __name__=='__main__':
    out,ax=map(Path,sys.argv[1:3])
    if sys.argv[3:]:
        for pair in sys.argv[3:]:
            make(out,ax,pair,[0,42,90])
    else:
        prepare(out,ax)
