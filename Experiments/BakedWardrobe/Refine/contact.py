"""Separate clearance from tissue depth. Run in Blender with the P1 utilities."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Slide'))
from model import Model, table, norm
from common import read_body, skinner
from start import tree, pairs, place, wrapped, normals, release


def deeper(m,raw):
    # Same transverse activation and two smoothing passes as P1, using the
    # existing deep anatomical budget, measured from uncompressed skin.
    v=raw['vertices_cm']
    tri=m.tri
    cap=release.caps(m.top)[1]
    ref=tree(m.shirt,m.g.tri)
    w=np.zeros_like(v)
    np.add.at(w,tri.ravel(),np.repeat(normals(v,tri),3,axis=0))
    w /= np.maximum(norm(w)[:,None],1e-10)
    strain=np.clip((m.g.stretch(m.shirt)[:,0]-1)*6,0,1)
    depth=np.zeros(len(v))
    for i in np.flatnonzero(cap):
        pt,n,face,dist=ref.find_nearest(tuple(v[i]),1.3)
        if pt is not None and np.dot(w[i],n)>0:
            depth[i]=cap[i]*.86*strain[face]*np.clip((1.3-dist)/.6,0,1)
    a,b=np.concatenate([tri[:,[i,i-1]] for i in range(3)]).T
    for ratio in (.48,.35):
        depth+=ratio*(np.bincount(a,weights=depth[b],minlength=len(v))/np.bincount(a).clip(1)-depth)
    return v-np.maximum(norm(m.rest-v),np.minimum(depth,cap))[:,None]*w


def check(p,a,o,z,k):
    m=Model(p,a,k)
    _,raw=read_body(p/k)
    deep=deeper(m,raw)
    np.save(z/f'{k}_deep.npy',deep)
    rows=[]
    for label,v in [('fixed',m.rest),('deep',deep)]:
        move=skinner(m.top,v)
        for i in (0,6,8):
            pose=m.pose(0,113*i/8)
            skin=move(pose)
            body=tree(skin,m.tri)
            shirt=np.load(o/f'{k}_raise_0/shapes.npy')[i]
            ref=m.skin(pose)
            new=len(pairs(body,m.tri)-pairs(tree(ref,m.tri),m.tri))
            flip=int(((normals(skin,m.tri)*normals(ref,m.tri)).sum(1)<=0).sum())
            for mode,x in [('source',shirt),('finish',place(z,m.g,skin[m.tri].copy(),shirt.copy(),True))]:
                mesh=tree(x,m.g.tri)
                peak,over,edges=m.g.limits(x)
                r=dict(body=k,skin=label,key=i,mode=mode,ratio=round(peak,6),over=over,edges=edges,
                       hits=len(body.overlap(mesh)),folds=len(pairs(mesh,m.g.tri)),wrap=wrapped(m.g,x,m.joints(pose)),
                       skin_pairs=new,flips=flip,depth=round(norm(v-raw['vertices_cm']).max()*10,2),
                       shift95=round(np.percentile(norm(x-shirt),95)*10,2))
                rows.append(r)
                print(*r.values(),flush=True)
    table(z/f'{k}_contact.csv',rows)

if __name__=='__main__':
    *args,k=sys.argv[sys.argv.index('--')+1:]
    check(*map(Path,args),k)
