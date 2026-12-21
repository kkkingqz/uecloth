"""Capacity and return are distinct geometric queries. No cloth dynamics here."""
from inputs import *
from envelope import project as constrain
from concurrent.futures import ProcessPoolExecutor
import time
from copy import deepcopy
from scipy.spatial import cKDTree
sys.path.insert(0,str(here.parent/'MovingContact'))
from slide import Sample,body_inputs,volume
from fit_inputs import refine_contact

rigs=root/'2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia'


def describe(g,info,geo,x,s,q,work,cap,ref):
    values=strain(g,q)
    gap=geo.closest(x,q)[0]
    pair=geo.pairs(x,[q])[0]
    excess=values/cap
    pct=lambda mask:100*np.average(mask,weights=g['area_mm2'])
    lengths=contour_lengths(sew_paths(g,info),q[g['labels']])
    diffs={k:abs(v-ref[k]) for k,v in lengths.items()}
    def error(key):
        e=[v for k,v in diffs.items() if k.startswith(key)]
        return np.mean(e) if e else ''
    i,j=np.unravel_index(excess.argmax(),excess.shape)
    panel=g['panel'][g['face_uv'][i,0]]
    # Two UV edges share the same simulation segment. Check both rest lengths.
    a=g['seam_pairs'][:,1:5].reshape(-1,2,2)
    seam=g['labels'][a]
    np.testing.assert_array_equal(seam[:,0],seam[:,1])
    edges=q[seam]
    ratios=norm(edges[:,:,0]-edges[:,:,1])/norm(g['uv'][a[:,:,0]]-g['uv'][a[:,:,1]])
    held,free=refine_contact(g,info['design'],np.abs(gap))
    result=dict(clear=int(not pair[:2].any() and gap.min()>0),contact=pair[0],self=pair[1],
        inside=int((gap<0).sum()),gap_min=gap.min(),near5=100*np.mean(np.abs(gap[s])<=5),
        support_z=np.median(q[s,2]),over_pct=pct((excess>1).any(1)),peak_cap=excess.max(),
        work_pct=pct((values>work).any(1)),panel=panel,face=i,axis=['warp','weft','bias1','bias2'][j],
        seam_peak=ratios.max(),seam_diff=np.max(np.abs(ratios[:,0]-ratios[:,1])),
        armhole=error('armhole'),shoulder=error('shoulder'),diagonal=error('front_diagonal'),
        belt=error('belt'),underband=error('underband'))
    return result,dict(xyz_mm=q,ratios=values,gap_mm=gap,seams=ratios,held=held,free=free)


def pressure(b,code,g,r,x,s,geo,y,model):
    base,f,ins,room,travel=model
    np.testing.assert_array_equal(f,geo.f)
    gap,idx,w=geo.closest(base,y)
    has_belt=np.any(g['panel']=='waistband')
    zone='belt' if has_belt else 'sheath'
    z=np.median(y[s,2])-float(r['waist_z'])*10
    # Align the V03.4 footprint to the transferred band. Measure overlap even outside its range.
    offset=float(np.clip(round(z/4)*4,0,40)) if has_belt else 0.
    patch=Sample(base,f,room,deepcopy(travel),zone,offset)
    dist,near=cKDTree(y).query(base[patch.ids])
    tensile=np.zeros(len(y))
    np.maximum.at(tensile,g['f'].ravel(),np.repeat(strain(g,y).max(1),3))
    overlap=np.average((dist<=10)&(tensile[near]>1),weights=patch.w)
    return patch,overlap,zone,offset


