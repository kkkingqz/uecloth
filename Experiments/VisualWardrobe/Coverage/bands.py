"""V03.3 material coordinates. P0, Anny axes, millimetres. No garment mesh."""
import sys
from dataclasses import dataclass
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'CompressionSources'),str(root/'StaticCompression')]
from spread import spread
from geometry import smooth, length, dot, normal, volume, triangles, Patch, flux
from series import inputs, save


@dataclass
class Area:
    load: np.ndarray         # inward distance requested per mm
    outlets: np.ndarray      # two outward profiles
    direction: np.ndarray    # local outward unit vector
    offset: np.ndarray       # signed position across the band
    core: np.ndarray         # material strip sampled for the median
    include: np.ndarray | None = None


def unit(a):
    return a/np.maximum(1.e-9,length(a))[:,None]


def width(s,half,fade):
    return smooth((half-abs(s))/fade)


def outlets(s,half,space):
    d=(abs(s)-half)/space
    q=smooth(2*d)*smooth(2-2*d)
    return np.stack([q*(s<0),q*(s>0)],axis=1)


def layout(x,rig,controls):
    joints=dict(zip(rig['labels'],rig['bone_heads_cm']*10))
    a=joints['lowerarm01.L']
    axis=joints['wrist.L']-a
    e=axis/length(axis)
    offset=x-(a+.48*axis)
    s=offset@e
    radial=offset-s[:,None]*e
    mobile=rig['mobility']>0
    # Narrow 32 mm circumferential cuff, centred on the V01.3 forearm plane.
    gate=width(length(radial),74.,12.)*mobile
    cuff=Area(gate*width(s,16,11),gate[:,None]*outlets(s,16,42),unit(radial),s,gate*(abs(s)<6))

    waist=float(rig['waist_z'])*10
    z=x[:,2]-waist
    # Remove the arms by skin weights, not by cutting the torso at a fixed X.
    arm=np.array([k.startswith(('upperarm','lowerarm','wrist','finger','thumb')) for k in rig['labels']])
    aw=(arm[rig['indices']]*rig['weights']).sum(1)
    gate=mobile*smooth((.55-aw)/.5)*smooth((1-controls['region_weights'][:,0])/.5)
    gate*=width(x[:,0],249,37)
    ring=(abs(z)<25)&(gate>.9)
    cy=.5*(x[ring,1].min()+x[ring,1].max())
    vec=x-[0.,cy,0.]
    vec[:,2]=0
    radius=length(vec)
    direction=unit(vec)
    phi=np.arctan2(vec[:,0],-vec[:,1])
    # 100 mm wide belt, fading towards each edge.
    belt=Area(gate*width(z,50,28),gate[:,None]*outlets(z,50,70),direction,z,gate*(abs(z)<18))

    # A continuous sheath with no lateral outlet. Transport along the torso
    # to the adjacent uncovered rows. The sealed variant blocks these as well.
    h=x[:,2]-float(rig['bust_z'])*10
    front_extent=-np.min(x[(abs(h)<45)&(gate>.9),1])
    prominence=smooth((-x[:,1]/front_extent-.58)/.42)
    profile=gate*width(h,80,42)
    shell=profile*(.35+.65*prominence)
    free=gate[:,None]*outlets(h,80,70)
    core=profile*(abs(h)<35)
    sheath=Area(shell,free,direction,h,core)
    uniform=Area(profile,free,direction,h,core)
    sealed=Area(shell,np.zeros_like(free),direction,h,core)

    # Same sagittal pressure profile. Confine return to the lateral windows.
    angle=np.rad2deg(phi)
    face=width(angle,63,27)
    sides=outlets(angle,63,60)*profile[:,None]
    front=Area(shell*face,sides,direction,angle,core*face)

    # Diagonal strip 36 mm across, 350 mm along. Use material azimuth, so
    # the same width is applied regardless of the torso's projected width.
    arc=phi*np.median(radius[ring])
    theta=np.deg2rad(24)
    u=arc*np.cos(theta)-z*np.sin(theta)
    v=arc*np.sin(theta)+z*np.cos(theta)
    track=gate*width(v-60,175,55)
    strap=Area(track*width(u,18,13),track[:,None]*outlets(u,18,48),direction,u,track*(abs(u)<6))
    # First exclude the union of loaded points, then normalize the shared
    # profile. Retain the two half spaces of the belt as an audit partition.
    demand=belt.load+strap.load
    rim=np.maximum(belt.outlets.sum(1),strap.outlets.sum(1))
    rim*=smooth((abs(z)-50)/16)
    rim*=1-width(u,34,16)*width(v-60,191,16)
    rim[demand>0]=0
    both=Area(demand,np.stack([rim*(z<0),rim*(z>=0)],axis=1),direction,z,
              np.minimum(belt.core,strap.core),
              (belt.outlets+strap.outlets).sum(1)>0)
    return dict(cuff=cuff,belt=belt,sheath=sheath,front=front,strap=strap,overlap=both,
                uniform=uniform,sealed=sealed)


