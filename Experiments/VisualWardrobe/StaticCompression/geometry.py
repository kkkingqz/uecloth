"""Static skin and directional fields, in Anny millimetres. Offline, no solver state."""
from dataclasses import dataclass
import numpy as np

REGIONS=('chest.L','abdomen','glute.L')
LOADS=(5,15,30,60)
MODES=('raw','reserve','limited','side','edge','both','balanced')


def dot(x,y):
    return np.einsum('...i,...i->...',x,y)


def length(x):
    return np.sqrt(dot(x,x))


def normal(t):
    return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])


def volume(t):
    # Signed contribution in cm^3. Differences over the affected faces are
    # sufficient, as the boundary stays fixed. Check against the full mesh.
    return dot(t[:,0],np.cross(t[:,1],t[:,2])).sum()/6000


def flux(t,d):
    # Per-face volume swept during the straight interpolation, in cm^3.
    # The area vector is quadratic in time, so Simpson's rule is exact.
    return dot(d.sum(1),normal(t)+4*normal(t+.5*d)+normal(t+d))/36000


def smooth(x):
    s=np.clip(x,0.,1.)
    return s*s*(3-2*s)


@dataclass
class Patch:
    center: np.ndarray
    ids: np.ndarray
    vectors: np.ndarray
    faces: np.ndarray
    cap: float
    limit_id: int
    reserve_cap: float

    def save(self,path):
        np.savez_compressed(path,center_mm=self.center,ids=self.ids,vectors=self.vectors,
                            faces=self.faces,cap_mm=self.cap,limit_id=self.limit_id,reserve_cap_mm=self.reserve_cap)

    @classmethod
    def load(cls,path):
        with np.load(path) as z:
            return cls(z['center_mm'],z['ids'],z['vectors'],z['faces'],float(z['cap_mm']),int(z['limit_id']),float(z['reserve_cap_mm']))


def patch(x,f,w,depth,gap,zone):
    # One footprint shared by all figures. The only profile-dependent input
    # besides geometry is the V01.3 regional calibration. Mobility is unused.
    sign=1 if zone=='glute.L' else -1
    center=np.average(x,weights=w**3,axis=0)
    u=(x[:,0]-center[0])/54
    v=(x[:,2]-center[2])/46
    r=np.hypot(u,v)
    gate=smooth((w-.03)/.32)
    inward=smooth((1-r)/.75)*gate
    rim=smooth((r-1)/.55)*smooth((2.1-r)/.55)*gate
    # At the perimeter, distribute influence continuously by polar angle.
    # Side and edge point out of the skin and away from the loaded centre.
    cos=u/np.maximum(r,1.e-8)
    sin=v/np.maximum(r,1.e-8)
    modes=np.zeros((len(x),3,3))
    modes[:,0,1]=-sign*inward
    modes[:,1,1]=sign*rim*cos**2
    modes[:,1,0]=.45*rim*cos**3
    modes[:,2,1]=sign*rim*sin**2
    modes[:,2,2]=.45*rim*sin**3
    ids=np.flatnonzero((inward+rim)>0).astype('i')
    mapping=np.full(len(x),len(ids),'i')
    mapping[ids]=np.arange(len(ids))
    local=mapping[f[np.any(mapping[f]!=len(ids),axis=1)]]
    # A common limit keeps the pressure profile smooth at saturation.
    # Leave 20% of the current point-to-shell distance as a test margin.
    mask=np.flatnonzero(inward>0)
    limits=np.minimum(depth[mask],.8*gap[mask])/inward[mask]
    j=limits.argmin()
    assert limits[j]>0 and inward.max()>.99
    return Patch(center,ids,modes[ids].astype('f'),local,float(limits[j]),int(mask[j]),float(np.min(.8*gap[mask]/inward[mask])))


def triangles(x,p):
    # The last local index represents any fixed boundary vertex for deltas.
    # For positions we need the original triangle indices instead.
    return np.r_[x,np.zeros((1,3))][p.faces]


def coefficients(p,t,request,mode):
    """Extract three absolute weights in mm. No dependence on preceding frames."""
    if mode not in MODES or not np.isfinite(request) or request<0:
        raise ValueError((mode,request))
    a=request if mode=='raw' else min(request,p.cap)
    k=np.array([a,0.,0.])
    if mode=='reserve':
        k[0]=min(request,p.reserve_cap)
        return k
    if a==0 or mode in ('raw','limited'):
        return k
    # Preserve signed volume along a selected return direction. The total
    # feasible return at the research cap may be smaller than the deficit.
    q=np.array([0.,float(mode in ('side','both','balanced')),float(mode in ('edge','both','balanced'))])
    basis=p.vectors.astype(float)
    pressed=t+triangles(basis[:,0]*a,p)
    outward=triangles(np.einsum('vki,k->vi',basis,q),p)
    initial=volume(t)
    low,high=0.,12.
    residual=volume(pressed+high*outward)-initial
    if residual<0:
        if mode=='balanced':
            # For fixed return, all press vectors are parallel. Volume then
            # varies affinely in depth, even on triangles touching both fields.
            returned=volume(t+high*outward)-initial
            if returned<=0:
                return np.zeros(3)
            k[0]*=returned/(returned-residual)
        return k+high*q
    for _ in range(23):
        mid=(low+high)*.5
        if volume(pressed+mid*outward)<initial:
            low=mid
        else:
            high=mid
    return k+(low+high)*.5*q


def apply(p,k):
    return np.einsum('vki,k->vi',p.vectors,np.asarray(k,dtype='f')).astype(float)


def bake(p,t):
    # Saturate before interpolation. The lookup has one column per mode.
    end=coefficients(p,t,p.cap,'balanced')
    axis=np.linspace(0.,end[0],9)
    table=np.stack([coefficients(p,t,a,'balanced') for a in axis])
    assert np.all(np.diff(table[:,0])>0) and np.all(np.diff(table[:,1])>=0)
    return table.astype('f')


def sample(p,table,request):
    if not np.isfinite(request) or request<0:
        raise ValueError(request)
    k=np.array([np.interp(request,table[:,0],v) for v in table.T])
    return apply(p,k)
