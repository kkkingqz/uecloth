"""Specialize the V09.6.2 path for a continuous outfit. All positions in mm."""
import ctypes as ct
from types import SimpleNamespace
import numpy as np
from scipy.optimize import brentq
from scipy.spatial import cKDTree
from live import Character, Project, DisplayFit, mul, cap, length, wp, clock
from fit_surface import column, dot


@wp.kernel
def nearest(mesh:wp.uint64, q:wp.array[wp.vec3], d:wp.array[float]):
    i=wp.tid()
    hit=wp.mesh_query_point_no_sign(mesh,q[i],3000.)
    d[i]=-1.
    if hit.result:
        d[i]=wp.length(q[i]-wp.mesh_eval_position(mesh,hit.face,hit.u,hit.v))


class Reserve:
    def __init__(self,ins):
        self.x=wp.array(ins.v,dtype=wp.vec3)
        self.mesh=wp.Mesh(self.x,wp.array(ins.f.ravel(),dtype=wp.int32))
        self.start=wp.Event(enable_timing=True)
        self.end=wp.Event(enable_timing=True)
        self.buffers={}

    def update(self,v):
        self.ms=0.
        self.x.assign(v.astype('f'))
        wp.record_event(self.start)
        self.mesh.refit()
        wp.record_event(self.end)
        wp.synchronize_device()
        self.ms+=wp.get_event_elapsed_time(self.start,self.end)

    def distance(self,x):
        n=len(x)
        if n not in self.buffers:
            self.buffers[n]=wp.empty(n,dtype=wp.vec3),wp.empty(n,dtype=float)
        p,d=self.buffers[n]
        p.assign(x.astype('f'))
        wp.record_event(self.start)
        wp.launch(nearest,n,inputs=[self.mesh.id,p,d])
        wp.record_event(self.end)
        out=d.numpy().astype(float)
        self.ms+=wp.get_event_elapsed_time(self.start,self.end)
        assert out.min()>=0
        return out


class Balance:
    def __init__(self,lib,x,f,ids):
        self.ids=ids
        self.f=np.ascontiguousarray(f,'i')
        assert self.f.shape==(len(f),3) and self.f.min()>=0 and self.f.max()<len(x)
        self.buf=np.empty(len(f))
        self.eval=lib.determinants
        arr=np.ctypeslib.ndpointer
        self.eval.argtypes=[ct.c_int,arr(np.int32,flags='C_CONTIGUOUS'),
                            arr(float,flags='C_CONTIGUOUS'),arr(float,flags='C_CONTIGUOUS')]
        self.eval.restype=None

    def volume(self,x):
        self.eval(len(self.f),self.f,x,self.buf)
        return self.buf.sum()/6000.

    def __call__(self,x,press,rim):
        if not np.any(press):
            return 0.,0.
        p=x.copy()
        ref=self.volume(x)
        base=x[self.ids]
        def error(a,b):
            p[self.ids]=base+a*press+b*rim
            return self.volume(p)-ref
        if error(1,0)>=0:
            return 0.,0.
        if error(1,1)<0:
            if error(0,1)<=0:
                return 0.,0.
            return brentq(lambda a:error(a,1),0,1),1.
        return 1.,brentq(lambda b:error(1,b),0,1)


class UsedCover:
    """Only the actual W44 collider vertices, plus their smoothing neighbours."""
    def __init__(self,cover,coll):
        sel=np.flatnonzero(np.isin(cover.ids,coll))
        rows=cover.smooth[sel]
        halo=np.union1d(sel,rows.indices)
        self.smooth=rows[:,halo]
        self.keep=np.searchsorted(halo,sel)
        self.ids=cover.ids[halo]
        self.f=cover.f[np.isin(cover.f,self.ids).any(1)]

    def __call__(self,x,top):
        a,b,c=x[self.f].transpose(1,0,2)
        normal=np.cross(b-a,c-a)
        n=np.zeros_like(x)
        for j in self.f.T:
            np.add.at(n,j,normal)
        n=n[self.ids]
        n/=np.maximum(1.e-9,np.linalg.norm(n,axis=1,keepdims=True))
        p=x[self.ids]
        d,ids=cKDTree(top).query(p,12)
        along=((top[ids]-p[:,None])*n[:,None]).sum(2)
        tangent=np.maximum(0,d*d-along*along)
        reach=np.clip((along+2.-.027*tangent).max(1),0.,22.)
        height=np.maximum(reach[self.keep],self.smooth@reach)
        env=x.copy()
        env[self.ids[self.keep]]+=n[self.keep]*height[:,None]
        return env


def region(v,geo):
    # Three rings from the kinematic boundary, fading on the outer two.
    active=v.pin.copy()
    weight=active.astype(float)
    for level in (1.,.67,.33):
        faces=active[geo.t].any(1)
        active[geo.t[faces]]=True
        weight[active]=np.maximum(weight[active],level)
    ix=np.flatnonzero(active)
    domain=SimpleNamespace(t=np.searchsorted(ix,geo.t[faces]).astype('i'),f=geo.f,
        g={k:geo.g[k][faces] for k in ('direction_coeff','work_ratio')})
    return ix,weight[ix,None],domain


