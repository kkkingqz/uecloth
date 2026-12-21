"""Read individual Chaos trajectories. Pair each prescribed action with its own still run."""
from cases import PAIRS, MOTION, SWITCH, SETTLE, options
from pressure import tracks, stream, gain, np, Path, sys, save, ProcessPoolExecutor
from axial_markers import Track, dot
from review import take
import csv

GROUPS=('baseflow','changed','transition','repeat','edge')
MU={'zero':0.,'normal':.35,'dry':.95,'drop':0.,'rise':.95}


def friction(pair,p,i):
    start,end=SWITCH[pair[:3]]
    return .35 if p in ('drop','rise') and not start<=i<end else MU[p]


def pressure(group,pair,i):
    return {'edge':1.,'repeat':1.,'baseflow':1.,'changed':0.,'transition':gain(pair[:3],i)}[group]


def samples(pair,action,n):
    a,b=SWITCH[pair[:3]]
    fixed={'bend':[60,75,90,135],'squat':[41,44,60],'pull':[60,75,90,120],'rest':[60,75,90,120]}
    return sorted(set([0,a-1,a,a+1,b-1,b,b+1,b+12,n-1]+fixed[action]))


def actions(folder):
    return [line.split() for line in (folder/'plan.txt').read_text().splitlines()]


def read(out,group):
    with (out/'metrics'/(group+'.csv')).open() as f:
        return list(csv.DictReader(f))


def check(out,ax,group):
    folder=out/group
    log=(folder/'run.log').read_text()
    lines=actions(folder)
    assert f'V07_COMPLETE {len(lines)}' in log and 'hardware=1 timestamps=1 solver=CPU' in log
    for fields in lines:
        case=fields[0]
        code,b,p,_=case.split('_')
        assert log.count('V07_END '+case+'\n')==1
        part=log.split('V07_START '+case+' ')[1].split('V07_END '+case)[0]
        values=[float(l.split('skin=')[1].split()[0]) for l in part.splitlines() if 'V08_FRICTION' in l]
        expected={'drop':[.35,0.,.35],'rise':[.35,.95,.35],'normal':[],'zero':[0.],'dry':[.95]}
        assert values==expected[p] and part.count('self=0.35')==len(values)
        assert tuple(fields[5:6]+list(map(int,fields[-2:])))==options(code+'_'+b,p)
    return lines


