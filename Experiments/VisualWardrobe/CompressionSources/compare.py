"""Common full-mesh and local measurements for all captured shapes."""
import sys
from pathlib import Path
import numpy as np
from common import REGIONS, Patch, length, source, volume
from geometry import flux, dot, normal
from series import Inspector, save

METHODS=('python','blender','sop','sop_blur','python_blur','whole','crop','restored')


def read(root,b,zone,method,x):
    path=root/method/(b+'_'+zone+'.npz')
    d=np.zeros_like(x)
    with np.load(path) as cache:
        ids=cache['ids']
        assert (np.diff(ids)>0).all() and ids[-1]<len(x)
        d[ids]=cache['delta_mm']
    return d,path.stat().st_size


def interior(f,n):
    e=f.astype(np.int64).reshape(-1)
    q=np.roll(f,-1,axis=1).astype(np.int64).reshape(-1)
    key=np.minimum(e,q)*n+np.maximum(e,q)
    order=np.argsort(key)
    i=np.flatnonzero(np.diff(key[order])==0)
    return order[i]//3,order[i+1]//3


def angle(n,a,b):
    u=n/length(n)[:,None]
    return np.rad2deg(np.arccos(dot(u[a],u[b]).clip(-1,1)))


def analyze(root,b,zone,x,f,inspector):
    p=Patch.load(root/'vellum'/b/(zone+'.npz'))
    near=np.zeros(len(x),bool)
    near[p.ids]=True
    local=near[f].any(axis=1)
    ix=f[local]
    a,c=interior(ix,len(x))
    base=x[f]
    t=base[local]
    n0=normal(t)
    bend=angle(n0,a,c)
    edges=length(t-np.roll(t,1,axis=1))
    ref=volume(base)
    pressure=p.vectors[:,0,1]
    mask=pressure!=0
    rows=[]; states=[]
    for method in METHODS:
        d,size=read(root,b,zone,method,x)
        y=x+d
        states.append(y)
        if method=='python':
            control=d
        if method=='sop_blur':
            filtered=d
        diff=length(d-control)
        swept=flux(base,d[f])
        balance=volume(y[f])-ref
        np.testing.assert_allclose(swept.sum(),balance,atol=1e-7,rtol=0)
        outward=swept.clip(min=0)
        q=y[ix]
        n=normal(q)
        change=abs(angle(n,a,c)-bend)
        ratio=length(q-np.roll(q,1,axis=1))/edges
        axis=d[p.ids,1]*np.sign(p.center[1])
        peak=-axis[mask].min()
        assert abs(peak-15)<.001 and np.isfinite(change).all()
        rows.append(dict(body=b,zone=zone,method=method,depth_mm=peak,center_mm=-np.median(axis[abs(pressure)>.95]),
            bulge_mm=axis[~mask].max(),inward_cc=-swept.clip(max=0).sum(),outward_cc=outward.sum(),
            local_out_cc=outward[local].sum(),remote_out_cc=outward[~local].sum(),
            local_out_pct=100*outward[local].sum()/outward.sum(),balance_cc=balance,
            middle_cc=volume((x+.5*d)[f])-ref,remote_peak_mm=length(d[~near]).max(),
            max_vs_python_mm=diff.max(),vs_sop_blur_mm=length(d-filtered).max() if method=="python_blur" else "",local_rms_mm=np.sqrt(np.mean(diff[near]**2)),
            bend95_deg=np.percentile(change,95),bend_max_deg=change.max(),
            strain95_pct=100*np.percentile(abs(ratio-1),95),edge_max=ratio.max(),
            rotated90=int((dot(n0,n)<=0).sum()),min_gap_mm=inspector.distance(y[p.ids]).min(),
            changed_ids=int(np.count_nonzero(length(d))),file_bytes=size))
    for row,counts in zip(rows,inspector.pairs(x,f,states),strict=True):
        row.update(zip(('original_self','self_pairs','new_self','reserve_pairs'),counts,strict=True))
    return rows


def main(root,library):
    rows=[]
    for b in 'SBT':
        x,f,*_=source(root,b)
        with np.load(root/'vellum'/b/'Reserve.npz') as z:
            inspector=Inspector(library,z)
        for zone in REGIONS:
            rows+=analyze(root,b,zone,x,f,inspector)
    save(root/'comparison.csv',rows)
    print('compared',len(rows),'surfaces')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
