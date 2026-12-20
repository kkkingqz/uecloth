"""V03.1. Validate unloaded, pressed and restored shapes on the complete mesh."""
import ctypes as ct
import sys
import time
from pathlib import Path
import numpy as np
from geometry import REGIONS, LOADS, MODES, Patch, patch, triangles, volume, normal, length, dot, flux, coefficients, apply, bake
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import save


class Inspector:
    def __init__(self,path,shell):
        lib=ct.CDLL(str(path.resolve()))
        ints=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
        xyz=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
        self.near=lib.nearest
        self.near.argtypes=[ct.c_int,ints,xyz,ct.c_int,xyz,xyz,ints,xyz]
        self.near.restype=None
        self.check=lib.compare_skin
        self.check.argtypes=[ct.c_int,ct.c_int,ints,xyz,ct.c_int,ints,xyz,ct.c_int,xyz,ints]
        self.check.restype=None
        self.f=np.ascontiguousarray(shell['f'],'i')
        self.v=np.ascontiguousarray(shell['v'],float)

    def distance(self,x):
        d=np.empty(len(x))
        self.near(len(self.f),self.f,self.v,len(x),np.ascontiguousarray(x),d,
                  np.empty(len(x),'i'),np.empty(x.shape))
        # Nearest triangle sign is ambiguous at concave edges. Use magnitude
        # for gap and report actual triangle crossings separately.
        return abs(d)

    def pairs(self,x,f,states):
        counts=np.zeros((len(states),4),'i')
        self.check(len(x),len(f),f,x,len(self.f),self.f,self.v,len(states),np.stack(states),counts)
        return counts


def metrics(p,t,local,delta):
    d=triangles(delta,p)
    end=t+d
    swept=flux(t,d)
    dv=volume(end)-volume(t)
    np.testing.assert_allclose(dv,swept.sum(),atol=1e-8,rtol=0)
    # Attribute outward return to the dominant material-space sector.
    mid=t.mean(1)-p.center
    xx,zz=mid[:,0]/54,mid[:,2]/46
    side=abs(xx)>abs(zz)
    pos=swept.clip(min=0)
    n0,n1=normal(t),normal(end)
    cosine=dot(n0,n1)/(length(n0)*length(n1))
    edges=np.roll(t,-1,axis=1)-t
    after=np.roll(end,-1,axis=1)-end
    ratio=length(after)/length(edges)
    press=p.vectors[:,0,1]!=0
    # Peak transverse travel and outward height use the original material IDs.
    outward=delta[:,1]*np.sign(p.center[1])
    assert np.isfinite(ratio).all() and np.isfinite(cosine).all()
    def high(mask):
        return outward[mask].max(initial=0)
    x,z=(local-p.center)[:,[0,2]].T
    lr=np.abs(x)/54>np.abs(z)/46
    return dict(depth_mm=-outward[press].min(),center_mm=-np.median(outward[abs(p.vectors[:,0,1])>.95]),
        left_mm=high(lr&(x>0)),right_mm=high(lr&(x<0)),upper_mm=high(~lr&(z>0)),lower_mm=high(~lr&(z<0)),
        travel_x_mm=abs(delta[:,0]).max(),travel_z_mm=abs(delta[:,2]).max(),
        inward_cc=-swept.clip(max=0).sum(),outward_cc=pos.sum(),balance_cc=dv,
        side_cc=pos[side].sum(),edge_cc=pos[~side].sum(),
        peak_angle_deg=np.rad2deg(np.arccos(np.clip(cosine.min(),-1,1))),rotated90=int((cosine<=0).sum()),
        edge_min=ratio.min(),edge_max=ratio.max(),strain95_pct=100*np.percentile(abs(ratio-1),95))


def inputs(body,library,rigs,reserve,bases):
    with np.load(rigs/body/'rig.npz') as rig, np.load(bases/body/'basis.npz') as basis:
        x=np.ascontiguousarray(rig['vertices_cm'],float)*10
        f=np.ascontiguousarray(rig['faces'],'i')
        x[basis['ids']]+=basis['stand']
    with np.load(reserve/body/'Reserve.npz') as shell:
        inspector=Inspector(library,shell)
    return x,f,inspector


