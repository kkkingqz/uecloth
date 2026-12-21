"""Summaries refer to actual UE frame indices. No aggregation across different garments."""
from pathlib import Path
import sys
import numpy as np
from DressedMotion.audit import read,save

def col(rows,k):
    return np.array([float(r[k]) for r in rows])

def quality(base,rows):
    body=col(rows,'body_outer')+col(rows,'body_top')
    fold=col(rows,'outer_self')+col(rows,'top_self')
    layers=col(rows,'outer_top')
    limit=col(rows,'limit')
    held=col(rows,'held')
    ret=dict(**base,n=len(rows),peak=limit.max(),worst=rows[int(limit.argmax())]['tick'],
        over=sum(limit>1.),held_peak=held.max(),held_over=sum(held>1.),
        body=sum(body>0),fold=sum(fold>0),layers=sum(layers>0),
        pin_change_mm=col(rows,'pinned_mm').max(),joint=sum((limit<=1)&(body+fold+layers==0)))
    if 'strap' in rows[0]:
        ret.update(strap_peak=col(rows,'strap').max(),boundary_peak=col(rows,'boundary').max(),
            free_peak=col(rows,'free').max(),base_peak=col(rows,'base').max(),inner_peak=col(rows,'inner').max(),
            bad_max=col(rows,'bad').max(),bad_held_max=col(rows,'bad_held').max(),
            reversal=sum(col(rows,'reversed_outer')>0))
    else:
        ret.update(change_mm=col(rows,'change_mm').max(),gpu_ms=np.median(col(rows,'gpu_both_ms')))
    return ret

zones='left right armhole edge front back'.split()
events=dict(lift=(89,90),bend=(143,144),returned=(197,198),squat=(251,252),
            upright=(269,270),turn=(299,300),stop=(380,390))

def markers(base,rows,stand):
    is_route=base['clip']=='joined'
    if is_route:
        windows=events
    else:
        windows=dict(hold=(96,127),release=(156,157),tail=(177,187))
    series={}
    for zone in zones:
        for key in (zone,zone+'_slip'):
            d=col(rows,key)
            if is_route:
                d-=d[35]
            else:
                d-=col(stand,key)
                d-=d[56:66].mean()
            series[key]=d
    result=[]
    for label,(lo,hi) in windows.items():
        part=rows[lo:hi]
        result.append(dict(**base,event=label,start=lo,last=hi-1,
            **{k:v[lo:hi].mean() for k,v in series.items()},limit=col(part,'limit').max(),
            held=col(part,'held').max(),pin_mm=col(part,'pinned_mm').max()))
    return result

def run(out,partial):
    summary=[]
    transfer=[]
    ceiling=[]
    timing=[]
    for mode in ('standard','narrow','guard','confirm'):
        folder=out/mode
        if not partial:
            log=(folder/'main/run.log').read_text()
            assert 'hardware=1 timestamps=1 solver=CPU' in log and 'V07_COMPLETE' in log
        for d in sorted(folder.glob('*/measure.csv')):
            path=d.parent
            uid,clip=path.name.rsplit('_',1)
            base=dict(mode=mode,uid=uid,clip=clip)
            rows=read(d)
            rest=read(folder/(uid+'_rest')/'measure.csv') if clip!='joined' else []
            if clip!='joined':
                assert len(rows)==len(rest)
            for stage in ('guide','solver','mix','display','local'):
                r=[q for q in rows if q['stage']==stage]
                a=[q for q in rest if q['stage']==stage]
                args=dict(**base,stage=stage)
                summary.append(quality(args,r[36:]))
                if clip!='rest':
                    transfer.extend(markers(args,r,a))
            for key in ['ceiling','repeat']:
                if not (path/(key+'.csv')).is_file():
                    continue
                probe=read(path/(key+'.csv'))
                for stage in dict.fromkeys(q['stage'] for q in probe):
                    ceiling.append(quality(dict(**base,stage=stage,cycles=1 if key=='ceiling' else 3),
                        [q for q in probe if q['stage']==stage]))
            trace=read(folder/'main'/(path.name+'.csv'))[36:]
            worker=read(path/'worker.csv')[36:]
            assert len(trace)==len(worker) and np.all(col(trace,'gpu_ms')>0)
            if clip=='joined':
                assert not np.any(col(worker,'reset'))
            timing.append(dict(**base,n=len(trace),anchor_gpu_ms=np.median(col(worker,'anchor_gpu_ms')) if mode in ('guard','confirm') else 0.,**{key:np.median(col(src,key)) for src,keys in
                [(trace,['chaos_ms','interval_ms','gpu_ms']),(worker,['display_gpu_ms','body_ms','guide_ms'])]
                for key in keys}))
    if not partial:
        for uid in ('W21','W09_W21'):
            ref=out/'standard'/(uid+'_joined')
            for mode in (['narrow','guard','confirm'] if uid=='W09_W21' else ['narrow','confirm']):
                other=out/mode/ref.name
                np.testing.assert_array_equal(np.load(ref.parent/'joined.npy'),np.load(other.parent/'joined.npy'))
                a,b=[np.load(path/'skin.npy',mmap_mode='r') for path in (ref,other)]
                for i in range(0,len(a),12):
                    np.testing.assert_array_equal(a[i:i+12],b[i:i+12])
        assert len(summary)==85 and len(transfer)==335 and len(ceiling)==36 and len(timing)==17
    for key,rows in [('quality',summary),('markers',transfer),('controls',ceiling),('cost',timing)]:
        save(out/(key+'.csv'),rows)
if __name__=='__main__':
    run(Path(sys.argv[1]),'--partial' in sys.argv)
