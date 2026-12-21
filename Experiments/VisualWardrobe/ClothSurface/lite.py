"""Compare guide-only clearance and an indexed subset of the current skin."""
from finish import (Path,sys,np,inputs,model,offset,adjust,SETTLE,EVENTS,save,strain,dot,
                    jobs,ProcessPoolExecutor,smooth)
from time import perf_counter
from scipy.spatial import cKDTree
from functools import lru_cache


@lru_cache(maxsize=4)
def patch(ax,out,h,b):
    """Cache only body vertex IDs selected at the start of the neutral fit."""
    s=model(ax,'W21_'+b)
    m=s.m
    data,_=inputs(out if b=='T' else h,'W21_'+b,'band','normal','rest',len(m.guide),len(m.rest))
    x=data[0,:len(m.rest)].astype(float)*1000
    g=data[0,len(m.rest):].astype(float)*1000
    return np.flatnonzero(cKDTree(g).query(x,distance_upper_bound=40)[0]<40)


def cheap(s,g,y,rot,delta,skin):
    if s.tr.code=='W21':
        rate=np.full((len(y),1),.7)
        rate[s.hem]=.04
        p=g+s.filter(y-g,24,rate)
    else:
        fair,line,span=s.skirt(y)
        k=smooth((390-span)/130.)*smooth((s.front+.05)/.65)*smooth((s.tr.g['height_mm'][:,None]+20.)/130.)
        p=fair+(line-fair)*k
        p+=(g-p)*smooth(1-s.t/.29)
    p=adjust(s,p,rot,delta)
    f=s.m.geo.t
    tri=g[f]
    normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    acc=np.zeros_like(g)
    for j in range(3):
        np.add.at(acc,f[:,j],normal)
    acc=s.filter(acc,3)
    acc/=np.maximum(1e-10,np.linalg.norm(acc,axis=1,keepdims=True))
    if np.mean(dot(g-g.mean(0),acc))<0:
        acc*=-1
    if skin is None:
        return p+acc*2.65
    # Four samples of the current skin. Penalise off-axis samples, and only
    # correct the active neighbourhood to avoid lifting distant free cloth.
    dist,index=cKDTree(skin).query(p,k=4)
    v=p[:,None]-skin[index]
    d=(acc[:,None]*v).sum(-1)
    gap=(d+.045*np.maximum(0,(v*v).sum(-1)-d*d)).min(1)
    push=np.maximum(0.,2.7-gap)*smooth((12-dist[:,0])/6)
    return p+acc*push.clip(max=6)[:,None]


def run(job):
    out,h,ax,pair,mode,preset,clip,i,local=job
    s=model(ax,pair)
    m=s.m
    t=s.tr
    j=i+SETTLE
    idx=i if clip=='move' else 0
    a,shown=inputs(out if pair[-1]=='T' else h,pair,mode,preset,clip,len(m.guide),len(m.rest))
    x=a[j,:len(m.rest)].astype(float)*1000.
    g=a[j,len(m.rest):].astype(float)*1000.
    y=shown[j].astype(float)*1000.
    delta=offset(out,pair) if t.code=='W21' else None
    selection=patch(ax,out,h,pair[-1]) if local else None
    start=perf_counter()
    p=cheap(s,g,y,t.t[idx,:,:,:3],delta,x[selection] if local else None)
    elapsed=1000*(perf_counter()-start)
    p=(p*.001).astype('f').astype(float)*1000.
    hit=m.geo.pairs(x,[p])[0]
    ratio=(strain(t.g,p)/m.envelope).max()
    shift=dot(p-t.y[idx],t.axis(idx))
    near=''
    if i in EVENTS[t.code]:
        d=m.geo.closest(p,x[m.ids],m.geo.t)[0]
        near=100*(abs(d[m.core])<=5).mean()
    return dict(pair=pair,mode=mode,preset=preset,clip=clip,frame=i,body=hit[0],self=hit[1],
                stretch=ratio,near_pct=near,ms=elapsed,front=shift[t.zones['front']].mean(),
                back=shift[t.zones['back']].mean())


if __name__=='__main__':
    out,h,ax=map(Path,sys.argv[1:4])
    local=sys.argv[4:]==['local']
    pending=[k+(local,) for group in ('primary','feedback','third') for k in jobs(out,h,ax,group)
             if k[3][:3]=='W21' or (not local and k[-1] in EVENTS['W44'])]
    with ProcessPoolExecutor(max_workers=14) as pool:
        rows=list(pool.map(run,pending,chunksize=6))
    save(out/'metrics'/('local.csv' if local else 'lite.csv'),rows)
    print(len(rows))