class Fields:
    def __init__(self,x,f,area,room):
        self.area=area
        keep=(area.load+area.outlets.sum(1))>0
        if area.include is not None:
            keep|=area.include
        self.ids=ids=np.flatnonzero(keep).astype('i')
        assert len(ids) and not np.any((area.load>0)&(area.outlets.sum(1)>0))
        self.w=area.load[ids]
        self.limit=room[ids]
        self.axis=area.direction[ids]
        self.active=self.w>0
        self.core=area.core[ids]>.8
        assert self.core.any() and self.limit[self.active].min()>0
        self.clamp=(self.limit[self.active]/self.w[self.active]).min()
        m=np.full(len(x),len(ids),'i')
        m[ids]=np.arange(len(ids))
        local=f[(m[f]!=len(ids)).any(1)]
        self.original=x[local]
        self.index=local
        self.rest_volume=volume(self.original)
        # Geometry and connectivity are shared by all loads and comparison modes.
        vectors=np.concatenate([-self.w[:,None],area.outlets[ids]],axis=1)[:,:,None]*self.axis[:,None]
        p=Patch(np.zeros(3),ids,vectors.astype('f'),m[local],self.clamp,0,0)
        self.patch=spread(p)
        self.returning=self.patch.vectors[:,1:].astype(float)
        self.rim=self.returning.sum(1)
        assert not self.rim[self.active].any()
        self.add=triangles(self.rim,self.patch)
        # For slope-limited profiles, propagate the nearest allowed upper
        # bound along actual surface edges. Index len(ids) is fixed zero.
        self.src=self.patch.faces.reshape(-1)
        self.dst=np.roll(self.patch.faces,-1,axis=1).reshape(-1)
        self.edge=length(self.original-np.roll(self.original,-1,axis=1)).ravel()
        self.accepted={}
        # Also test a slope budget for the free field at maximum gain.
        amp=length(self.rim)
        ratio=self.envelope(12*amp)/np.maximum(12*amp,1.e-12)
        self.dual=self.rim*ratio[:,None]
        self.dual_add=triangles(self.dual,self.patch)
        self.degree=np.bincount(self.src,minlength=len(ids)+1)[:-1]

    def envelope(self,values,slope=.6):
        # Largest minorant with |d_i-d_j| <= slope*edge_length.
        # Both orientations occur once on the closed mesh.
        cost=slope*self.edge
        q=np.r_[values,0.]
        for _ in range(len(q)):
            nxt=q.copy()
            np.minimum.at(nxt,self.src,q[self.dst]+cost)
            if np.array_equal(q,nxt):
                return q[:-1]
            q=nxt
        raise RuntimeError("edge envelope did not converge")

    def relax(self,d):
        # Round narrow crests without increasing any displacement or changing
        # its sign. A minimum of monotone profiles is itself monotone.
        for _ in range(2):
            v=np.r_[d,0.]
            avg=np.bincount(self.src,weights=v[self.dst],minlength=len(v))[:-1]/self.degree
            d=np.minimum(d,.5*(d+avg))
        return d

    def available(self,mode):
        # Find the request that just fills all permitted return space. Stop
        # increasing pressure there, instead of scaling an already clipped pose.
        if mode not in self.accepted:
            lo,hi=0.,30.
            total=self.original+12*(self.dual_add if mode in ("dual","smooth") else self.add)
            if not self.rim.any():
                hi=0.
            else:
                for i in range(21):
                    mid=hi if i==0 else (lo+hi)/2
                    d=-self.axis*self.capped(mid,mode)[:,None]
                    if volume(total+triangles(d,self.patch))>=self.rest_volume:
                        lo=mid
                        if i==0:
                            break
                    else:
                        hi=mid
            self.accepted[mode]=lo
        return self.accepted[mode]

    def capped(self,depth,mode):
        requested=depth*self.w
        if mode=='raw':
            return requested
        if mode=='global':
            return min(depth,self.clamp)*self.w
        # Exact linear response up to 80% of local capacity. C1 blend to the
        # local cap, always bounded by both depth and the current free layer.
        cap=np.maximum(self.limit,1.e-9)
        t=np.clip((requested/cap-.8)/.4,0,1)
        limited=np.where(requested<=.8*cap,requested,cap*(.8+.4*t-.2*t*t))
        if mode in ('guarded','dual','smooth'):
            limited=self.envelope(limited)
        return self.relax(limited) if mode=='smooth' else limited

    def fit(self,depth,mode):
        if depth<0 or depth>30 or not np.isfinite(depth):
            raise ValueError(depth)
        if mode not in ('raw','limited','global','priority','joint','monotone','guarded','dual','smooth'):
            raise ValueError(mode)
        rim,add=(self.dual,self.dual_add) if mode in ('dual','smooth') else (self.rim,self.add)
        factor=1.
        if depth and mode in ('monotone','guarded','dual','smooth'):
            factor=min(1.,self.available(mode)/depth)
        dist=self.capped(depth*factor,mode)
        push=-self.axis*dist[:,None]
        if mode in ('raw','limited') or not depth or (mode=='priority' and not self.rim.any()):
            return push,1.,0.
        if not self.rim.any():
            return push*0,0.,0.
        # Signed volume is cubic in a single blend factor. Use the exact
        # triangle volume rather than linearizing large radial displacements.
        press=triangles(push,self.patch)
        def balance(a,b):
            return volume(self.original+a*press+b*add)-self.rest_volume
        assert balance(1.,0)<0
        gain=12.
        if balance(1.,gain)<0:
            if mode=='priority':
                return push+gain*rim,1.,gain
            if balance(0.,gain)<=0:
                return push*0,0.,0.
            lo,hi=0.,1.
            for _ in range(25):
                a=.5*(lo+hi)
                if balance(a,gain)>0: lo=a
                else: hi=a
            scale=(lo+hi)*.5
        else:
            scale=1.
            lo,hi=0.,gain
            for _ in range(25):
                b=.5*(lo+hi)
                if balance(1.,b)<0: lo=b
                else: hi=b
            gain=(lo+hi)*.5
        return scale*push+gain*rim,scale*factor,gain
