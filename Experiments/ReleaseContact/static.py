"""Supplement the original eight static cases. Each input has its own original geometry."""
import sys,csv,hashlib,ctypes as ct
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'GarmentRelease'))
from analyze import norm,unit
# Reuse the exact previous winding / BVH checks without running the earlier series.
def tree(x,t):return BVHTree.FromPolygons(x.tolist(),t.tolist(),all_triangles=True)
def pairs(m,t):return {(i,j) for i,j in m.overlap(m) if i<j and not set(t[i]).intersection(t[j])}
def normal(x,t):
    a,b,c=x[t].transpose(1,0,2)
    return np.cross(b-a,c-a)
def winding(q,axis):
    u=q-(q@axis)[:,None]*axis
    v=np.roll(u,-1,axis=0)
    return abs(round(np.arctan2(np.cross(u,v)@axis,(u*v).sum(1)).sum()/(2*np.pi)))
def wraps(g,x,j):
    p=g['panels']
    edge=np.stack([p.ravel(),np.roll(p,-1,1).ravel()],axis=1)
    e=g['idx'][edge[np.isclose(g['uv'][edge,1],g['uv'][:,1].max()).all(1)]]
    a,b=map(set,e.T)
    if a!=b:e=np.vstack([e,[(b-a).pop(),(a-b).pop()]])
    u,v=x[e].transpose(1,0,2)-j['spine04']
    if abs(round(np.arctan2(np.cross(u,v)[:,2],(u[:,:2]*v[:,:2]).sum(1)).sum()/(2*np.pi)))!=1:return False
    if winding(x[g['neck']]-j['neck01'],np.array([0.,0.,1.]))!=1:return False
    for name,side in [('left','L'),('right','R')]:
        a=j['wrist.'+side]
        if winding(x[g[name]]-a,unit(a-j['lowerarm01.'+side]))!=1:return False
    return True

fix,held,previous,d=map(Path,sys.argv[sys.argv.index('--')+1:])
records=list(csv.DictReader((previous/'pre.csv').open()))
fn=ct.CDLL(str(d/'samples.so')).place_directional
I,P=ct.c_int,ct.c_void_p
fn.argtypes=[I,P,I,P,I,P,P,ct.c_double,I,I,P,P,I,P,P]
fn.restype=ct.c_double
def check(name,r):
    av=Path(r['avatar'])
    top=np.load(av/'topology.npz')
    body=np.load(av/'A.npz')
    v=body['vertices_cm'].astype(float)
    t=top['faces']
    j=dict(zip(top['labels'],body['bone_heads_cm']))
    hard=tree(v,t)
    base=pairs(hard,t)
    n=normal(v,t)
    g=dict(np.load(fix/(name.split('_')[0]+'.npz')))
    tri=g['tri']
    uv=g['uv'][g['panels']]
    inv=np.linalg.inv(uv[:,1:]-uv[:,:1])
    start=np.load(held/name/'start.npz')
    targets=start['targets']
    edges,cap,grad,support=[g[k] for k in ('edges','cap','gradient','support')]
    for level in [0,1,2]:
        for rep in [1,2,3]:
            if level:
                ref=np.load(previous/f'{name}_{level}_{rep}.npz')
                skin=ref['skin']
                old=ref['x']
            else:
                skin=v
                old=(np.load(held/name/f'search_{rep}.npy').astype(float)*.01).astype('f').astype(float)*100
            surf=tree(skin,t)
            new=len(pairs(surf,t)-base)
            flip=int(((normal(skin,t)*n).sum(1)<0).sum())
            y=np.ascontiguousarray(skin[t])
            x=start['x'].copy()
            fn(len(y),y.ctypes.data,len(x),x.ctypes.data,len(edges),edges.ctypes.data,cap.ctypes.data,.30,1560,
               len(support),support.ctypes.data,targets.ctypes.data,len(tri),tri.ctypes.data,grad.ctypes.data)
            x=(x*.01).astype('f').astype(float)*100
            assert np.isfinite(x).all()
            def limits(q):
                return max((norm(inv@(q[tri[:,1:]]-q[tri[:,:1]]))/g['scale']).max(),
                           (norm(q[edges[:,1]]-q[edges[:,0]])/cap).max())
            mesh=tree(x,tri)
            peak=limits(x)
            fold=len(pairs(mesh,tri))
            count=len(surf.overlap(mesh))
            clear=peak<=1 and not (count or fold) and wraps(g,x,j)
            np.save(d/f'{name}_{level}_{rep}.npy',x)
            row=dict(case=name,level=level,rep=rep,old_peak=limits(old),old_hits=len(surf.overlap(tree(old,tri))),
                     peak=peak,hits=count,fold=fold,new_skin=new,flip=flip,cloth=int(clear),ok=int(clear and not (new or flip)),
                     rigid_hits=len(hard.overlap(mesh)),sha256=hashlib.sha256(x).hexdigest())
            print(name,level,rep,round(peak,4),count,fold,row['ok'],flush=True)
            yield row
with (d/'static.csv').open('w') as f:
    w=None
    for r in csv.DictReader((fix/'inputs.csv').open()):
        name=r['garment']+r['size']+'_'+r['id']
        if name not in {s['case'] for s in records}:continue
        for row in check(name,r):
            if not w:
                w=csv.DictWriter(f,list(row),lineterminator='\n')
                w.writeheader()
            w.writerow(row)
            f.flush()