def fit(dest,code,b,model,extra,*,archive_contours=True,prepared=None,initial=None):
    g,info,r,x,s,geo,cap,y=initial if initial is not None else load(code,b,placement_only=not archive_contours,prepared=prepared)
    base,f,ins,room,travel=model
    patch,overlap,zone,offset=pressure(b,code,g,r,x,s,geo,y,model)
    # The diagnostic reference does not participate in placement.
    if archive_contours:
        with np.load(previous/'states'/f'{code}_{b}.npz') as old:
            ref=contour_lengths(sew_paths(g,info),old['cloth'][g['labels']])
    else:
        ref=contour_lengths(sew_paths(g,info),y[g['labels']])
    records=[]
    cases=[('none',0.),('press',1.)]
    if extra:
        cases=[('half',.5),('work',1.),('maximum',1.),('stiff',1.)]
    for name,gain in cases:
        started=time.monotonic()
        work=g['work_ratio'].copy()
        hard=cap.copy()
        if name=='maximum':
            hard=work+.25*(hard-work)
        if name=='work':
            work=1+.5*(work-1)
        if name=='stiff':
            work[:]=1.01
            hard[:]=1.02
        assert (hard>=work).all()
        request=15*gain*overlap
        delta,accepted,bulge=patch.shape(request,0.)
        skin=base.copy()
        skin[patch.ids]+=delta
        collisions=ins.pairs(base,f,[skin])[0]
        dvd=volume(skin[f])-volume(base[f])
        inward=np.maximum(0,-(delta*patch.axis).sum(1))
        assert (inward<=patch.limit+1e-4).all()
        # Repeat the same capacity proposal for work-only edits, independent of working ratios.
        q,scale=expand(g,s,y,hard)
        trace=[]
        candidate=constrain(geo,skin,q,hard,trace)
        original=geo.pairs(skin,[q])[0]
        payload=dict(work_ratio=work,hard_ratio=hard,skin_mm=skin,load_ids=patch.ids,load=patch.w,
                     room_mm=patch.limit,inward_mm=inward,delta_mm=delta,proposal_mm=q)
        common=dict(body=b,code=code,case=name,zone=zone,offset_mm=offset,gain=gain,
                    coverage=overlap,request_mm=request,accepted_mm=accepted,indent_mm=inward.max(),
                    return_mm=bulge,dv_ml=dvd,new_skin=collisions[2],reserve=collisions[3],
                    scale=scale,initial_hits=original[0],initial_peak=(strain(g,q)/hard).max())
        def audit(step,v,steps):
            check,cache=describe(g,info,geo,skin,s,v,work,hard,ref)
            payload.update({step+'_'+k:value for k,value in cache.items()})
            ok=int(check['clear'] and check['peak_cap']<=1 and not collisions[2:].any())
            row=dict(**common,step=step,ok=ok,**check,
                     status='+'.join(a[2] for a in steps) or 'unchanged',
                     work_move_mm=norm(v-candidate).mean(),solve_s=sum(a[-1] for a in steps))
            records.append(row)
            return ok
        ok=audit('open',candidate,trace)
        after=[]
        if ok:
            # A static re-fit near the unchanged L transfer. The initial shape comes back
            # through the original V04.2 placement operation, then the same hard check.
            target=candidate+(y-q)
            target=geo.correct(skin,target,work)
            q2=constrain(geo,skin,target,hard,after)
            audit('return',q2,after)
        path=dest/f'{code}_{b}_{name}'
        np.savez_compressed(path.with_suffix('.npz'),**payload)
        path.with_suffix('.json').write_text(json.dumps(dict(open=trace,release=after,seconds=time.monotonic()-started)))
        print(code,b,name,round(overlap,2),round(inward.max(),2),ok,records[-1]['ok'],
              round(records[-1]['peak_cap'],5),records[-1]['status'],round(time.monotonic()-started,1),flush=True)
        save(path.with_suffix('.csv'),[a for a in records if a['case']==name])
    return records


def worker(args):
    dest,b,extra=args
    model=body_inputs(b,profiles.parent/'inspect.so',rigs,reserve,basis)
    codes=['W09','W44'] if extra else ['W44','W09','W21','W49','W30']
    return [row for code in codes for row in fit(dest,code,b,model,extra)]


if __name__=='__main__':
    dest=Path(sys.argv[1])
    dest.mkdir()
    with ProcessPoolExecutor(3) as pool:
        todo=[(dest,b,False) for b in 'SBT']+[(dest,'S',True)]
        rows=[row for job in pool.map(worker,todo) for row in job]
    save(dest/'all.csv',rows)
