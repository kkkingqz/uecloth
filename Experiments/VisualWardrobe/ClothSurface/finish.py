"""Transfer the cached shoulder morph, smooth the compressed front and check the new skin."""
from evaluate import (model,inputs,Path,sys,np,save,length,strain,SETTLE,ProcessPoolExecutor,
                      jobs,dot,EVENTS,lru_cache)
from geometry import smooth
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'FitCapacity'))
from support import repair


@lru_cache(maxsize=3)
def offset(out,pair):
    return np.load(out/(pair+'_offset.npy'))


def adjust(s,p,rot,delta):
    if s.tr.code=='W21':
        mat=s.m.cloth@rot.astype(float).reshape(len(rot),9)
        p=p+np.einsum('ijk,ik->ij',mat.reshape(-1,3,3),delta)
    else:
        # Reduce local reversals across the transition out of the waistband.
        h=s.tr.g['height_mm'][:,None]
        w=.65*smooth(s.front/.6)*smooth((h+20)/65)*smooth((190-h)/70)
        p=s.filter(p,5,w)
    return p


def clearance(m,x,p):
    # Use both vertices and face interiors. Do not infer triangle clearance from vertices alone.
    f=m.geo.t
    center=p[f].mean(1)
    gap,ix,w=m.geo.closest(x,np.vstack([p,center]))
    d=np.vstack([p,center])-np.einsum('ij,ijk->ik',w,x[ix])
    push=d*(np.maximum(0.,1.7-gap)/np.where(abs(gap)>1.e-8,gap,1.))[:,None]
    add=push[:len(p)].copy()
    weight=(gap[:len(p)]<1.7).astype(float)
    active=gap[len(p):]<1.7
    vertices=f[active].ravel()
    np.add.at(add,vertices,np.repeat(push[len(p):][active],3,axis=0))
    np.add.at(weight,vertices,1.)
    return p+add/np.maximum(1.,weight)[:,None]


def finish(job):
    out,h,ax,pair,mode,preset,clip,i=job
    s=model(ax,pair)
    m=s.m
    t=s.tr
    j=i+SETTLE
    idx=i if clip=='move' else 0
    a,shown=inputs(out if pair[-1]=='T' else h,pair,mode,preset,clip,len(m.guide),len(m.rest))
    x=a[j,:len(m.rest)].astype(float)*1000.
    y=shown[j].astype(float)*1000.
    key=dict(pair=pair,mode=mode,preset=preset,clip=clip,frame=i)
    name='_'.join(map(str,key.values()))
    p=np.load(out/'stage'/(name+'.npy')).astype(float)
    delta=offset(out,pair) if t.code=='W21' else None
    q=clearance(m,x,adjust(s,p,t.t[idx,:,:,:3],delta))
    q=(q*.001).astype('f')
    q=q.astype(float)*1000.
    hit=m.geo.pairs(x,[q])[0]
    original=hit[0]
    lifted=0.
    if original:
        # V04.4 edge midpoints and centre of each intersecting triangle.
        fixed=(repair(m.geo,x,q)*.001).astype('f').astype(float)*1000.
        lifted=length(fixed-q).max()
        q=fixed
        hit=m.geo.pairs(x,[q])[0]
    np.save(out/'final'/(name+'.npy'),(q*.001).astype('f'))
    err=length(y-q)
    ratio=strain(t.g,q)/m.envelope
    shift=dot(q-t.y[idx],t.axis(idx))
    r=dict(**key,body=hit[0],self=hit[1],mean_mm=err.mean(),max_mm=err.max(),pin_mm=err[t.pin].max(),
           stretch=ratio.max(),over_pct=100*(ratio.max(1)>1).mean(),front=shift[t.zones['front']].mean(),
           back=shift[t.zones['back']].mean(),min_gap_mm='',near_pct='',before_repair=original,lift_mm=lifted)
    if i in EVENTS[t.code] or hit[:2].any():
        r['min_gap_mm']=m.geo.closest(x,q)[0].min()
        d=m.geo.closest(q,x[m.ids],m.geo.t)[0]
        r['near_pct']=100*(abs(d[m.core])<=5).mean()
    if hit[:2].any() or ratio.max()>1:
        print(name,*hit[:2],ratio.max(),flush=True)
    save(out/'final'/(name+'.csv'),[r])
    return r


if __name__=='__main__':
    out,h,ax=map(Path,sys.argv[1:4])
    groups=sys.argv[4:] or ['feedback','third','primary']
    pending=[job for group in groups for job in jobs(out,h,ax,group)]
    with ProcessPoolExecutor(max_workers=15) as pool:
        rows=list(pool.map(finish,pending,chunksize=5))
    save(out/'metrics/finished.csv',rows)
    print('finished',len(rows))