class Prepared(Character):
    def __init__(self,p,uid,method,folder):
        super().__init__(p,uid)
        self.method=method
        m=self.models[-1]
        self.ix=np.union1d(self.gids,self.ids)
        self.reserve=Reserve(m.ins)
        lib=ct.CDLL(str(folder/'volume.so'))
        self.balance=Balance(lib,self.rest,self.faces,self.ids)
        for v in self.models:
            v.balance=Balance(lib,self.rest,v.faces,v.ids)
            v.shear=np.minimum(1.,(v.near@v.w)*1.5)[:,None]
        self.local_n=self.total if method=='fast' else 0
        if method=='local':
            self.patch=region(m,self.geo)
            self.local_n=len(self.patch[0])+len(self.y[0])
        if self.cover:
            self.cover=UsedCover(self.cover,p.open(uid)[1][-1][1]['collider'])

    def tick(self,i,t,base,gravity,spring,reset=False,route=True):
        assert route
        begin=clock()
        x=base.copy()
        x[self.gids]+=gravity
        d=np.zeros_like(x)
        d[self.gids]=spring-gravity
        pose=SimpleNamespace(matrix_cm=t,step=i,reset=not i or reset)
        m=self.models[-1]
        if not i:
            np.testing.assert_allclose(t,np.tile(np.eye(3,4),(104,1,1)),atol=1.e-7)
            self.bias=x-self.rest
            self.noise=d.copy()
        x-=self.bias
        d-=self.noise
        ids=self.ids
        response=np.zeros_like(self.static)
        rot=np.zeros((len(ids),3,3))
        fields=[]
        ix=self.ix
        self.reserve.update(m.fix(m.shell@column(t)*10,t))
        gap=np.zeros(len(x))
        gap[ix]=self.reserve.distance(x[ix])
        bounded=d.copy()
        bounded[ix]=cap(d[ix],gap[ix])
        free=x+bounded
        for v in self.models:
            j=v.ids
            k=v.step(pose,base,x,d)
            carry=v.near@(k['pressure']*v.w)
            shear=k['held']*k['up']*v.shear
            dyn=bounded[j]*(1-.65*carry[:,None])
            room=np.minimum(v.depth,.8*gap[j])
            allowed=np.minimum(np.maximum(0,room+dot(dyn+shear,k['axis'])),
                               .8*self.reserve.distance(x[j]+dyn+shear))
            push=shear-k['axis']*np.minimum(allowed,v.press*k['pressure'])[:,None]
            rim=mul(k['r'],v.rim)
            combined=push+dyn-bounded[j]
            a,b=v.balance(free,combined,rim)
            actual=a*combined+b*rim
            if not i:
                v.origin=actual
                v.initial=k['travel']
            response[v.local]+=actual-mul(k['r'],v.origin)
            rot[v.local]=k['r']
            fields.append((k,a))
        req=mul(rot,self.static)+response
        gap=self.reserve.distance(free[ids])
        self.gap_ms=self.reserve.ms
        if not i:
            self.gap0=gap
        room=np.minimum(self.depth,np.maximum(.8*gap,length(self.static)*np.minimum(1.,gap/np.maximum(1.e-9,self.gap0))))
        limited=req*np.minimum(1.,room/np.maximum(1.e-9,length(req)))[:,None]
        press=limited*self.active[:,None]
        rim=limited-press
        a,b=self.balance(free,press,rim)
        body=free.copy()
        body[ids]+=a*press+b*rim
        mid=clock()
        parts=[]
        bound=body
        gpu=0.
        for v,(k,used) in zip(self.models,fields):
            orient=(v.cloth@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
            slide=used*(k['travel']-v.initial-k['held'])*v.fade[:,None]*(v.follow@(k['up']*v.w[:,None]))
            y=v.bind@body+mul(orient,v.offset_mm)+slide
            geo=self.geo if v is m else v.geo
            if not hasattr(v,'refine') and (self.method=='fast' or (v is not m and self.method=='local')
                                             or (v is m and self.uid.endswith('W21'))):
                v.refine=Project(geo,bound,y)
            if self.method!='cached':
                if self.method=='local' and v is m:
                    sel,w,domain=self.patch
                    if not hasattr(v,'local_project'):
                        v.local_project=Project(domain,bound,y[sel])
                    corrected,ms=v.local_project.apply(bound,y[sel])
                    correction=np.zeros_like(y)
                    correction[sel]=(corrected-y[sel])*w
                else:
                    corrected,ms=v.refine.apply(bound,y)
                    correction=corrected-y
                gpu+=ms
                if not i:
                    v.rest_correction=correction
                y=y+(correction-mul(orient,v.rest_correction))
            parts.append(y)
            if v is not m:
                bound=np.vstack([body,parts[0]])
        env=self.cover(body,parts[0]) if self.cover else None
        self.bound=bound
        self.current=parts[-1]
        if self.uid!='W09' and not hasattr(self,'show'):
            self.show=DisplayFit(m,self.geo,bound,self.current)
        g=np.vstack(parts[::-1])
        row=dict(body_ms=1000*(mid-begin),guide_gpu_ms=gpu,guide_ms=1000*(clock()-mid),
                 press=a,carry_mm=k['held'])
        return body,g,env,row
