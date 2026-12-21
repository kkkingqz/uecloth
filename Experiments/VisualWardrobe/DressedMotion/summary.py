"""Aggregate without hiding overlaps between contact, stretch and body failures."""
import json,sys
from pathlib import Path
import numpy as np
from DressedMotion.audit import read,save,sha,Package,peak

def arr(rows,k):
    return np.array([float(r[k]) for r in rows])

def report(cache,out,partial=False):
    p=Package(cache)
    paths=(out/'main/plan.txt').read_text().splitlines()
    log=(out/'main/run.log').read_text()
    if not partial:
        assert 'V07_COMPLETE 8' in log and 'hardware=1 timestamps=1 solver=CPU' in log
        accesses=json.loads((out/'reads.json').read_text())
        assert all(Path(path).parent==cache.resolve() or Path(path).name in
                   ('plan.txt','geometry.so','inspect.so') for path in accesses)
        assert not any('parts-run' in k for k in accesses)
        assert sum(Path(k).name.startswith('set_') for k in accesses)==4
        save(out/'opens.csv',[dict(file=Path(k).name,opens=n) for k,n in accesses.items()])
    summary=[]
    timings=[]
    state=[]
    events=[]
    sources={}
    used={}
    for line in paths:
        name,uid,clip,_,_,_,count,*_=line.split()
        d=out/name
        if partial and not (d/'geometry.csv').exists():
            continue
        n=int(count)
        assert f'V962_SINGLE {uid} {clip} {n}' in log
        w=read(d/'worker.csv')
        ue=read(out/'main'/(name+'.csv'))
        geom=read(d/'geometry.csv')
        assert len(geom)==4*n and len(w)==len(ue)==n
        assert all(r['key']==p.index['keys'][uid] for r in w)
        source=sha(d/'source.bin')
        assert source==sources.setdefault(clip,source)
        used.setdefault(uid,[]).append(clip)
        assert int(w[0]['step'])==0 and all(not int(r['cached']) for r in w[36:])
        assert max(float(w[0][k]) for k in ('body_from_stand_mm','guide_from_stand_mm'))<.001
        assert np.max(abs(arr(w,'volume_ml')))<.005
        assert max(arr(w,'room_excess_mm'))<.001
        stats=dict(case=name,key=w[0]['key'],source_sha256=source,
                   init_ms=w[0]['init_ms'],absolute_body_mm=w[0]['raw_gap_mm'],absolute_guide_mm=w[0]['raw_guide_mm'],
                   entry_body_mm=w[0]['body_from_stand_mm'],entry_guide_mm=w[0]['guide_from_stand_mm'])
        assert max(arr(w,'base_gap_mm'))<.001 and max(arr(w,'noise_mm'))<.001
        s=w[36:]
        for k in ('body_from_stand_mm','guide_from_stand_mm','inertia_mm','response_mm','shift_mm','volume_ml',
                  'limit_mm','room_excess_mm','fit_fix_mm','display_fix_mm','carry_mm'):
            stats['max_'+k]=max(abs(arr(s,k)))
        stats.update(min_press=min(arr(s,'press')),min_return=min(arr(s,'return_scale')),
                     end_body_mm=s[-1]['body_from_stand_mm'],end_guide_mm=s[-1]['guide_from_stand_mm'])
        for label in ['skin','guide','shown']:
            values=np.load(d/(label+'.npy'),mmap_mode='r')
            stats[label+'_first_step_mm']=1000*peak(values[1]-values[0])
            stats[label+'_motion_entry_mm']=1000*peak(values[36]-values[35])
        stats['peak_display_frame']=int(np.argmax(arr(s,'display_fix_mm')))
        state.append(stats)
        duration=arr(ue[36:],'interval_ms')
        timing=dict(case=name,frames=len(s),total_s=arr(ue,'interval_ms').sum()/1000,
                    frame_median_ms=np.median(duration),frame_p95_ms=np.quantile(duration,.95))
        for group,keys in [(s,['tissue_ms','body_ms','guide_ms','guide_gpu_ms','display_ms','display_gpu_ms']),
                           (ue[36:],['chaos_ms','submit_ms','input_ms','output_ms','gpu_ms'])]:
            for k in keys:
                timing[k]=np.median(arr(group,k))
        timings.append(timing)
        for stage in ['guide','solver','mix','display']:
            data=[r for r in geom if r['stage']==stage]
            for phase,rows in [('settle',data[1:36]),('motion',data[36:])]:
                def col(k):
                    return arr(rows,k)
                hits=col('body_outer')+col('body_top')
                inside=col('outer_self')+col('top_self')
                between=col('outer_top')
                extra=col('added')
                under=col('reserve')
                over=col('limit')>1
                all_bad=(hits+inside+between>0)|over
                count_hit=np.count_nonzero
                result=dict(case=name,phase=phase,stage=stage,frames=len(rows),
                            body=count_hit(hits),self=count_hit(inside),layers=count_hit(between),
                            exceeded=count_hit(over),held_exceeded=count_hit(col('held')>1),
                            clean=int((~all_bad).sum()),skin_added=count_hit(extra),reserve=count_hit(under),
                            peak_body=int(hits.max()),peak_self=int(inside.max()),peak_layers=int(between.max()),
                            peak_ratio=max(col('limit')),peak_held=max(col('held')),peak_skin_added=int(extra.max()),
                            peak_core=int(under.max()),peak_tick=rows[col('limit').argmax()]['tick'],
                            max_display_pin_mm=max(col('display_pin_mm')),max_solver_display_mm=max(col('solver_display_mm')),
                            max_mix_error_mm=max(col('mix_error_mm')))
                summary.append(result)
                if phase=='motion' and stage in ('solver','display'):
                    events.extend(rows[j] for j in sorted(set([0,len(rows)-1,hits.argmax(),
                                inside.argmax(),between.argmax(),col('limit').argmax(),col('solver_display_mm').argmax()])))
                    print(name,stage,len(rows),*(result[k] for k in ('body','self','layers','exceeded','clean','peak_ratio','skin_added','reserve')))
    if not partial:
        assert len(used)==4 and all(keys==['squat','bend'] for keys in used.values())
        assert len(set(sources.values()))==2
        for key,data in [('summary',summary),('timing',timings),('state',state),('events',events)]:
            save(out/(key+'.csv'),data)
if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]),'--partial' in sys.argv)
