"""Paired comparison on the very same garment and body samples, without re-solving cloth."""
from measure_boundary import (Path,sys,Track,ProcessPoolExecutor,np,view,take,save,
                              SETTLE,EVENTS,MOTION,strain,dot,length)
from cloth_filter import Surface
from functools import lru_cache
from time import perf_counter


@lru_cache(maxsize=3)
def model(ax,pair):
    return Surface(Track(ax,pair[:3],pair[-1],MOTION[pair[:3]]))


@lru_cache(maxsize=4)
def inputs(folder,pair,mode,preset,clip,n,nb):
    first=mode=='band'
    name=f'{pair}_{mode}_{preset}_{clip}'
    uid=pair+('_band' if first else '_renew'+preset)
    room=folder/('room' if first else 'second_room')
    data=view(room,uid,clip,n,nb)
    trace,shown=take(folder/('main' if first else 'second'),name,n)
    assert trace['restart'].sum()==1 and np.all(trace['step']==np.arange(len(trace)))
    assert trace['pin_mm'].max()==trace['proxy_mm'].max()==0.
    return data,shown


def evaluate(job):
    out,h,ax,pair,mode,preset,clip,i=job
    s=model(ax,pair)
    t=s.tr
    m=t.m
    j=i+SETTLE
    a,shown=inputs(out if pair[-1]=='T' else h,pair,mode,preset,clip,len(m.guide),len(m.rest))
    x=a[j,:len(m.rest)].astype(float)*1000.
    g=a[j,len(m.rest):].astype(float)*1000.
    y=shown[j].astype(float)*1000.
    idx=i if clip=='move' else 0
    start=perf_counter()
    p=s.display(x,y,g)
    elapsed=(perf_counter()-start)*1000.
    p=(p*.001).astype('f').astype(float)*1000
    hit=m.geo.pairs(x,[y,p])
    delta=length(p-y)
    key=dict(pair=pair,mode=mode,preset=preset,clip=clip,frame=i)
    prefix=out/'stage'/('_'.join(map(str,key.values())))
    np.save(str(prefix)+'.npy',p.astype('f'))
    r=dict(**key,initial_body=hit[0,0],initial_self=hit[0,1],body=hit[1,0],self=hit[1,1],
           mean_mm=delta.mean(),max_mm=delta.max(),pin_mm=delta[t.pin].max(),
           source_stretch=(strain(t.g,y)/m.envelope).max(),stretch=(strain(t.g,p)/m.envelope).max(),
           over_pct=100*((strain(t.g,p)/m.envelope).max(1)>1).mean(),ms=elapsed)
    up=t.axis(idx)
    for k,v in [('raw',y),('new',p)]:
        shift=dot(v-t.y[idx],up)
        for side in ('front','back'):
            r[k+'_'+side]=shift[t.zones[side]].mean()
    if i in EVENTS[pair[:3]] or hit[1,:2].any():
        r['min_gap_mm']=m.geo.closest(x,p)[0].min()
        for k,v in [('raw',y),('new',p)]:
            d=m.geo.closest(v,x[m.ids],m.geo.t)[0]
            r[k+'_near_pct']=100*(abs(d[m.core])<=5).mean()
    else:
        r.update(min_gap_mm='',raw_near_pct='',new_near_pct='')
    save(prefix.with_suffix(".csv"),[r])
    if hit[1,:2].any():
        print(*key.values(),*hit[1,:2],flush=True)
    return r


def jobs(out,h,ax,group):
    for b in ('SB' if group!='third' else 'T'):
        for c in ('W44','W21'):
            for preset in ('normal','drop'):
                for clip in ('move','rest'):
                    events=EVENTS[c]
                    frames=range(events[-1]+1) if clip=='move' else events
                    for i in frames:
                        yield out,h,ax,c+'_'+b,'renew' if group=='feedback' else 'band',preset,clip,i


def run(out,h,ax,group):
    pending=list(jobs(out,h,ax,group))
    with ProcessPoolExecutor(max_workers=14) as pool:
        result=list(pool.map(evaluate,pending,chunksize=4))
    save(out/'metrics'/(group+'.csv'),result)
    print('complete',group,len(result))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]),sys.argv[4])
