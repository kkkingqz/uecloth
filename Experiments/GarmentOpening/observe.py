"""Check the saved states and bound the opening along a single displacement field."""
from mathutils.bvhtree import BVHTree
from pathlib import Path
import csv, sys, hashlib
import numpy as np
fix,run,d=map(Path,sys.argv[sys.argv.index('--')+1:])
rep=d.name[-1]
d.mkdir()
def tree(x,t):return BVHTree.FromPolygons(x.tolist(),t.tolist(),all_triangles=True)
def norm(x):return np.linalg.norm(x,axis=-1)
def unit(x):return x/norm(x)
def write(name,rows):
    with (d/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def turn(a,b,axis):
    a=a-(a@axis)[:,None]*axis
    b=b-(b@axis)[:,None]*axis
    return round(np.arctan2(np.cross(a,b)@axis,(a*b).sum(1)).sum()/(2*np.pi))
def interval(a,b):
    # Each row has ||a+t*(b-a)|| <= 1. Constant rows never restrict t unless invalid.
    v=b-a
    A=(v*v).sum(1)
    B=(a*v).sum(1)
    C=(a*a).sum(1)-1
    D=B*B-A*C
    if (D<0).any() or ((A==0)&(C>0)).any():return 1.,0.
    k=A>0
    r=np.sqrt(D[k])
    return max(0.,((-B[k]-r)/A[k]).max(initial=0.)),min(1.,((-B[k]+r)/A[k]).min(initial=1.))
def check(row):
    shirt=row['garment']=='simon'
    key=row['garment']+row['size']
    name=key+'_'+row['id']
    g=dict(np.load(fix/(key+'.npz')))
    av=Path(row['avatar'])
    top=np.load(av/'topology.npz')
    avatar=np.load(av/'A.npz')
    body=tree(avatar['vertices_cm'],top['faces'])
    joints=dict(zip(top['labels'],avatar['bone_heads_cm']))
    axes={'neck':(joints['neck01'],np.array([0.,0.,1.]))}
    for side,letter in [('left','L'),('right','R')]:
        pt=joints['wrist.'+letter]
        axes[side]=(pt,unit(pt-joints['lowerarm01.'+letter]))
    t,e,cap,p,uv=[g[k] for k in ['tri','edges','cap','panels','uv']]
    flat=uv[p]
    delta=flat[:,1:]-flat[:,:1]
    full_area=abs(np.linalg.det(delta)).sum()*np.prod(g['scale'])
    inv=np.linalg.inv(delta)/g['scale'][None,:,None]
    raw=np.stack([p.ravel(),np.roll(p,-1,1).ravel()],axis=1)
    hem=g['idx'][raw[np.isclose(uv[raw,1],uv[:,1].max()).all(1)]]
    if shirt:
        i,j=map(set,hem.T)
        hem=np.vstack((hem,[(j-i).pop(),(i-j).pop()]))
    assert sorted(hem[:,0])==sorted(hem[:,1])
    def vectors(x):
        J=inv@(x[t[:,1:]]-x[t[:,:1]])
        return np.vstack(((x[e[:,1]]-x[e[:,0]])/cap[:,None],J.reshape(-1,3)))
    start=np.load(run/name/'start.npz')['targets']
    search,opened=[np.load(run/name/f'{mode}_{rep}.npy').astype(float) for mode in ('search','open')]
    lo,hi=interval(vectors(search),vectors(opened))
    def test(mode,f):
        m=((search+f*(opened-search))*.01).astype('<f4')
        x=m.astype(float)*100
        lengths=norm(vectors(x))
        edge=lengths[:len(e)]
        weft,warp=lengths[len(e):].reshape(-1,2).T
        lens=edge*cap
        cloth=tree(x,t)
        hits=len(body.overlap(cloth))
        folds=sum(i<j and not set(t[i]).intersection(t[j]) for i,j in cloth.overlap(cloth))
        a,b,c=x[t].transpose(1,0,2)
        area=norm(np.cross(b-a,c-a))
        u,v=(inv@(x[t[:,1:]]-x[t[:,:1]])).transpose(1,0,2)
        shear=np.abs((u*v).sum(1))/np.maximum(norm(u)*norm(v),1e-30)
        h=x[hem]-joints['spine04']
        winding=abs(turn(h[:,0],h[:,1],axes['neck'][1]))
        rims=[]
        for k,(origin,axis) in axes.items():
            ids=g[k+'_edges']
            pts=x[g[k]]
            shift=pts-origin
            w=abs(turn(shift,np.roll(shift,-1,axis=0),axis))
            samples=np.vstack((pts,x[e[ids]].mean(1)))
            gap=np.array([body.find_nearest(tuple(q))[3] for q in samples])*10
            rims.append(dict(case=name,mode=mode,region=k,winding=w,mm=lens[ids].sum()*10,
                cap_mm=cap[ids].sum()*10,peak=edge[ids].max(),min_mm=min(gap),median_mm=np.median(gap),
                max_mm=max(gap),axial_mm=(shift.mean(0)@axis)*10))
        ok=int(lengths.max()<=1 and hits==folds==0 and area.min()>0 and winding==1 and all(q['winding']==1 for q in rims))
        data=dict(case=name,mode=mode,ok=ok,f=f,body=hits,self_pairs=folds,hem=winding,
            peak=lengths.max(),edge=edge.max(),seam=edge[g['seam']].max(),edge_over_mm=max(0.,max(lens-cap)*10),
            weft=weft.max(),warp=warp.max(),area_pct=area.sum()/full_area*100,
            shear_p95_deg=np.degrees(np.arcsin(min(1.,np.percentile(shear,95)))),
            shoulder_mm=max(norm(x[g['support']]-start))*10,sha256=hashlib.sha256(m).hexdigest())
        trace.append(data)
        return data,rims,m
    def save(state):
        data,rims,m=state
        results.append(data)
        openings.extend(rims)
        if data['ok']:
            path=d/(name+'_'+data['mode']+'.npz')
            np.savez(path,positions_m=m[g['idx']],welded_m=m)
            assert np.array_equal(np.load(path)['positions_m'],m[g['idx']])
    save(test('search',0.))
    save(test('open',1.))
    best=None
    if lo<=hi:
        above=hi
        for f in np.unique(np.r_[np.linspace(lo,hi,17),hi-(hi-lo)*.0001])[::-1]:
            candidate=test('bounded',f)
            if candidate[0]['ok']:
                best=candidate
                break
            above=f
        if best and above>f:
            for _ in range(7):
                mid=(above+f)*.5
                state=test('bounded',mid)
                if state[0]['ok']:best,f=state,mid
                else:above=mid
    if best:save(best)
    limits.append(dict(case=name,lo=lo,hi=hi,selected=best[0]['f'] if best else ''))
    print(name,lo,hi,limits[-1]['selected'],flush=True)
results,openings,trace,limits=[],[],[],[]
for r in csv.DictReader((fix/'inputs.csv').open()):
    if (run/(r['garment']+r['size']+'_'+r['id'])).exists():check(r)
for name,data in [('results',results),('openings',openings),('trace',trace),('limits',limits)]:write(name,data)
