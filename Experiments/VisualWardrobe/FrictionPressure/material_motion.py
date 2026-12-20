"""Follow material coordinates, then test a one-way replay of V08.1 bounded carry.

The replay never feeds new positions back into Chaos. Keep the measured slip and
the candidate response separate in all outputs.
"""
from contact_results import (np, PAIRS, MOTION, GROUPS, SWITCH, SETTLE, Path, sys,
                             ProcessPoolExecutor, Track, actions, save, tracks, take,
                             dot, friction, pressure, samples)
from pressure import poses, snapshot
from geometry import smooth
from layers import length


def project(w,tri,surface):
    return np.einsum('ij,ijk->ik',w,surface[tri])


def linked(m,surface,skin):
    distance,tri,w=m.geo.closest(surface,skin[m.ids].astype(float),m.geo.t)
    np.testing.assert_allclose(w.sum(axis=1),1.,atol=1e-6)
    np.testing.assert_allclose(length(project(w,tri,surface)-skin[m.ids]),abs(distance),atol=.001)
    return w,tri,m.core&(abs(distance)<=5)


def response(job):
    out,ax,group,case=job
    code,b,p,action=case.split('_')
    pair=code+'_'+b
    static=action=='pull'
    track=Track(ax,code,b,MOTION[code])
    if group=='edge':
        from waist_edge import upper
        track.pin=upper()
    _,cloth=take(out/group,case,len(track.pin))
    _,rest=take(out/group,pair+'_'+p+'_rest',len(track.pin))
    skin,_=tracks(out,ax,pair,group,static)
    still,_=tracks(out,ax,pair,group,True)
    runs=poses(ax,pair)
    first=next(runs)
    m=first[0]
    ids=m.ids
    n=len(cloth)-SETTLE
    w,tri,core=linked(m,rest[SETTLE].astype(float)*1000,skin[0])
    pinned=track.pin[tri].all(1)
    # Core follows the same initial material patch even when contact is lost.
    assert core.any()
    prev=np.zeros(len(ids))
    held=np.zeros_like(prev)
    records=[]
    events=samples(pair,action,n)
    quiet_shear={}
    for i in range(n):
        _,_,pose,x,d,k=first if static or not i else next(runs)
        j=0 if static and group!='transition' else i
        a=i if group=='transition' else 0
        mu=friction(pair,p,i)
        dose=pressure(group,pair,i)
        y=cloth[i+SETTLE].astype(float)*1000.
        ref=rest[i+SETTLE].astype(float)*1000.
        actual=skin[j][ids].astype(float)
        relative=project(w,tri,y)-actual
        quiet=project(w,tri,ref)-still[a][ids]
        # Explicit paired measure. Includes movement that a body-fixed guide misses.
        slip=dot(relative,k['up'])-dot(quiet,first[-1]['up'])
        distance=length(relative)
        # Experimental V08.1 response. A new contact cannot inherit old displacement.
        # Preserve the previously tested 4 mm limit. Friction gain saturates at .35.
        release=1.-smooth((distance-4)/14)
        limit=4.*k['pressure']*dose*release*min(1.,mu/.35)
        if i:
            held=np.clip(held+slip-prev,-limit,limit)
        prev=slip
        if i not in events:
            continue
        # Compute what the prescribed shear and the measured substitute contribute
        # beyond the same normal pressure, attenuation and volume return.
        mod=dict(k,pressure=k['pressure']*dose,held=0.)
        near=abs(m.geo.closest(y,actual,m.geo.t)[0])<=5
        neutral=snapshot(m,pose,x,d,mod)[3][0]
        if dose not in quiet_shear:
            _,_,pose0,x0,d0,k0=first
            ctrl=dict(k0,pressure=k0['pressure']*dose,held=0.)
            unheld=snapshot(m,pose0,x0,d0,ctrl)[3][0]
            quiet_shear[dose]=dot(still[a][ids]-unheld[ids],k0['up'])
        test=dict(mod,local_held=held[:,None])
        replay,_,stats=snapshot(m,pose,x,d,test)[3]
        original=dot(actual-neutral[ids],k['up'])-quiet_shear[dose]
        moved=dot(replay[ids]-neutral[ids],k['up'])
        if mu==0. or dose==0.:
            assert np.abs(moved).max()<1.e-6
        after=slip+original-moved
        pairs=m.geo.pairs(replay,[y])[0,0]
        def rms(values,mask=core):
            return np.sqrt(np.mean(values[mask]**2)) if mask.any() else ''
        records.append(dict(series=group,pair=pair,preset=p,action=action,frame=i,mu=mu,gain=dose,
                  core_n=core.sum(),pinned_pct=100*pinned[core].mean(),near_pct=100*near[core].mean(),
                  matched_pct=100*(length(relative[core])<=5).mean(),
                  slip_rms_mm=rms(slip),slip_near_rms_mm=rms(slip,core&near),
                  unpinned_slip_mm=rms(slip,core&~pinned),authored_carry_mm=rms(original),
                  candidate_carry_mm=rms(moved),candidate_max_mm=abs(moved).max(),
                  candidate_slip_mm=rms(after),candidate_body_pairs=pairs,
                  candidate_over_room_mm=stats['over_room_mm'],candidate_volume_cc=stats['total_cc']))
    print(group,case,flush=True)
    return records


def main(out,ax,group):
    jobs=[(out,ax,group,f[0]) for f in actions(out/group) if f[2]!='rest']
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows=[r for group_rows in pool.map(response,jobs) for r in group_rows]
    save(out/'metrics'/f'{group}_carry.csv',rows)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
