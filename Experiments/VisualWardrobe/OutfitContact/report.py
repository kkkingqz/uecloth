"""Summarise all camera-independent geometry tests, including failures and repeats."""
from inspect_outfit import (Path,np,sys,KEYS,N,MOTION,SETTLE,save,csv,norm,patterns,item,
                            SEG,has_belt,has_top,take,cases,cap,strain)
from collections import defaultdict


def read(f):
    with f.open() as stream:
        return list(csv.DictReader(stream))


def summaries(out,groups):
    runs,history,events=[],[],[]
    pairs={}
    for group in groups:
        root=out/group
        main=root/'main'
        entries=(main/'plan.txt').read_text().splitlines()
        if group!='closed':
            assert [s.split()[0] for s in entries]==[k for k,p,q in cases() if p[-1] in group]
        log=(main/'run.log').read_text()
        assert 'hardware=1 timestamps=1 solver=CPU' in log and f'V07_COMPLETE {len(entries)}' in log
        for entry in entries:
            name,uid=entry.split()[:2]
            assert log.count('V07_END '+name+'\n')==1
            pair=uid[:5]
            mode=uid[6:]
            pairs[group,name]=uid
            tr=np.genfromtxt(main/(name+'.csv'),names=True,delimiter=',',dtype=None,encoding='utf-8')
            active=tr[SETTLE:]
            assert len(tr)==N[MOTION[pair[:3]]]
            metric=dict(group=group,case=name,steps=len(tr),frames=len(active),dynamic=tr['dynamic'][0],
                        proxy=tr['proxy'][0],mass_g=np.median(active['mass_kg'])*1000,
                        chaos_ms=np.median(active['chaos_ms']),interval_ms=np.median(active['interval_ms']),
                        interval95_ms=np.percentile(active['interval_ms'],95),
                        gpu_ms=np.median(active['gpu_ms']),rss_mib=active['rss_mib'].max())
            runs.append(metric)
            src=read(root/'checks'/(name+'.csv'))
            for stage in ['chaos','mix','display']+(['blind'] if has_top(mode) else []):
                allrows=[r for r in src if r['stage']==stage]
                assert [int(r['tick']) for r in allrows]==list(range(len(tr)))
                rows=allrows[SETTLE:]
                def data(key):
                    return np.array([float(r[key]) for r in rows if r[key]!=''])
                def peak(key):
                    v=data(key)
                    return v.max() if len(v) else ''
                def flag(r,keys):
                    return any(int(r[k])>0 for k in keys)
                def over(r):
                    return float(r['outer_limit'])>1 or float(r['top_limit'] or 0)>1
                def count(keys):
                    return sum(flag(r,keys) for r in rows)
                layer=['outer_top','outer_belt','belt_top']
                any_hit=count(KEYS[:9])
                belt=data('belt_mm')
                bad=[r for r in rows if flag(r,KEYS[:9]) or over(r)]
                history.append(dict(group=group,case=name,stage=stage,n=len(rows),
                    setup_hit=sum(flag(r,KEYS[:9]) for r in allrows[:SETTLE]),
                    start_pairs=sum(int(allrows[0][k]) for k in KEYS[:9]),
                    first_layer=next((r['frame'] for r in allrows if flag(r,layer)),''),
                    layer=count(layer),body=count(KEYS[:3]),self=count(['outer_self','top_self','belt_self']),
                    hit=any_hit,hit_or_over=len(bad),**{k:count([k]) for k in KEYS},
                    max_layer_pairs=max(sum(int(r[k]) for k in layer) for r in rows),
                    outer_over=int((data('outer_limit')>1).sum()),top_over=int((data('top_limit')>1).sum()),
                    outer_ratio=peak('outer_limit'),top_ratio=peak('top_limit'),
                    belt_min_mm=belt.min() if len(belt) else '',belt_max_mm=peak('belt_mm'),
                    belt_peak=peak('belt_peak'),belt_drop_mm=data('belt_offset_mm').min() if len(belt) else '',
                    max_shift_mm=peak('correction_mm')))
                if stage=='display':
                    for tag,scope in [('start',allrows[:1]),('most_pairs',rows),('last',rows[-1:])]:
                        r=max(scope,key=lambda r:sum(int(r[k]) for k in KEYS[:9]))
                        events.append(dict(group=group,tag=tag,**r))
    save(out/'runs.csv',runs)
    save(out/'results.csv',history)
    save(out/'events.csv',events)
    return pairs


def effect(out,pairs):
    rows=[]
    for (group,name),uid in pairs.items():
        pair=uid[:5]
        mode=uid[6:]
        code=pair[:3]
        g,_=item(patterns,code)
        n=len(g['mass'])
        base='T' if pair[-1]=='T' else 'SB'
        if group=='closed':
            refs=[(base,uid)]
        elif name!=uid:
            refs=[(group,uid)]
        else:
            refs=[(group,pair+'_'+tag) for tag in
                  dict(base=[],belt=['base'],top=['base','ghost'],triple=['top','belt'],ghost=[])[mode]]
        def load(key,suffix):
            group,name=key
            path=out/group/'main'/(name+suffix)
            return np.memmap(path,'<f4','r').reshape(N[MOTION[code]],-1,3)[SETTLE:]
        for ref in refs:
            for stage,suffix in [('chaos','.solver'),('display','.bin')]:
                a,b=load((group,name),suffix),load(ref,suffix)
                def stats(u,v):
                    shift=norm(u.astype(float)-v)*1000
                    return np.median(np.sqrt((shift**2).mean(1))),shift.max()
                med,peak=stats(a[:,:n],b[:,:n])
                t=0 if not has_top(mode) else len(item(patterns,'W09')[0]['mass'])
                top=stats(a[:,-t:],b[:,-t:])[1] if t and has_top(ref[1].split('_')[2]) else ''
                belt=stats(a[:,n:n+3*SEG],b[:,n:n+3*SEG])[0] if has_belt(mode) and has_belt(ref[1].split('_')[2]) else ''
                rows.append(dict(group=group,case=name,stage=stage,ref_group=ref[0],ref=ref[1],
                    median_rms_mm=med,peak_mm=peak,top_peak_mm=top,belt_rms_mm=belt))
    save(out/'effects.csv',rows)


def pressure(out):
    t,_=item(patterns,'W09')
    rows=[]
    for d in sorted((out/'prepared').iterdir()):
        a=read(d/'combined.csv')
        def values(k):
            return np.array([float(r[k]) for r in a])
        limits=cap('W09',d.name[-1])
        solo=np.load(d/'solo.npy',mmap_mode='r')
        ratios=[(strain(t,x.astype(float))/limits).max() for x in solo]
        rows.append(dict(pair=d.name,frames=len(a),solo_body=(values('solo_body')>0).sum(),
            solo_self=(values('solo_self')>0).sum(),solo_over=sum(v>1 for v in ratios),solo_ratio=max(ratios),
            max_clamped=values('clamped').max(),max_excess_mm=values('excess_mm').max(),
            min_gain=values('press').min(),min_return=values('rim').min(),
            peak_abs_cc=abs(values('volume_cc')).max(),top_shift_mm=values('top_shift_mm').max(),
            skin_vs_solo_top_mm=values('delta_top_mm').max(),skin_vs_solo_outer_mm=values('delta_outer_mm').max()))
    save(out/'pressure.csv',rows)


if __name__=='__main__':
    out=Path(sys.argv[1])
    groups=sys.argv[2:] or ['SB','T','closed']
    items=summaries(out,groups)
    effect(out,items)
    pressure(out)
    print(len(items),'passes',sum(int(r['steps']) for r in read(out/'runs.csv')),'steps')
