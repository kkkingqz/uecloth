"""Measure the handoffs, including the state lost on a forced restart and solver scatter."""
from pathlib import Path
import json,sys
import numpy as np
from DressedMotion.audit import read,save,sha,Package,peak
from model import advance

def col(rows,k):
    return np.array([float(r[k]) for r in rows])

def sizes(v):
    lengths=np.einsum('ij,ij->i',v,v)
    return np.sqrt(lengths.mean()),np.sqrt(lengths.max())

def source(d,total):
    return np.memmap(d/'source.bin','<f4','r',shape=(total,1248+3*68558+6*26767))

def samples(case,out,p,segments,log,index):
    uid,kind=case.rsplit('_',1)
    cold=kind=='cold'
    d=out/case
    w=read(d/'worker.csv')
    ue=read(out/'main'/(case+'.csv'))
    n=len(w)
    full=np.load(out/'whole.npy')
    assert len(full)==n==len(ue)==sum(int(k['frames']) for k in segments)
    t=source(d,n)
    np.testing.assert_array_equal(t[:,:1248].reshape(full.shape),full)
    starts=[int(r['first']) for r in segments]
    expected=starts if cold else [0]
    markers=[line.split('V963_PART ')[1].split() for line in log.splitlines() if f'V963_PART {index} ' in line]
    assert len(markers)==len(starts)
    for j,(_,step,k,reset,equal) in enumerate(markers):
        assert int(step)==starts[j] and k==segments[j]['key'] and int(reset)==int(int(step) in expected)
        assert cold or int(equal)
    assert np.flatnonzero(col(w,'reset')).tolist()==expected==np.flatnonzero(col(ue,'restart')).tolist()
    assert all(r['key']==p.index['keys'][uid] for r in w)
    assert np.max(np.abs(col(w,'volume_ml')))<.005 and max(col(w,'room_excess_mm'))<.001
    assert np.max(col(w,'cached')[starts[1]:])==0
    # Replay the bounded transport with logged inputs. It must never silently zero at a seam.
    history_error=0.
    for j in (0,1):
        prev=held=0.
        for i,r in enumerate(w):
            travel=float(r[f'layer{j}_travel'])
            if i in expected:
                prev=travel
                held=0.
            held=advance(prev,held,travel,float(r[f'layer{j}_load']),4.)
            prev=travel
            history_error=max(history_error,abs(held-float(r[f'layer{j}_held'])))
    assert history_error<.0001
    b,layers,_=p.open(uid)
    pin=np.concatenate([v['pin'] for _,v in layers[::-1]])
    free=np.flatnonzero(~pin)
    a=b['gravity_ids']
    def load(k):
        return np.load(d/(k+'.npy'),mmap_mode='r')
    skin,guide,shown=[load(k) for k in ('skin','guide','shown')]
    raw=np.memmap(out/'main'/(case+'.solver'),'<f4','r',shape=shown.shape)
    for i in expected:
        np.testing.assert_array_equal(raw[i],guide[i])
    rows=[]
    # Displacements in mm per 60 Hz step. Subtract the moving guide for the free zone.
    for j,s in enumerate(segments):
        lo=int(s['first'])
        for i in range(max(1,lo),lo+int(s['frames'])):
            def spring(k):
                v=t[k,-6*len(a):].reshape(2,len(a),3)
                return (v[1]-v[0])*10.
            q=lambda data:(data[i,free]-data[i-1,free])*1000.
            delta=q(guide)
            step=dict(case=case,part=s['key'],tick=i,first=int(i==lo),reset=int(i in expected),
                      tissue_mm=float(w[i]['inertia_mm']),carry_mm=float(w[i]['carry_mm']),
                      top_carry_mm=float(w[i]['layer0_held']),press=float(w[i]['press']),
                      peak_fix_mm=float(w[i]['display_fix_mm']))
            for k,v in [('spring',spring(i)-spring(i-1)),('skin',(skin[i,a]-skin[i-1,a])*1000.),
                        ('guide',delta),('raw',q(raw)),('display',q(shown)),
                        ('raw_relative',q(raw)-delta),('display_relative',q(shown)-delta)]:
                step[k+'_rms_mm'],step[k+'_max_mm']=sizes(v)
            rows.append(step)
    save(d/'steps.csv',rows)
    state=dict(case=case,steps=n,starts=len(expected),key=w[0]['key'],source_sha256=sha(d/'source.bin'),
               transport_error_mm=history_error,peak_inertia_mm=max(col(w,'inertia_mm')),
               max_volume_ml=max(abs(col(w,'volume_ml'))),peak_fit_mm=max(col(w,'fit_fix_mm')),
               max_limit_mm=max(col(w,'limit_mm')),min_press=min(col(w,'press')),
               peak_display_fix_mm=max(col(w,'display_fix_mm')),peak_fix_tick=int(col(w,'display_fix_mm').argmax()),
               total_s=sum(col(ue,'interval_ms'))/1000)
    use=np.arange(n)>=starts[1]
    for data,keys in [(ue,['interval_ms','chaos_ms','gpu_ms']),(w,['body_ms','guide_gpu_ms','display_gpu_ms'])]:
        for key in keys:
            state[key]=np.median(col(data,key)[use])
    state['interval_p95_ms']=np.quantile(col(ue,'interval_ms')[use],.95)
    return state,rows,dict(src=t,skin=skin,guide=guide,solver=raw,display=shown,free=free)

