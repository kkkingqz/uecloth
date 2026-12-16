"""A single matched placement search across the frozen 80 cases and four stretch profiles."""
import csv,sys,time,json,hashlib,ctypes as ct,multiprocessing as mp
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0,'Experiments/GarmentOpening')
from run import setup,write
src,d=map(Path,sys.argv[1:])
profiles=json.loads((src/'fabrics.json').read_text())
def winding(a,b,u):
    u=u/np.linalg.norm(u)
    a=a-(a@u)[:,None]*u
    b=b-(b@u)[:,None]*u
    return abs(round(np.arctan2(np.cross(a,b)@u,(a*b).sum(1)).sum()/(2*np.pi)))

def run(row):
    k=row['garment']+row['size']+'_'+row['id']
    g,body,x,target=setup(src,row)
    av=Path(row['avatar'])
    top=np.load(av/'topology.npz')
    vertices=np.ascontiguousarray(np.load(av/'A.npz')['vertices_cm'],float)
    joints=dict(zip(top['labels'],np.load(av/'A.npz')['bone_heads_cm']))
    assert np.array_equal(vertices[top['faces']],body)
    faces=np.ascontiguousarray(top['faces'],'i')
    edges,tri,ids=[np.ascontiguousarray(g[j],'i') for j in ['edges','tri','support']]
    p,uv=g['panels'],g['uv']
    flat=uv[p]
    raw=np.stack([p.ravel(),np.roll(p,-1,1).ravel()],axis=1)
    e,ix=np.unique(np.sort(g['idx'][raw],axis=1),axis=0,return_inverse=True)
    assert np.array_equal(e,edges)
    hem=g['idx'][raw[np.isclose(uv[raw,1],uv[:,1].max()).all(1)]]
    if row['garment']=='simon':
        i,j=map(set,hem.T)
        hem=np.vstack((hem,[(j-i).pop(),(i-j).pop()]))
    assert sorted(hem[:,0])==sorted(hem[:,1])
    ptr,i=ct.c_void_p,ct.c_int
    fn=ct.CDLL(str(d/'search.so')).place_directional
    fn.argtypes=[i,ptr,i,ptr,i,ptr,ptr,ct.c_double,i,i,ptr,ptr,i,ptr,ptr]
    fn.restype=ct.c_double
    check=ct.CDLL(str(d/'crossings.so')).crossings
    check.argtypes=[i,ptr,ptr,i,ptr,ptr];check.restype=i
    out=[]
    for name,material in profiles.items():
        scale=1+np.array([material['across'],material['along']])
        cap=np.full(len(edges),np.inf)
        np.minimum.at(cap,ix.ravel(),np.linalg.norm((uv[raw[:,1]]-uv[raw[:,0]])*scale,axis=1))
        inv=np.linalg.inv(flat[:,1:]-flat[:,:1])/scale[None,:,None]
        grad=np.ascontiguousarray(np.concatenate([-inv.sum(2,keepdims=True),inv],axis=2))
        if np.array_equal(scale,g['scale']):
            assert abs(grad-g['gradient']).max()<1e-14 and np.array_equal(cap,g['cap'])
            grad=np.ascontiguousarray(g['gradient'])
        for rep in [1,2,3]:
            q=x.copy()
            start=time.monotonic()
            fn(len(body),body.ctypes.data,len(q),q.ctypes.data,len(e),edges.ctypes.data,cap.ctypes.data,.44,1560,
               len(ids),ids.ctypes.data,target.ctypes.data,len(tri),tri.ctypes.data,grad.ctypes.data)
            seconds=time.monotonic()-start
            saved=(q.astype('f').astype(float)*.01).astype('f')
            np.save(d/f'{k}_{name}_{rep}.npy',saved)
            q=saved.astype(float)*100
            assert np.isfinite(q).all()
            h=q[hem]-joints['spine04']
            axis=np.array([0.,0.,1.])
            rings=[winding(h[:,0],h[:,1],axis)]
            for region,bone in [('left','wrist.L'),('right','wrist.R'),('neck','neck01')]:
                a=q[g[region]]-joints[bone]
                rings.append(winding(a,np.roll(a,-1,axis=0),axis if region=='neck' else joints[bone]-joints['lowerarm01.'+bone[-1]]))
            a,b,c=q[tri].transpose(1,0,2)
            area=np.linalg.norm(np.cross(b-a,c-a),axis=1)
            ratio=np.linalg.norm(q[e[:,0]]-q[e[:,1]],axis=1)/cap
            weft,warp=np.linalg.norm(inv@(q[tri[:,1:]]-q[tri[:,:1]]),axis=-1).max(0)
            peak=max(weft,warp,ratio.max())
            hits=check(len(tri),q.ctypes.data,tri.ctypes.data,len(faces),vertices.ctypes.data,faces.ctypes.data)
            ok=int(hits==0 and peak<=1 and min(rings)==max(rings)==1 and area.min()>0)
            out.append(dict(case=k,material=name,rep=rep,ok=ok,peak=peak,edge=ratio.max(),seam=ratio[g['seam']].max(),
                weft=weft,warp=warp,pairs=hits,rings=sum(a==1 for a in rings),seconds=seconds,
                sha=hashlib.sha256(saved.tobytes()).hexdigest()))
    write(d/(k+'.csv'),out)
    return k,sum(r['ok'] for r in out)
if __name__=='__main__':
    data=list(csv.DictReader((src/'inputs.csv').open()))
    with ProcessPoolExecutor(6,mp_context=mp.get_context('fork')) as pool:
        for k,n in pool.map(run,data):print(k,n,flush=True)
