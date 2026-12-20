"""Read cached morph fields on a fixed, closed P0 surface. No refit on playback."""
from pathlib import Path
import sys
import numpy as np
from geometry import normal, dot, REGIONS, Patch, length, volume, triangles, coefficients, apply, sample
from series import inputs, save


def closed(n,f):
    # Oriented boundary cancellation is required by the swept-volume check.
    e=f.astype(np.int64).ravel()
    q=np.roll(f,-1,axis=1).astype(np.int64).ravel()
    np.testing.assert_array_equal(np.sort(e*n+q),np.sort(q*n+e))


def playback(folder,body,zone,x,f,inspector,load):
    p=Patch.load(folder/(zone+'.npz'))
    table=np.load(folder/(zone+'.npy'))
    active=np.zeros(len(x),bool)
    active[p.ids]=True
    t=x[f[active[f].any(axis=1)]]
    initial=volume(t)
    ramp=np.arange(31)*load/30
    timeline=np.r_[ramp,np.full(60,load),ramp[-2::-1]]
    # Reapply an absolute weight at every sample, including the one-second hold.
    states=np.stack([sample(p,table,a) for a in timeline])
    np.testing.assert_array_equal(states,states[::-1])
    drift=length(states[30:91]-states[30]).max()
    restored=length(states[-1]).max()
    assert drift==restored==0
    targets=np.repeat(x[None],len(ramp),axis=0)
    targets[:,p.ids]+=states[:len(ramp)]
    pairs=inspector.pairs(x,f,targets)
    assert (pairs[:,0]==pairs[0,0]).all()
    rows=[]
    for i,request in enumerate(ramp):
        d=states[i]
        direct=apply(p,coefficients(p,t,request,'balanced'))
        single=sample(p,table[[0,-1]],request)
        err=lambda y:volume(t+triangles(y,p))-initial
        rows.append(dict(body=body,zone=zone,load_mm=load,frame=i,request_mm=request,
                         depth_mm=abs(d[p.vectors[:,0,1]!=0,1]).max(),cache_error_mm=length(d-direct).max(),
                         cache_cc=err(d),single_cc=err(single),single_error_mm=length(single-direct).max(),
                         new_self=pairs[i,2],reserve_pairs=pairs[i,3]))
    def worst(k):
        return max(abs(a[k]) for a in rows)
    summary=dict(body=body,zone=zone,load_mm=load,held_mm=rows[-1]['depth_mm'],hold_drift_mm=drift,
                 released_mm=restored,max_cache_error_mm=worst('cache_error_mm'),max_cache_cc=worst('cache_cc'),
                 max_single_error_mm=worst('single_error_mm'),max_single_cc=worst('single_cc'),
                 new_self=worst('new_self'),reserve_pairs=worst('reserve_pairs'))
    return summary,rows


def transition(folder,body,zone,x,f,inspector):
    # Compare an abrupt shoulder at half influence and the original smooth
    # profile. Keep the central displacement fixed, disable compensation.
    p=Patch.load(folder/(zone+'.npz'))
    local=x[p.ids]
    active=np.zeros(len(x),bool)
    active[p.ids]=True
    faces=f[active[f].any(axis=1)]
    # Pair incident faces on each interior edge of the affected mesh.
    e=faces.astype(np.int64).reshape(-1)
    q=np.roll(faces,-1,axis=1).astype(np.int64).reshape(-1)
    key=np.minimum(e,q)*len(x)+np.maximum(e,q)
    order=np.argsort(key)
    pairs=np.flatnonzero(np.diff(key[order])==0)
    a,b=order[pairs]//3,order[pairs+1]//3
    def bend(t):
        n=normal(t)
        n/=length(n)[:,None]
        return np.rad2deg(np.arccos(dot(n[a],n[b]).clip(-1,1)))
    base=x[faces]
    rows=[]; states=[]
    for name in ('step','smooth','balanced'):
        d=apply(p,[15,0,0])
        if name=='step':
            d[:,1]=np.where(abs(d[:,1])>=7.5,np.sign(d[:,1])*15,0)
        elif name=='balanced':
            d=apply(p,coefficients(p,base,15,name))
        state=x.copy()
        state[p.ids]=local+d
        states.append(state)
        angles=abs(bend(base)-bend(state[faces]))
        rows.append(dict(body=body,zone=zone,mode=name,depth_mm=abs(d[:,1]).max(),
                         balance_cc=volume(state[faces])-volume(base),
                         bend95_deg=np.percentile(angles,95),bend_max_deg=angles.max()))
    for row,count in zip(rows,inspector.pairs(x,f,states),strict=True):
        row.update(new_self=count[2],reserve_pairs=count[3])
    return rows


def main(library,rigs,reserve,bases,dst):
    series=[]; trace=[]; bends=[]
    for body in 'SBT':
        x,f,inspector=inputs(body,library,rigs,reserve,bases)
        closed(len(x),f)
        for zone in REGIONS:
            bends+=transition(dst/body,body,zone,x,f,inspector)
            for load in (15,60):
                summary,rows=playback(dst/body,body,zone,x,f,inspector,load)
                series.append(summary)
                trace+=rows
        print(body,'completed',flush=True)
    save(dst/'transition.csv',bends)
    save(dst/'hold.csv',series)
    save(dst/'trace.csv',trace)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
