"""Compare pressure budgets for isolated, overlapping and entirely enclosed loads."""
from pathlib import Path
import sys
import time
import numpy as np
from bands import Fields, layout, inputs, save, dot, volume, length
from measure import Measure

LEVELS=(5,15,30)
MODES=('raw','limited','global','priority','joint','monotone','guarded','dual','smooth')


def sample_ramp(p,body,name,mode):
    previous=np.zeros(p.active.sum())
    retreat=0.
    count=0
    for depth in (0,2,5,7.5,10,12.5,15,20,25,30):
        delta=p.fit(depth,mode)[0].astype('f').astype(float)
        now=-dot(delta,p.axis)[p.active]
        diff=previous-now
        retreat=max(retreat,diff.max())
        count+=int((diff>.0001).any())
        previous=now
    return dict(body=body,zone=name,mode=mode,backsteps=count,max_retreat_mm=retreat)


def replay(path,x,f,inspector,p,body,name,areas):
    # Check quantized samples from disk and a linear midpoint in each interval.
    mids=[]
    tests=[]
    with np.load(path) as src:
        ids=src['ids']
        axis=src['axis'].astype(float)
        previous=np.zeros((len(ids),3))
        prev=0
        rest=volume(x[f])
        for depth,d in zip(src['levels_mm'],src['delta_mm'],strict=True):
            np.testing.assert_array_equal(d,p.fit(depth,'smooth')[0].astype('f'))
            now=d.astype(float)
            push=dot(now,axis)
            assert push[p.active].max()<=.0001
            assert (-push-p.limit).max()<=.0001
            assert dot(now-previous,axis)[p.active].max()<=.0001
            y=x.copy()
            mixed=.5*(previous+now)
            y[ids]+=mixed
            fitted=p.fit(.5*(prev+depth),'smooth')[0].astype('f')
            fresh=x.copy()
            fresh[ids]+=fitted
            mids.append(y)
            row=dict(body=body,zone=name,from_mm=prev,to_mm=depth,mid_balance_cc=volume(y[f])-rest,
                     refit_balance_cc=volume(fresh[f])-rest,mid_error_mm=length(fitted-mixed).max())
            for part in ('belt','strap'):
                for side,label in enumerate(('minus','plus')):
                    value=''
                    if name=='overlap':
                        free=(areas[part].outlets[ids,side]>0)&~p.active
                        value=push[free].max()
                    row[part+'_'+label+'_at_end_mm']=value
            tests.append(row)
            previous=now
            prev=depth
    for row,counts in zip(tests,inspector.pairs(x,f,mids),strict=True):
        row.update(mid_new_self=counts[2],mid_reserve=counts[3])
    return tests


def run(folder,body,library,rigs,reserve,bases):
    start=time.perf_counter()
    x,f,inspector=inputs(body,library,rigs,reserve,bases)
    with np.load(rigs/body/'rig.npz') as source:
        rig={k:source[k] for k in ['weights','indices','labels','bone_heads_cm','mobility','waist_z','bust_z']}
    controls=dict(np.load(reserve/body/'controls.npz'))
    gap=inspector.distance(x)
    room=np.minimum(controls['depth_mm'],.8*gap)
    base=inspector.pairs(x,f,[x])[0]
    assert not base[3]
    rows=[]; info=[]; separate={}; ramps=[]; replayed=[]
    areas=layout(x,rig,controls)
    for name,area in areas.items():
        t=time.perf_counter()
        p=Fields(x,f,area,room)
        prepare=time.perf_counter()-t
        m=Measure(x,f,p,rig,name)
        series=[]; states=[]; saved=[]
        levels=(2,*LEVELS) if name=='cuff' else LEVELS
        modes=MODES+('separate',) if name=='overlap' else MODES
        for depth in levels:
            for mode in modes:
                if mode=='separate':
                    combined=separate['belt',depth]+separate['strap',depth]
                    d=combined[p.ids]
                    assert np.count_nonzero(d)==np.count_nonzero(combined)
                    scale=gain=''
                else:
                    d,scale,gain=p.fit(depth,mode)
                d=d.astype('f').astype(float)
                if mode=='smooth':
                    if name in ('belt','strap'):
                        a=np.zeros_like(x)
                        a[p.ids]=d
                        separate[name,depth]=a
                    saved.append(d)
                stats,y=m.row(depth,d,inspector)
                states.append(y)
                series.append(dict(body=body,zone=name,request_mm=depth,mode=mode,
                                   scale=scale,return_mm=gain,**stats))
        for row,count in zip(series,inspector.pairs(x,f,states),strict=True):
            row.update(zip(('original_self','self_pairs','new_self','reserve_pairs'),count,strict=True))
        rows+=series
        path=folder/(body+'_'+name+'.npz')
        np.savez_compressed(path,ids=p.ids,levels_mm=levels,delta_mm=np.array(saved,'f'),
                            load=p.w.astype('f'),room_mm=p.limit.astype('f'),fields=p.patch.vectors,
                            axis=p.axis.astype('f'),return_field=p.dual.astype('f'))
        for mode in ('joint','smooth'):
            ramps.append(sample_ramp(p,body,name,mode))
        replayed+=replay(path,x,f,inspector,p,body,name,areas)
        info.append(dict(body=body,zone=name,vertices=len(p.ids),loaded=p.active.sum(),
                         left_free=(area.outlets[:,0]>0).sum(),right_free=(area.outlets[:,1]>0).sum(),
                         global_cap_mm=p.clamp,bytes=path.stat().st_size))
        print(body,name,'prepare_ms',round(1000*prepare,3),flush=True)

    print(body,'seconds',time.perf_counter()-start,flush=True)
    return rows,info,ramps,replayed


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    dest.mkdir()
    rows=[]; info=[]; ramps=[]; replayed=[]
    for b in 'SBT':
        result,meta,ramp,mid=run(dest,b,*args)
        rows+=result
        info+=meta
        ramps+=ramp
        replayed+=mid
    save(dest/'series.csv',rows)
    save(dest/'areas.csv',info)

    save(dest/'ramp.csv',ramps)
    save(dest/'replay.csv',replayed)
    save(dest/'selected.csv',[row for row in rows if row['mode'] in ('smooth','separate')])
    summary=[]
    for mode in (*MODES,'separate'):
        group=[row for row in rows if row['mode']==mode]
        item=dict(mode=mode,cases=len(group))
        for key in ('new_self','reserve_pairs','over_limit_ids','under_load_out_mm','rotated90','balance_cc'):
            item['cases_'+key]=sum(abs(row[key])>.0001 for row in group)
        for key in ('over_limit_mm','under_load_out_mm','balance_cc','bend_max_deg','strain95_pct','edge_max'):
            item['max_abs_'+key]=max(abs(row[key]) for row in group)
        summary.append(item)
    save(dest/'summary.csv',summary)
