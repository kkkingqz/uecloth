"""Evaluate shape snapshots from the uninterrupted control trace. No integration of new physics."""
from model import *
from concurrent.futures import ProcessPoolExecutor
from scipy.optimize import brentq
from layers import rms
import time

LOW=[0,347,489,575,583,584,585,586,587,588,593,603,620,663,680,699,717,770,811,852,878,902,910,918,932,941,948,962,992,993,1053]
HIGH=[0,59,117,167,212,213,224,235,247,248,249,262,293,584,585,586,587,717,878,902,910,918,932,941,948,962,992,993,1053]


def balance(base,faces,ids,press,rim):
    # V03.5 signed-volume correction on current geometry. Only affected faces contribute.
    # Do not increase the return beyond the prepared bulge without reducing the request.
    p=base.copy()
    ref=volume(p[faces])
    def error(a,b):
        p[ids]=base[ids]+a*press+b*rim
        return volume(p[faces])-ref
    if not np.any(press):
        return 0.,0.
    low=error(1,0)
    high=error(1,1)
    if low>=0:
        return 0.,0.
    if high<0:
        if error(0,1)<=0:
            return 0.,0.
        return brentq(lambda a:error(a,1),0,1),1.
    return 1.,brentq(lambda b:error(1,b),0,1)


def free_surface(m,pose,x,d,ids):
    t=pose.matrix_cm.astype(float)
    m.ins.v=np.ascontiguousarray(m.fix(m.shell@column(t)*10,t))
    # Restrict the expensive gap query to non-zero inertia and the fitted patch.
    ix=np.union1d(ids,np.flatnonzero(np.any(d!=0,axis=1)))
    gap=np.zeros(len(x))
    gap[ix]=m.ins.distance(x[ix])
    bounded=d.copy()
    bounded[ix]=cap(d[ix],gap[ix])
    return gap,bounded,x+bounded,m.ins.v


