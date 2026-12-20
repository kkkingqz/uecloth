"""Independent read-back with the existing full-mesh double precision diagnostics."""
from evaluate import Path, sys, np, inputs, model, SETTLE, EVENTS, ProcessPoolExecutor, save, dot, strain
from area import sample
from functools import lru_cache
import csv


@lru_cache(maxsize=4)
def trajectory(path):
    a=np.load(path,mmap_mode='r')
    assert a.shape==(96,4045,3) and a.dtype==np.float32 and np.isfinite(a).all()
    return a


def check(job):
    out,c5,h,ax,profiles,stem,i=job
    b,mode,preset,clip=stem.split('_')
    pair='W44_'+b
    t=model(ax,pair).tr
    m=t.m
    stream,raw=inputs(c5 if b=='T' else h,pair,mode,preset,clip,len(m.guide),len(m.rest))
    g=t.g
    n=len(m.rest)
    x=stream[SETTLE+i,:n].astype(float)*1000
    y=raw[SETTLE+i].astype(float)*1000
    original=sample(g,y)[0]
    j=i if clip=='move' else 0
    axis=t.axis(j)
    poses=[trajectory(out/'stage'/p/(stem+'.npy')) for p in profiles]
    points=[a[i].astype(float)*1000 for a in poses]
    hits=m.geo.pairs(x,points)
    rows=[]
    for tag,a,z,hit in zip(profiles,poses,points,hits):
        ratio=strain(g,z)/m.envelope
        area,low,small=sample(g,z)
        err=np.linalg.norm(z-y,axis=1)
        shift=dot(z-t.y[j],axis)
        step=1000*(a[i].astype(float)-a[max(i-1,0)])
        acc=step-1000*(a[max(i-1,0)].astype(float)-a[max(i-2,0)]) if i>=2 else step*0
        row=dict(profile=tag,case=stem,frame=i,body=hit[0],self=hit[1],stretch=ratio.max(),
                 over_pct=100*(ratio.max(1)>1).mean(),area_ratio=area,area_change_pct=100*(area/original-1),
                 area05=low,area_min=small,pin_mm=err[t.pin].max(),mean_mm=err.mean(),max_mm=err.max(),
                 front=shift[t.zones['front']].mean(),back=shift[t.zones['back']].mean(),
                 step95_mm=np.percentile(np.linalg.norm(step,axis=1),95),
                 second95_mm=np.percentile(np.linalg.norm(acc,axis=1),95),near_pct='',min_gap_mm='')
        if i in EVENTS['W44'] or hit[:2].any():
            row['min_gap_mm']=m.geo.closest(x,z)[0].min()
            d=m.geo.closest(z,x[m.ids],m.geo.t)[0]
            row['near_pct']=100*(abs(d[m.core])<=5).mean()
        if hit[:2].any() or ratio.max()>1:
            print(tag,stem,i,hit[:2],ratio.max(),flush=True)
        rows.append(row)
    return rows


def run(out,c5,h,ax,profiles):
    cases=sorted(p.stem for p in (out/'stage'/profiles[0]).glob('*.npy'))
    assert len(cases)==20
    jobs=[(out,c5,h,ax,profiles,k,i) for k in cases for i in range(96)]
    with ProcessPoolExecutor(max_workers=14) as pool:
        rows=[v for block in pool.map(check,jobs,chunksize=12) for v in block]
    for profile in profiles:
        part=[r for r in rows if r['profile']==profile]
        assert len(part)==1920
        save(out/'metrics'/(profile+'_frames.csv'),part)
    print('complete',len(rows))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:5]),sys.argv[5:])