def compare(case,first,other,segments):
    # Identical transforms, base and gravity in all variants. The spring response may differ.
    nt=len(first['src'])
    n=26767*3
    mask=first['free']
    rows=[]
    for i in range(nt):
        f,g=first['src'][i],other['src'][i]
        assert np.array_equal(f[:-n],g[:-n])
        row=dict(case=case,tick=i,tissue_max_mm=peak((f[-n:]-g[-n:]).reshape(-1,3))*10.)
        for k in ('skin','guide','solver','display'):
            v=(first[k][i]-other[k][i])*1000.
            if k!='skin':
                v=v[mask]
            row[k+'_rms_mm'],row[k+'_max_mm']=sizes(v)
        rows.append(row)
    if case.endswith('repeat'):
        assert not any(row[k+'_max_mm'] for k in ('skin','guide','tissue') for row in rows)
    return rows

def summarize(cache,out,subset):
    p=Package(cache)
    log=(out/'main/run.log').read_text()
    segments=read(out/'segments.csv')
    cases=(out/'main/plan.txt').read_text().splitlines()
    if not subset:
        assert len(cases)==6 and 'V07_COMPLETE 6' in log and 'hardware=1 timestamps=1 solver=CPU' in log
        accesses=json.loads((out/'reads.json').read_text())
        assert all(Path(path).parent==cache.resolve() or Path(path).name in
                   ('plan.txt','geometry.so','inspect.so') for path in accesses)
        save(out/'opens.csv',[dict(file=Path(k).name,opens=n) for k,n in accesses.items()])
    groups={}
    refs={}
    states,edges,diffs,stops=[],[],[],[]
    for index,line in enumerate(cases):
        case,uid,mode=line.split()[:3]
        if subset and case not in subset:
            continue
        state,steps,data=samples(case,out,p,segments,log,index)
        assert state['source_sha256']==refs.setdefault(mode,state['source_sha256'])
        states.append(state)
        edges.extend(x for x in steps if x['first'])
        print(case,'resets',state['starts'],'tick ms',round(state['interval_ms'],1),flush=True)
        stop=[x for x in steps if x['part']=='stop']
        assert len(stop)==90
        for lo in range(0,len(stop),15):
            window=stop[lo:lo+15]
            row=dict(case=case,offset=lo,ticks=len(window),max_inertia_mm=max(col(window,'tissue_mm')),
                     max_fix_mm=max(col(window,'peak_fix_mm')))
            for k in ['skin','spring','raw','display']:
                row[k+'_rms_mm_s']=60*np.sqrt(np.mean(col(window,k+'_rms_mm')**2))
                row[k+'_peak_mm_step']=max(col(window,k+'_max_mm'))
            stops.append(row)
        if case.endswith('_joined'):
            groups[uid]=data
        elif uid in groups:
            diff=compare(case,groups[uid],data,segments)
            save(out/case/'contrast.csv',diff)
            for s in segments:
                start=int(s['first'])
                values=diff[start:start+int(s['frames'])]
                row=dict(case=case,part=s['key'],first=start)
                for k in ['tissue_max_mm','skin_max_mm','guide_max_mm','solver_max_mm',
                          'display_max_mm','solver_rms_mm','display_rms_mm']:
                    row['start_'+k]=values[0][k]
                    row['peak_'+k]=max(col(values,k))
                diffs.append(row)
    if not subset:
        assert len(set(refs.values()))==2
        for k,rows in [('state',states),('boundaries',edges),('stop',stops),('contrast',diffs)]:
            save(out/(k+'.csv'),rows)
    else:
        for row in edges:
            print(row['case'],row['part'],*(round(row[k],2) for k in ['tissue_mm','carry_mm','raw_relative_max_mm','display_relative_max_mm']))

if __name__=='__main__':
    summarize(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
