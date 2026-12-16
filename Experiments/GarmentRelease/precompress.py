"""One static contact estimate on the eight held30 failures. No motion solver."""
import sys,csv,ctypes as ct,time,hashlib
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import caps,sha
from analyze import norm,unit
fixed,control,summary,d=map(Path,sys.argv[sys.argv.index('--')+1:])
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

def run(row,name):
    av=Path(row['avatar'])
    assert sha(av/'A.npz')==row['body_sha256'] and sha(av/'topology.npz')==row['topology_sha256']
    top=np.load(av/'topology.npz')
    body=np.load(av/'A.npz')
    v=np.asarray(body['vertices_cm'],float)
    j=dict(zip(top['labels'],body['bone_heads_cm']))
    t=top['faces']
    lim=caps(top)
    active=t[(lim[0][t]>0).any(1)]
    edges=np.unique(np.vstack([active[:,[i,i-1]] for i in range(3)]),axis=0)
    a,b=np.unique(np.vstack([edges,edges[:,::-1]]),axis=0).T
    count=np.bincount(a,minlength=len(v)).clip(1)
    n=normal(v,t)
    w=np.zeros_like(v)
    np.add.at(w,active.ravel(),np.repeat(normal(v,active),3,axis=0))
    w=unit(w)
    base=pairs(tree(v,t),t)
    g=dict(np.load(fixed/(name.split('_')[0]+'.npz')))
    tri=g['tri']
    flat=g['uv'][g['panels']]
    inv=np.linalg.inv(flat[:,1:]-flat[:,:1])
    def jac(x):return inv@(x[tri[:,1:]]-x[tri[:,:1]])
    raw=control/name
    start=np.load(raw/'start.npz')
    targets=start['targets']
    e,cap,grad,support=[g[k] for k in ('edges','cap','gradient','support')]
    assert all(z.flags.c_contiguous for z in (tri,targets,e,cap,grad,support))
    fit=ct.CDLL(str(control/'search.so')).place_directional
    I,P=ct.c_int,ct.c_void_p
    fit.argtypes=[I,P,I,P,I,P,P,ct.c_double,I,I,P,P,I,P,P]
    fit.restype=ct.c_double
    def stats(x,skin):
        m=tree(x,tri)
        local=norm(jac(x))/g['scale']
        peak=max(local.max(),(norm(x[e[:,1]]-x[e[:,0]])/cap).max())
        return float(peak),len(pairs(m,tri)),len(tree(skin,t).overlap(m))
    for rep in range(1,4):
        guide=np.load(raw/f'search_{rep}.npy').astype(float)
        before,fold,hits=stats(guide,v)
        assert before>1 or fold or hits
        ref=tree(guide,tri)
        strain=np.clip((np.linalg.svd(jac(guide),compute_uv=False)[:,0]-1)*6,0,1)
        pressure=np.zeros(len(v))
        through=np.zeros(len(v))
        for i in np.flatnonzero(lim[0]):
            p,h,k,dist=ref.find_nearest(tuple(v[i]),.85)
            if p is None or np.dot(w[i],h)<=0:continue
            weight=np.clip((.85-dist)/.48,0,1)
            through[i]=-np.dot(np.asarray(p)-v[i],w[i])*weight
            pressure[i]=weight*.86*strain[k]
        for level,depth in enumerate(lim,1):
            target=np.maximum(pressure*depth,through)
            for ratio in [.48,.35]:
                target+=ratio*(np.bincount(a,weights=target[b],minlength=len(v))/count-target)
            z=np.clip(np.maximum(target,through),0,depth)
            skin=v-z[:,None]*w
            new=len(pairs(tree(skin,t),t)-base)
            flip=int(((normal(skin,t)*n).sum(1)<0).sum())
            y=np.ascontiguousarray(skin[t])
            x=start['x'].copy()
            tic=time.monotonic()
            fit(len(y),y.ctypes.data,len(x),x.ctypes.data,len(e),e.ctypes.data,cap.ctypes.data,.30,1560,
                len(support),support.ctypes.data,targets.ctypes.data,len(tri),tri.ctypes.data,grad.ctypes.data)
            seconds=time.monotonic()-tic
            x=(x*.01).astype('f').astype(float)*100
            assert np.isfinite(x).all()
            peak,fabric,body_hits=stats(x,skin)
            inside=wraps(g,x,j)
            clear=peak<=1 and not (fabric or body_hits) and inside
            np.savez(d/f'{name}_{level}_{rep}.npz',x=x,skin=skin)
            result=dict(case=name,level=level,rep=rep,peak_before=before,self_before=fold,hits_before=hits,
                peak=peak,self_pairs=fabric,hits=body_hits,skin_new=new,flip=flip,wrapped=int(inside),cloth_ok=int(clear),
                indent_mm=z.max()*10,hash=hashlib.sha256(x.tobytes()+skin.tobytes()).hexdigest(),seconds=seconds)
            print(name,rep,level,round(peak,5),fabric,body_hits,new,flip,flush=True)
            yield result
unresolved={r['case'] for r in csv.DictReader(summary.open()) if not r['bounded']}
assert len(unresolved)==8
with (d/'pre.csv').open('w') as f:
    writer=None
    for r in csv.DictReader((fixed/'inputs.csv').open()):
        key=r['garment']+r['size']+'_'+r['id']
        if key not in unresolved:continue
        for result in run(r,key):
            if not writer:
                writer=csv.DictWriter(f,list(result),lineterminator='\n')
                writer.writeheader()
            writer.writerow(result)
            f.flush()
