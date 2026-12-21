"""Compare the displayed hybrid, the same step of Chaos, and two geometric controls."""
from renewal import (view, np, Path, sys, SETTLE, MOTION, ProcessPoolExecutor, save, take,
                     dot, length, smooth, project)
from axial_markers import Track
from inputs import strain
from contact_results import actions, friction

EVENTS={'W21':[0,44,60,75,84,90,97,135,180],
        'W44':[0,33,41,44,60,69,71,82,95]}


def check(out,series):
    root=out/series
    jobs=actions(root)
    text=(root/'run.log').read_text()
    assert 'hardware=1 timestamps=1 solver=CPU' in text and 'V07_COMPLETE 32' in text
    assert len(jobs)==32
    for row in jobs:
        key=row[0]
        assert text.count('V07_END '+key+'\n')==1
        part=text.split('V07_START '+key+' ')[1].split('V07_END '+key)[0]
        values=[float(l.split('skin=')[1].split()[0]) for l in part.splitlines() if 'V08_FRICTION' in l]
        assert values==([.35,0.,.35] if '_drop_' in key else [])
        assert part.count('self=0.35')==len(values)


def trace(root,room,uid,name,clip,size,pin,weight,nb):
    n=len(pin)
    data=view(room,uid,clip,n,nb)[:size]
    t,visible=take(root,name,n)
    raw=np.fromfile(root/(name+'.solver'),'<f4').reshape(size,n,3)
    assert np.isfinite(raw).all() and len(t)==size
    assert (t['step']==np.arange(size)).all() and t['restart'].sum()==t['restart'][0]==1
    assert (t['dynamic']==(~pin).sum()).all() and (t['it'][1:]==4).all() and (t['sub'][1:]==4).all()
    assert max(t['pin_mm'].max(),t['proxy_mm'].max())==0.
    original=data[:,-n:]
    np.testing.assert_array_equal(original[:,pin],raw[:,pin])
    np.testing.assert_array_equal(visible[:,pin],raw[:,pin])
    np.testing.assert_allclose(visible[:,weight==1],raw[:,weight==1],atol=1e-6,rtol=0)
    # Same solver state in each reconstruction. All positions below in mm.
    base=original[SETTLE:].astype(float)*1000
    raw=raw[SETTLE:].astype(float)*1000
    shown=visible[SETTLE:].astype(float)*1000
    w=weight[None,:,None].astype(float)
    ramp=smooth((length((base-raw).reshape(-1,3)).reshape(len(base),n)-4.)/14.)
    coeff=w+w*(1-w)*ramp[:,:,None]
    error=np.abs(shown-(base+coeff*(raw-base))).max()
    assert error<.001,error
    states=dict(guide=base,solver=raw,linear=base+w*(raw-base),shown=shown)
    return states,data[SETTLE:,:nb],dict(frames=size,dynamic=(~pin).sum(),gpu_frames=(t['gpu_ms']>0).sum(),
          pin_mm=t['pin_mm'].max(),proxy_mm=t['proxy_mm'].max(),mix_error_mm=error)


def subset_hits(m,tri,x,y):
    hit=np.zeros((1,4),'i')
    m.geo.lib.compare_placement(len(m.f),m.f,x,len(y),len(tri),tri,1,np.ascontiguousarray(y),hit)
    return hit[0,0]


