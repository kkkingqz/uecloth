"""V03.5. Keep UE pose, gravity and motion separate. Anny axes in mm."""
import ctypes as ct
from pathlib import Path
from dataclasses import replace
import sys
import numpy as np
from scipy.sparse import csr_matrix
lab=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(lab/'MovingContact'),str(lab/'Reserve')]
from slide import Sample, Travel, advance, DEPTH, dot, length, volume, save, smooth
from series import Inspector
from measure import Measure
from motion import correction, skin_matrix, column
from geometry import normal

def shot_type(joints):
    return np.dtype([('m','<f4',(joints,3,4)),('base','<f4',(68558,3)),('layers','<f4',(3,26767,3))])


COUNTS='self reserve self_vs_gravity reserve_vs_gravity self_vs_free reserve_vs_free self_vs_bounded reserve_vs_bounded self_vs_mild reserve_vs_mild'.split()


def unit(q):
    return q/np.maximum(length(q)[:,None],1e-12)


def rms(d):
    return np.sqrt(dot(d,d).mean())


def cap(d,gap):
    """Length budget applied to inertia only, before adding garment transport."""
    mag=length(d)
    return d*np.minimum(1.,.8*gap/np.maximum(mag,1.e-12))[:,None]


def gentle(d):
    # Optional whole-body visual amplitude control. Near zero the slope is one.
    return d/np.sqrt(1+dot(d,d)/144.)[:,None]


def broad(d,carry,load):
    return d*(1-.65*load*carry[:,None])


def soften(d,axis,w,carry,load):
    # Preserve more tangential than radial movement. The neighbour weight
    # vanishes at the far edge. The probe does not modify the UE spring state.
    weight=load*(1-(1-smooth(w/.8))*(1-.35*carry))
    radial=axis*dot(d,axis)[:,None]
    return d-weight[:,None]*(.55*d+.30*radial)


class Data:
    def __init__(self,body,folder,lib,motion,reserve,basis):
        self.body=body
        self.folder=folder
        rig=dict(np.load(motion/body/'rig.npz'))
        guard=dict(np.load(motion/body/'Reserve.npz'))
        controls=dict(np.load(reserve/body/'controls.npz'))
        self.depth=controls['depth_mm']
        self.ins=Inspector(lib,guard)
        self.f=np.ascontiguousarray(rig['faces'],'i')
        self.fix=correction(guard['v'],rig)
        self.skin=skin_matrix(dict(vertices_cm=guard['v']/10,indices=guard['indices'],
                                   weights=guard['weights'],labels=rig['labels']))
        self.ids=np.load(basis/body/'basis.npz')['ids']
        wt=rig['weights'].astype(float)
        wt/=wt.sum(1,keepdims=True)
        i,k=np.nonzero(wt)
        self.w=csr_matrix((wt[i,k],(i,rig['indices'][i,k])),shape=(len(wt),len(rig['labels'])))
        self.joints=len(rig["labels"])
        stand=self.read('stand')
        pos,_,_=self.layers(stand[0])
        self.track=Travel(pos,rig,controls)
        self.rest=pos
        self.pairs=ct.CDLL(str(lib)).classify
        self.pairs.argtypes=[ct.c_int,ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p,
                             ct.c_int,ct.c_void_p,ct.c_void_p]
        self.pairs.restype=None

    def read(self,clip):
        path=self.folder/(self.body+'_'+clip+'.bin')
        with path.open('rb') as f:
            size,=np.fromfile(f,'<i4',1)
            np.testing.assert_array_equal(np.fromfile(f,'<i4',len(self.ids)),self.ids)
            offset=f.tell()
        layout=shot_type(self.joints)
        assert path.stat().st_size==offset+int(size)*layout.itemsize
        return np.memmap(path,dtype=layout,offset=offset,shape=(int(size),),mode='r')

    def layers(self,shot):
        target=shot['base'].astype(float)*10
        a,b,c=shot['layers'].astype(float)*10
        target[self.ids]+=a
        d=np.zeros((2,*target.shape))
        d[:,self.ids]=np.stack([b-a,c-a])
        return target,d[0],d[1]

    def counts(self,states):
        v=np.ascontiguousarray(states,float)
        ins=self.ins
        out=np.empty((len(v),len(COUNTS)),'i')
        assert v.shape[1:]==(68558,3) and np.isfinite(v).all() and len(v)>=4
        self.pairs(v.shape[1],len(self.f),self.f.ctypes.data,len(ins.f),ins.f.ctypes.data,
                   ins.v.ctypes.data,len(v),v.ctypes.data,out.ctypes.data)
        return [dict(zip(COUNTS,r,strict=True)) for r in out]


class Pose:
    def __init__(self,data,shot):
        self.data=data
        self.x,self.base,self.strong=data.layers(shot)
        t=shot['m'].astype(float)
        data.ins.v=np.ascontiguousarray(data.fix(data.skin@column(t)*10,t))
        self.rotation=(data.w@t[:,:,:3].reshape(-1,9)).reshape(-1,3,3)
        self.gap=data.ins.distance(self.x)
        self.room=np.minimum(data.depth,.8*self.gap)

    def at(self,zone,center):
        a,travel,carry=self.data.track.at(zone,center)
        axis=unit(np.einsum('nij,nj->ni',self.rotation,a.direction))
        return replace(a,direction=axis),unit(self.rotation@travel),carry

    def patch(self,zone,center):
        p=Sample(self.x,self.data.f,self.room,self,zone,center)
        p.travel=p.travel[p.ids]
        return p