def analyse(job):
    out,ax,group,fields=job
    case,pair_id,clip=fields[:3]
    code,b,p,action=case.split('_')
    pair=code+'_'+b
    track=Track(ax,code,b,MOTION[code])
    if group=='edge':
        from waist_edge import upper
        track.pin=upper()
    m=track.m
    n=len(track.pin)
    t,raw=take(out/group,case,n)
    assert len(raw)==int(fields[6]) and np.array_equal(t['step'],np.arange(len(t)))
    assert t['restart'].sum()==1 and t['restart'][0]==1
    assert np.all(t['sub'][1:]==4) and np.all(t['it'][1:]==4)
    assert np.all(t['dynamic']==(~track.pin).sum())
    assert max(t['pin_mm'].max(),t['proxy_mm'].max())==0.
    _,rest=take(out/group,pair+'_'+p+'_rest',n)
    room=ax/'room' if group in ('baseflow','repeat') else out/group/'room'
    orig=stream(room,pair,len(m.rest),n,clip)
    np.testing.assert_array_equal(raw[:,track.pin],orig[:len(raw),-n:][:,track.pin])
    np.testing.assert_array_equal(raw[0],orig[0,-n:])
    np.testing.assert_allclose(raw[0],rest[0],atol=.000001,rtol=0.)
    static=action in ('rest','pull')
    skin,y=tracks(out,ax,pair,group,static)
    _,guide=tracks(out,ax,pair,group,True)
    assert not m.geo.pairs(skin[0].astype(float),[raw[0].astype(float)*1000])[0,:2].any()
    z=['front_high','front_mid','front','back_high','back_mid','back']
    z+=['strapL','armholeL','armholeR'] if code=='W21' else ['belt']
    data=dict(series=group,pair=pair,preset=p,action=action)
    q=raw[SETTLE:].astype(float)*1000
    ref=rest[SETTLE:len(raw)].astype(float)*1000
    events=samples(pair,action,len(q))
    rows=[]
    u0=track.axis(0)
    free=~track.pin
    on,off=SWITCH[code]
    values=[]
    for i,pos in enumerate(q):
        j=0 if static else i
        s=i if group=='transition' else 0
        a=s if static else j
        up=u0 if static else track.axis(i)
        drift=dot(ref[i]-guide[s],u0)
        axial=dot(pos-y[a],up)-drift
        speed=np.linalg.norm(pos-q[max(0,i-1)],axis=1)
        values.append(dict(**data,frame=i,mu=friction(pair,p,i),gain=pressure(group,pair,i),
                    front=axial[track.zones['front']].mean(),back=axial[track.zones['back']].mean(),
                    p95_step_mm=np.percentile(speed[free],95),still_mm=np.mean(drift[free])))
        if i not in events:
            continue
        body=skin[a].astype(float)
        np.testing.assert_allclose(orig[i+SETTLE,:-n]*1000,body,atol=.001,rtol=0.)
        pairs,fold=m.geo.pairs(body,[pos])[0,:2]
        gap=m.geo.closest(body,pos)[0]
        contact=abs(m.geo.closest(pos,body[m.ids],m.geo.t)[0])
        near=m.core&(contact<=5.)
        zones={k:axial[track.zones[k]].mean() for k in z}
        lower=track.lower(j,pos,ref[i],track.zones['front'])
        high=track.lower(j,pos,ref[i],track.zones['back'])
        rows.append(dict(**values[-1],body_pairs=pairs,self_pairs=fold,min_gap_mm=gap.min(),
                    near_core_pct=100*near.sum()/m.core.sum(),
                    front_thigh_mm=lower['thigh_mm'],back_thigh_mm=high['thigh_mm'],
                    armholeL_mm=zones.get('armholeL',''),armholeR_mm=zones.get('armholeR',''),
                    anchor_mm=zones.get('strapL',zones.get('belt')),front_high_mm=zones['front_high'],
                    back_high_mm=zones['back_high'],front_mid_mm=zones['front_mid'],back_mid_mm=zones['back_mid']))
    def avg(k,a,b):
        return np.mean([v[k] for v in values[a:b]])
    summary=dict(**data,frames=len(raw),gpu_samples=int((t['gpu_ms']>0).sum()),pin_mm=t['pin_mm'].max(),
                 proxy_mm=t['proxy_mm'].max(),sub=t['sub'][-1],it=t['it'][-1],
                 before_front_mm=values[on-1]['front'],before_back_mm=values[on-1]['back'],
                 during_front_mm=avg('front',on+12,off),during_back_mm=avg('back',on+12,off),
                 hold_front_mm=avg('front',60,91),hold_back_mm=avg('back',60,91),
                 tail_front_mm=values[-1]['front'],tail_back_mm=values[-1]['back'],
                 still_span_mm=np.ptp([r['still_mm'] for r in values]),
                 body_pairs=max(r['body_pairs'] for r in rows),self_pairs=max(r['self_pairs'] for r in rows))
    print(group,case,flush=True)
    return [summary],rows,values


def main(out,ax,group):
    jobs=[(out,ax,group,fields) for fields in check(out,ax,group)]
    with ProcessPoolExecutor(max_workers=5) as pool:
        result=list(pool.map(analyse,jobs))
    for j,key in enumerate(['runs','contact','trace']):
        save(out/'metrics'/f'{group}_{key}.csv',[r for part in result for r in part[j]])


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
