"""Single-worker repeatability and coarse CPU cost, including the geometric contact query."""
from finish import (Path,sys,model,inputs,SETTLE,offset,adjust,clearance,repair,np,save)
from time import perf_counter


def sample(out,h,ax,pair,mode,i):
    s=model(ax,pair)
    m=s.m
    t=s.tr
    data,y=inputs(out if pair[-1]=='T' else h,pair,mode,'normal','move',len(m.guide),len(m.rest))
    j=i+SETTLE
    x=data[j,:len(m.rest)].astype(float)*1000.
    g=data[j,len(m.rest):].astype(float)*1000.
    raw=y[j].astype(float)*1000.
    delta=offset(out,pair) if t.code=='W21' else None
    start=perf_counter()
    p=s.display(x,raw,g)
    first=perf_counter()
    p=(p*.001).astype('f').astype(float)*1000.
    p=p.astype('f').astype(float)
    q=clearance(m,x,adjust(s,p,t.t[i,:,:,:3],delta))
    q=(q*.001).astype('f').astype(float)*1000.
    second=perf_counter()
    if m.geo.pairs(x,[q])[0,0]:
        q=repair(m.geo,x,q)
    q=(q*.001).astype('f')
    end=perf_counter()
    saved=np.load(out/'final'/f'{pair}_{mode}_normal_move_{i}.npy')
    np.testing.assert_array_equal(q,saved)
    return dict(pair=pair,mode=mode,frame=i,display_ms=(first-start)*1000,
                adjust_ms=(second-first)*1000,query_repair_ms=(end-second)*1000,
                total_ms=(end-start)*1000,max_error_mm=1000*np.max(abs(saved-q)))


if __name__=='__main__':
    out,h,ax=map(Path,sys.argv[1:])
    rows=[]
    for b in 'SBT':
        for code,events in [('W21',[44,90,135]),('W44',[33,41,44])]:
            for i in events:
                rows.append(sample(out,h,ax,code+'_'+b,'band',i))
    rows.append(sample(out,h,ax,'W44_B','renew',41))
    save(out/'metrics/replay.csv',rows)