def refit(p,x,ins,depth,drag):
    # Composite relative to this animated surface, preserving its signed
    # volume. Re-evaluate the free distance before and after translation.
    p.original=x[p.index]
    p.rest_volume=volume(p.original)
    p.edge=length(p.original-np.roll(p.original,-1,axis=1)).ravel()
    p.limit=np.minimum(p.limit,.8*ins.distance(x[p.ids]))
    p.limit_after_transport(x,ins,drag)
    return p.shape(depth,drag)


def state(delta,p,load,kind):
    out=delta.copy()
    ids=p.ids
    if kind=='lock':
        out[ids[p.active]]*=1-load
    elif kind=='broad':
        out[ids]=broad(delta[ids],p.carry,load)
    elif kind=='soft':
        out[ids]=soften(delta[ids],p.axis,p.w,p.carry,load)
    return out


def bands(p):
    return dict(core=p.core,edge=p.active & ~p.core,near=(~p.active)&(p.carry>.35),
                far=(~p.active)&(p.carry<=.35))


def measure_states(pose,zone,target,load,drag,strong):
    import copy
    data=pose.data
    x=pose.x
    d=pose.strong if strong else pose.base
    bounded=cap(d,pose.gap)
    mild=cap(gentle(d),pose.gap)
    f=data.f
    p=pose.patch(zone,target-drag)
    depth=DEPTH[zone]*load
    ids=p.ids
    obs=Measure(x,f,p,None,'moving')
    local=bands(p)
    # Base references occupy positions 0,1,2,3 for the exact pair-set audit.
    controls={'gravity':np.zeros_like(d),'free':d,'bounded':bounded,'mild_free':mild}
    press,accepted,gain=refit(copy.copy(p),x,data.ins,depth,drag)
    configurations=[(k,v,None) for k,v in controls.items()]
    configurations+=[('pressed',controls['gravity'],press),('add',d,press),
                     ('lock',state(d,p,load,'lock'),press),('soft',state(d,p,load,'soft'),press),
                     ('refit',state(d,p,load,'soft'),None),('safe',state(bounded,p,load,'soft'),None),
                     ('wide',state(bounded,p,load,'broad'),None),('mild',state(mild,p,load,'broad'),None)]
    rows=[]
    states=[]
    for kind,dyn,pressure in configurations:
        base=x+dyn
        q=accepted
        g=gain
        if kind in controls:
            pressure=np.zeros_like(press)
            q=g=0.
        elif pressure is None:
            patch=copy.copy(p)
            if kind in ('safe','wide','mild'):
                # Spend the common depth map only once. The carried direction
                # can cease to be orthogonal to the pressure axis after posing.
                axial=(drag*p.carry)[:,None]*p.travel
                patch.limit=np.minimum(p.limit,np.maximum(0,p.limit+dot(dyn[ids]+axial,p.axis)))
            pressure,q,g=refit(patch,base,data.ins,depth,drag)
        y=base.copy()
        y[ids]+=pressure
        states.append(y)
        actual=(y-x)[ids]
        # Measure normals/edges against gravity. Compare the volume of the
        # contact contribution against the matched dynamic baseline separately.
        tri=y[obs.ix]
        nm=normal(tri)
        ratio=length(tri-np.roll(tri,1,axis=1))/obs.edges
        from measure import bend
        angles=abs(bend(nm,obs.a,obs.b)-obs.bend)
        dropped=dot(pressure,p.axis)
        under=dot(actual,p.axis)
        row=dict(mode=kind,accepted_mm=q,gain_mm=g,peak_mm=length(actual).max(),
                 core_depth_mm=-np.median(under[p.core]),
                 contact_depth_mm=-np.median(dropped[p.core]),
                 demand_gap_mm=(depth*p.w+dropped)[p.active].max(initial=0),
                 outward_mm=under[p.w>=.5].max(initial=0),
                 over_room_mm=(-under-p.limit)[p.active].max(initial=0),
                 min_gap_mm=data.ins.distance(y[ids]).min(),
                 volume_pressure_cc=volume(y[p.index])-volume(base[p.index]),
                 volume_free_cc=volume(y[f])-volume((x+d)[f]),
                 bend_deg=angles.max(),edge_max=ratio.max(),edge_min=ratio.min(),
                 rotated90=(dot(nm,obs.n)<=0).sum(),carry_mm=np.median(dot(pressure,p.travel)[p.core]))
        for name,mask in local.items():
            if not mask.any():
                row[name+'_mm']=row[name+'_dyn_mm']=''
                continue
            row[name+'_mm']=rms((actual-press)[mask])
            row[name+'_dyn_mm']=rms(dyn[ids[mask]])
        baseline=mild if kind=='mild' else bounded if kind in ('safe','wide') else d
        row['volume_reference_cc']=volume(y[f])-volume((x+baseline)[f])
        rows.append(row)
    for r,hits in zip(rows,data.counts(states),strict=True):
        r.update(hits)
    return rows