def analyse(job):
    out,ax,series,fields=job
    name,uid,clip=fields[:3]
    code,b,mode,preset,_=name.split('_')
    assert clip=='move'
    pair=code+'_'+b
    tr=Track(ax,code,b,MOTION[code])
    m=tr.m
    prefix=pair+'_'+('wide' if mode=='wide' else 'band')
    config=np.load(out/'stage'/(prefix+'.npz'))
    pin,w=config['pin'],config['w']
    seam=(w>0)&(w<1)
    e=m.g['edges']
    cross=e[pin[e[:,0]]!=pin[e[:,1]]]
    free=np.unique(cross[~pin[cross]])
    across=(pin[m.g['f']].any(1)&~pin[m.g['f']].all(1))
    tri=np.ascontiguousarray(m.geo.t[across],'i')
    root=out/series
    room=out/('room' if series=='main' else 'second_room')
    size=int(fields[6])
    runs=[]
    for action in ('rest','move'):
        key=name[:-4]+action
        states,data,r=trace(root,room,uid,key,action,size,pin,w,len(m.rest))
        runs.append(dict(case=key,series=series,**r))
        if action=='rest':
            rest=states
            skin0=data[0].astype(float)*1000
    g=states['guide']
    u0=tr.axis(0)
    info=dict(pair=pair,mode=mode,preset=preset)
    first=rest['shown'][0]
    gap,partner,bary=m.geo.closest(first,skin0[m.ids],m.geo.t)
    core=m.core&(abs(gap)<=5)
    assert core.any()
    frames=[]
    quality=[]
    for i in range(len(g)):
        up=tr.axis(i)
        z=states['shown'][i]
        diff=dot(z-tr.y[i],up)-dot(rest['shown'][i]-tr.y[0],u0)
        j=max(i-1,0)
        step=length(z-states['shown'][j])
        quiet=length(rest['shown'][i]-rest['shown'][j])
        dt=(z-g[i])-(states['shown'][j]-g[j])
        # Difference between adjacent steps across every kinematic/dynamic edge.
        dv=z-states['shown'][j]
        shear=length(dv[cross[:,0]]-dv[cross[:,1]])
        row=dict(**info,frame=i,mu=friction(pair,preset,i),
            front_mm=diff[tr.zones['front']].mean(),back_mm=diff[tr.zones['back']].mean(),
            seam_step95_mm=np.percentile(shear,95),band_step95_mm=np.percentile(step[seam],95),
            quiet_step95_mm=np.percentile(quiet[seam],95),relative95_mm=np.percentile(length(dt[seam]),95))
        frames.append(row)
        if i not in EVENTS[code]:
            continue
        x=data[i].astype(float)*1000
        points=[s[i] for s in states.values()]
        hits=m.geo.pairs(x,points)
        for (label,s),hit in zip(states.items(),hits):
            y=s[i]
            change=y-s[j]
            lag=length(change[cross[:,0]]-change[cross[:,1]])
            surface,links,_=m.geo.closest(y,x[m.ids],m.geo.t)
            current=abs(surface)<=5
            previous=length(project(bary,partner,y)-x[m.ids])<=5
            # Sharing an edge or vertex is a local change, not a different patch.
            switched=~np.any(partner[:,:,None]==links[:,None,:],axis=(1,2))
            contact=m.geo.closest(x,y)[0]
            ratios=strain(m.g,y)
            local=ratios[across]/m.envelope[across]
            d=dot(y-tr.y[i],up)-dot(rest[label][i]-tr.y[0],u0)
            quality.append(dict(**info,frame=i,output=label,body_pairs=hit[0],self_pairs=hit[1],
                  seam_body_pairs=subset_hits(m,tri,x,y),gap_min_mm=contact.min(),
                  inside=(contact<0).sum(),near_pct=100*current[m.core].mean(),initial_n=core.sum(),
                  retained_pct=100*previous[core].mean(),replacement_pct=100*(current&switched&~previous)[core].mean(),
                  loaded_far_pct=100*(m.weights@(abs(surface)>5)),held_gap95_mm=np.percentile(abs(contact[pin]),95),
                  seam_gap95_mm=np.percentile(abs(contact[free]),95),seam_step95_mm=np.percentile(lag,95),
                  seam_max_ratio=local.max(),seam_over_pct=100*(local.max(1)>1).mean(),
                  band_to_solver95_mm=np.percentile(length((y-states['solver'][i])[seam]),95),
                  band_to_guide95_mm=np.percentile(length((y-g[i])[seam]),95),
                  front_mm=d[tr.zones['front']].mean(),back_mm=d[tr.zones['back']].mean(),
                  front_thigh_mm=tr.lower(i,y,rest[label][i],tr.zones['front'])['thigh_mm'],
                  back_thigh_mm=tr.lower(i,y,rest[label][i],tr.zones['back'])['thigh_mm']))
    print(name,len(frames),flush=True)
    return runs,frames,quality


def main(out,ax,group):
    check(out,group)
    jobs=[(out,ax,group,r) for r in actions(out/group) if r[2]=='move']
    with ProcessPoolExecutor(max_workers=5) as pool:
        result=list(pool.map(analyse,jobs))
    for idx,tag in enumerate(('runs','motion','quality')):
        save(out/'metrics'/f'{group}_{tag}.csv',[r for trial in result for r in trial[idx]])


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
