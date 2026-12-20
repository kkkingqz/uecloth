"""Moving V03.3 pressure masks in P0 material coordinates, millimetres."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Coverage'))
from bands import Area, Fields, layout, inputs, save, width, outlets, smooth, length, dot, volume, triangles

DEPTH={'cuff':5.,'belt':15.,'front':15.,'overlap':15.}


class Travel:
    """One translation coordinate per footprint. The belt and strap move together."""
    def __init__(self,x,rig,controls):
        self.x=x
        self.rest=layout(x,rig,controls)
        j=dict(zip(rig['labels'],rig['bone_heads_cm']*10))
        axis=j['wrist.L']-j['lowerarm01.L']
        self.e=axis/length(axis)
        rel=x-(j['lowerarm01.L']+.48*axis)
        self.s=self.rest['cuff'].offset
        self.cuff=width(length(rel-self.s[:,None]*self.e),74.,12.)*(rig['mobility']>0)
        self.z=self.rest['belt'].offset
        self.h=x[:,2]-float(rig['bust_z'])*10
        arm=np.array([k.startswith(('upperarm','lowerarm','wrist','finger','thumb')) for k in rig['labels']])
        aw=(arm[rig['indices']]*rig['weights']).sum(1)
        self.g=(rig['mobility']>0)*smooth((.55-aw)/.5)*smooth((1-controls['region_weights'][:,0])/.5)
        self.g*=width(x[:,0],249,37)
        self.dir=self.rest['belt'].direction
        self.vertical=np.array([0.,0.,1.])
        self.angle=self.rest['front'].offset
        front=-np.min(x[(abs(self.h)<45)&(self.g>.9),1])
        self.projection=.35+.65*smooth((-x[:,1]/front-.58)/.42)
        ring=(abs(self.z)<25)&(self.g>.9)
        cy=.5*(x[ring,1].min()+x[ring,1].max())
        self.arc=np.arctan2(x[:,0],cy-x[:,1])*np.median(np.hypot(x[ring,0],x[ring,1]-cy))

    def at(self,zone,t):
        if zone not in DEPTH:
            if t!=0:
                raise ValueError((zone,t))
            return self.rest[zone],self.vertical,np.zeros(len(self.z))
        if zone=='cuff':
            s=self.s-t
            g=self.cuff
            area=Area(g*width(s,16,11),g[:,None]*outlets(s,16,42),
                      self.rest['cuff'].direction,s,g*(abs(s)<6))
            return area,self.e,g*width(s,58,42)
        g=self.g
        if zone=='front':
            h=self.h-t
            face=width(self.angle,63,27)
            profile=g*width(h,80,42)
            sides=outlets(self.angle,63,60)*profile[:,None]
            area=Area(profile*self.projection*face,sides,self.dir,self.angle,profile*(abs(h)<35)*face)
            return area,self.vertical,g*width(h,125,65)*width(self.angle,100,55)
        z=self.z-t
        belt=Area(g*width(z,50,28),g[:,None]*outlets(z,50,70),self.dir,z,g*(abs(z)<18))
        carry=g*width(z,120,70)
        if zone=='belt':
            return belt,self.vertical,carry
        if zone!='overlap':
            raise ValueError(zone)
        theta=np.deg2rad(24)
        u=self.arc*np.cos(theta)-z*np.sin(theta)
        v=self.arc*np.sin(theta)+z*np.cos(theta)
        track=g*width(v-60,175,55)
        strap=track*width(u,18,13)
        demand=belt.load+strap
        rim=np.maximum(belt.outlets.sum(1),track*outlets(u,18,48).sum(1))
        rim*=smooth((abs(z)-50)/16)
        rim*=1-width(u,34,16)*width(v-60,191,16)
        rim[demand>0]=0
        core=np.minimum(belt.core,track*(abs(u)<6))
        area=Area(demand,np.stack([rim*(z<0),rim*(z>=0)],axis=1),self.dir,z,core)
        return area,self.vertical,np.maximum(carry,g*width(u,66,48)*width(v-60,205,60))


def advance(position,held,target,load,limit):
    """Bounded translation. The remainder changes the contacting material IDs."""
    if not np.isfinite([position,held,target,load,limit]).all() or not (0<=load<=1 and limit>=0):
        raise ValueError((position,held,target,load,limit))
    return float(np.clip(held+target-position,-limit*load,limit*load))


class Sample(Fields):
    def __init__(self,x,f,room,track,zone,center,taper=True):
        area,self.travel,carry=track.at(zone,center)
        if area.include is not None:
            raise ValueError('unknown extra support')
        area.include=carry>0
        super().__init__(x,f,area,room)
        self.carry=carry[self.ids]
        # spread() updates only vertices that were free. Without a taper
        # the last nonzero neighbour survives until the exact crossing.
        if taper:
            weight=area.outlets[self.ids].sum(1)[:,None]
            gate=smooth(weight/.08)
            rim=weight*self.axis
            for _ in range(2):
                full=np.vstack([rim,np.zeros(3)])
                total=np.zeros_like(full)
                np.add.at(total,self.src,full[self.dst])
                rim=.5*(rim+total[:-1]/self.degree[:,None])*gate
            amp=12*length(rim)
            self.dual=rim*(self.envelope(amp)/np.maximum(amp,1.e-12))[:,None]
            self.dual_add=triangles(self.dual,self.patch)

    def limit_after_transport(self,x,ins,drag):
        # The resting depth map alone ignores approach to the inner shell
        # when the outer surface is carried along a tapered part of the body.
        moved=x[self.ids]+(drag*self.carry)[:,None]*self.travel
        self.limit=np.minimum(self.limit,.8*ins.distance(moved))

    def shape(self,depth,drag):
        if not (0<=depth<=30 and np.isfinite(drag)):
            raise ValueError((depth,drag))
        if not depth or not self.dual.any():
            if drag:
                raise ValueError("drag without pressure")
            return np.zeros_like(self.axis),0.,0.
        shear=(drag*self.carry)[:,None]*self.travel
        moved=self.original+triangles(shear,self.patch)
        def inside(q):
            return -self.axis*self.capped(q,'smooth')[:,None]
        def at(q):
            return moved+triangles(inside(q),self.patch)
        # Conserve the volume of the unloaded mesh including the axial transport.
        def balance(t):
            return volume(t)-self.rest_volume
        t=at(depth)
        if balance(t)>0:
            raise ValueError("transport alone adds more volume than the requested indentation")
        if balance(t+12*self.dual_add)<0:
            lo,hi=0.,depth
            if balance(moved+12*self.dual_add)<0:
                raise ValueError("insufficient outlets for transport")
            for _ in range(20):
                mid=.5*(lo+hi)
                if balance(at(mid)+12*self.dual_add)>=0: lo=mid
                else: hi=mid
            depth=lo
            t=at(depth)
        # Along one return field signed volume is cubic, so evaluate the
        # polynomial instead of traversing all triangles on every iteration.
        values=[balance(t+i*self.dual_add) for i in (0,4,8,12)]
        assert np.all(np.diff(values)>0)
        d1,d2,d3=[np.diff(values,n=k)[0] for k in (1,2,3)]
        lo,hi=0.,3.
        for _ in range(32):
            u=.5*(lo+hi)
            if values[0]+u*(d1+(u-1)*(.5*d2+(u-2)*d3/6))>0: hi=u
            else: lo=u
        gain=2*(lo+hi)
        return (inside(depth)+shear+gain*self.dual).astype('f').astype(float),depth,gain


def body_inputs(body,lib,rigs,reserve,basis):
    x,f,inspector=inputs(body,lib,rigs,reserve,basis)
    with np.load(rigs/body/'rig.npz') as source:
        rig={k:source[k] for k in ['weights','indices','labels','bone_heads_cm','mobility','waist_z','bust_z']}
    controls=dict(np.load(reserve/body/'controls.npz'))
    room=np.minimum(controls['depth_mm'],.8*inspector.distance(x))
    return x,f,inspector,room,Travel(x,rig,controls)