def run(body,library,rigs,reserve,bases,dst):
    start=time.monotonic()
    x,f,inspector=inputs(body,library,rigs,reserve,bases)
    controls=dict(np.load(reserve/body/'controls.npz'))
    depth=controls['depth_mm']
    with np.load(bases/body/'basis.npz') as basis:
        np.testing.assert_array_equal(basis['zones'],controls['zones'][1:])
        mobile_ids=basis['ids']
    gap=inspector.distance(x)
    vol=volume(x[f])
    original=inspector.pairs(x,f,[x])[0]
    assert original[3]==0
    print(body,vol,original,flush=True)
    rows=[]; info=[]
    folder=dst/body
    folder.mkdir()
    for zone in REGIONS:
        w=controls['region_weights'][:,list(controls['zones']).index(zone)].astype(float)
        before=time.monotonic()
        p=patch(x,f,w,depth,gap,zone)
        name=folder/(zone+'.npz')
        p.save(name)
        p=Patch.load(name)
        ids=p.ids
        assert np.isin(ids,mobile_ids).all()
        local=x[ids]
        active=np.zeros(len(x),bool)
        active[ids]=True
        t=x[f[active[f].any(axis=1)]]
        assert len(t)==len(p.faces)
        table=bake(p,t)
        np.save(folder/(zone+'.npy'),table)
        print(zone,'prepare_ms',1000*(time.monotonic()-before),flush=True)
        info.append(dict(body=body,zone=zone,vertices=len(ids),faces=len(t),input_volume_cc=vol,
                    original_self=original[0],original_core=original[3],cap_mm=p.cap,reserve_mm=p.reserve_cap,balanced_mm=table[-1,0],
                    limit_id=p.limit_id,map_at_limit_mm=depth[p.limit_id],gap_at_limit_mm=gap[p.limit_id],
                    limit_by='map' if depth[p.limit_id]<=.8*gap[p.limit_id] else 'reserve',
                    x_mm=p.center[0],y_mm=p.center[1],z_mm=p.center[2],bytes=name.stat().st_size))
        series=[]; states=[]
        for request in LOADS:
            for mode in MODES:
                k=coefficients(p,t,request,mode)
                delta=apply(p,k)
                target=x.copy()
                target[ids]+=delta
                states.append(target)
                values=metrics(p,t,local,delta)
                full=volume(target[f])-vol
                np.testing.assert_allclose(full,values['balance_cc'],atol=1.e-7,rtol=0)
                d=inspector.distance(target[ids])
                row=dict(body=body,zone=zone,request_mm=request,mode=mode,
                         side_gain_mm=k[1],edge_gain_mm=k[2],**values,
                         min_gap_mm=d.min(),map_excess_mm=np.maximum(-delta[:,1]*np.sign(p.center[1])-depth[ids],0).max(),
                         unmet_mm=max(0.,request-values['depth_mm']))
                if mode not in ('raw','reserve'):
                    assert row['map_excess_mm']<1.e-4
                series.append(row)
        for row,counts in zip(series,inspector.pairs(x,f,states),strict=True):
            row.update(zip(('original_self','self_pairs','new_self','reserve_pairs'),counts,strict=True))
            rows.append(row)
        print(zone,round(p.cap,2),info[-1]['limit_by'],[(r['request_mm'],r['mode'],int(r['new_self']),int(r['reserve_pairs']),
            r['rotated90'],round(r['balance_cc'],2)) for r in series if r['mode']=='balanced' or (r['mode']=='raw' and r['request_mm']==60)],flush=True)
    print(body,'seconds',time.monotonic()-start,flush=True)
    return rows,info


def main(library,rigs,reserve,bases,dst):
    dst.mkdir()
    rows=[]; info=[]
    for b in 'SBT':
        cases,patches=run(b,library,rigs,reserve,bases,dst)
        rows+=cases; info+=patches
    save(dst/'patches.csv',info)
    save(dst/'series.csv',rows)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
