"""One correction of material strain at equip time, transported with the clothing weights."""
from evaluate import model,inputs,Path,sys,np,save,length,strain,SETTLE,ProcessPoolExecutor
from envelope import project


def equip(job):
    out,h,ax,b=job
    pair='W21_'+b
    m=model(ax,pair).m
    data,_=inputs(out if b=='T' else h,pair,'band','normal','rest',len(m.guide),len(m.rest))
    x=data[0,:len(m.rest)].astype(float)*1000.
    g=data[0,len(m.rest):].astype(float)*1000.
    trace=[]
    q=project(m.geo,x,g,.90*m.envelope,trace)
    hits=m.geo.pairs(x,[q])[0,:2]
    print(pair,trace,hits,flush=True)
    np.save(out/(pair+'_offset.npy'),q-g)
    return dict(pair=pair,peak_mm=length(q-g).max(),before=(strain(m.g,g)/m.envelope).max(),
                after=(strain(m.g,q)/m.envelope).max(),body=hits[0],self=hits[1],
                seconds=sum(step[-1] for step in trace),status=trace[-1][2])


if __name__=='__main__':
    out,h,ax=map(Path,sys.argv[1:])
    with ProcessPoolExecutor(max_workers=3) as pool:
        save(out/'metrics/equip.csv',list(pool.map(equip,[(out,h,ax,b) for b in 'SBT'])))