def snapshot(m,pose,x,d,k,*,shared=None):
    ids=m.ids
    t=pose.matrix_cm.astype(float)
    # A moving outfit shares one body query across its layers.
    gap,bounded,free,m.ins.v=free_surface(m,pose,x,d,ids) if shared is None else shared
    travel=k['up']
    axis=k['axis']
    rot=(m.cloth@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
    y0=m.guide-m.bind@m.rest
    y1=m.p['return_xyz_mm']-m.bind@m.p['skin_mm']
    rim=mul(k['r'],m.rim)
    core=m.core
    def state(mode):
        active=mode in ('curve','total')
        if active:
            level=k['pressure']
            # Use a broad carry field through the contact and fade at its edges.
            carry=m.near@(level*m.w)
            # V08.3 replay can supply local tissue displacement from measured cloth.
            # Its shape is independent of the scalar guide offset on the garment.
            shear=k.get("local_held",k["held"])*travel*np.minimum(1.,(m.near@m.w)*1.5)[:,None]
        else:
            level=m.active.astype(float)*(k['gain'] if mode=='baked' else 0.)
            carry=m.near@(level*m.w)
            shear=np.zeros_like(travel)
        dyn=bounded[ids]*(1-.65*carry[:,None])
        base=free.copy()
        base[ids]=x[ids]+dyn
        request=m.press*level
        room=np.minimum(m.depth,.8*gap[ids])
        allowed=np.maximum(0,room+dot(dyn+shear,axis))
        if active:
            allowed=np.minimum(allowed,.8*m.ins.distance(base[ids]+shear))
            push=shear-axis*np.minimum(allowed,request)[:,None]
            if mode=='total':
                # Also compensate the volume lost or gained by attenuation. Reduce the
                # combined effect if the existing outlets cannot offset the displacement.
                a,b=balance(free,m.faces,ids,push+dyn-bounded[ids],rim)
                dyn=bounded[ids]+a*(dyn-bounded[ids])
                base[ids]=x[ids]+dyn
            else:
                a,b=balance(base,m.faces,ids,push,rim)
            delta=a*push+b*rim
        else:
            a=b=float(level.max())
            delta=mul(k['r'],m.p['delta_mm'])*a
        body=base.copy()
        body[ids]+=delta
        # Interpolate offsets in a moving local frame, never the two world-space surfaces.
        weight=(m.follow@level)*m.fade if active else np.full(len(y0),a)
        if active:
            weight*=a
        offset=y0+(y1-y0)*weight[:,None]
        cloth=m.bind@body+mul(rot,offset)
        # Only the non-retained part passes over the current skin. No second addition of carry.
        if active:
            slide=(k['travel']-k['held'])*m.fade[:,None]*(m.follow@(travel*m.w[:,None]))*k['gain']
            cloth+=a*slide
        actual=body[ids]-x[ids]
        stress=strain(m.g,cloth)
        ratio=(stress/m.envelope).max(1)
        tri=m.held_tri
        def dv(v,w):
            return volume(v[m.faces])-volume(w[m.faces])
        row=dict(item=m.key[:3],body=m.b,step=pose.step,mode=mode,
                 pressure=m.weights@level,core_dyn_mm=rms(dyn[core]),free_dyn_mm=rms(bounded[ids][core]),
                 indent_mm=-np.median(dot(delta,axis)[core]),peak_mm=(-dot(delta,axis)).max(),
                 carry_mm=np.median(dot(delta,travel)[core]),bulge_mm=length(b*rim).max(),
                 used=a,return_scale=b,unmet_mm=(request+dot(delta,axis)).max(),
                 over_room_mm=np.maximum(-dot(actual,axis)-room,0).max(),
                 suppressed_cc=dv(base,free),pressure_cc=dv(body,base),total_cc=dv(body,free),
                 skin_delta_mm=length(body[ids]-free[ids]).max(),peak_cap=ratio[tri].max(),
                 over_pct=100*np.average(ratio[tri]>1,weights=m.g['area_mm2'][tri]),
                 work_pct=100*np.average((stress[tri]>m.warp[tri]).any(1),weights=m.g['area_mm2'][tri]))
        return body,cloth,row
    if shared is not None:
        return state('total')
    return [state(mode) for mode in ('free','baked','curve','total')]


def samples(job):
    out,key,steps=job
    m=Model(key[:3],key[-1])
    trace=list(csv.DictReader(open(out/'metrics'/(key+'.csv'))))
    pressure=np.load(out/'cache'/(key+'.npy'),mmap_mode='r')
    rows=[]
    for pose in motion(stream/'parts',m.b):
        i=pose.step
        if i not in steps: continue
        x,d,_=m.reader.at(pose)
        r=trace[i]
        m.prev=float(trace[i-1]['drive_mm'])
        m.hold=float(trace[i-1]['carry_mm'])
        k=m.drive(pose,x,d)
        np.testing.assert_array_equal(k['pressure'].astype('<f4'),pressure[i])
        assert abs(k['held']-float(r['carry_mm']))<3.e-7
        values=snapshot(m,pose,x,d,k)
        if k['gain']==0:
            for v in values[1:]:
                np.testing.assert_array_equal(values[0][0],v[0])
                np.testing.assert_array_equal(values[0][1],v[1])
        rows.extend(v[2] for v in values)
        body=np.stack([v[0][m.ids] for v in values])
        cloth=np.stack([v[1] for v in values])
        assert np.isfinite(body).all() and np.isfinite(cloth).all()
        np.savez(out/'samples'/f'{key}_{i}.npz',skin_mm=body,cloth_mm=cloth,ids=m.ids,held=m.held)
        print(key,i,flush=True)
    return rows


if __name__=='__main__':
    out=Path(sys.argv[1])
    jobs=[(out,code+'_'+b,steps) for b in 'SBT' for code,steps in [('W44',LOW),('W09',HIGH)]]
    with ProcessPoolExecutor(max_workers=6) as pool:
        save(out/'metrics/surface.csv',[r for group in pool.map(samples,jobs) for r in group])
