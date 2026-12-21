"""V08.6 geometric kernels on the current collision mesh. No movement-specific data."""
import os
from types import SimpleNamespace
import numpy as np
from scipy.sparse import csr_matrix
from device import groups,Display,wp,k
from cloth_filter import Surface

class Project:
    def __init__(self,geo,x,y):
        f=geo.t
        self.faces=wp.array(f,dtype=wp.vec3i)
        self.x=wp.array(x.astype('f'),dtype=wp.vec3)
        self.mesh=wp.Mesh(self.x,wp.array(geo.f.ravel(),dtype=wp.int32))
        self.n=len(y)
        self.p=wp.array(y.astype('f'),dtype=wp.vec3)
        self.r=wp.empty_like(self.p)
        self.planes=wp.empty(self.n,dtype=wp.vec4)
        order,self.blocks=groups(f)
        self.order=wp.array(order,dtype=wp.int32)
        coeff=geo.g['direction_coeff']/geo.g['work_ratio'][:,:,None]
        self.basis=wp.array(np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2),dtype=wp.vec3)
        self.lift=wp.empty(len(f),dtype=wp.vec3)
        vf=csr_matrix((np.ones(f.size),(f.ravel(),np.repeat(np.arange(len(f)),3))),shape=(self.n,len(f)))
        self.vf=[wp.array(a,dtype=wp.int32) for a in (vf.indptr,vf.indices)]
        self.launch()
        wp.synchronize_device()
        with wp.ScopedCapture() as capture:
            self.launch()
        self.graph=capture.graph
        self.start=wp.Event(enable_timing=True)
        self.end=wp.Event(enable_timing=True)

    def launch(self):
        self.mesh.refit()
        for j in range(24):
            if j in (0,8,16,23):
                wp.launch(k.normals,self.n,inputs=[self.mesh.id,self.p,self.planes,100. if not j else 14.])
            for offset,count in self.blocks[::(-1 if j%2 else 1)]:
                wp.launch(k.limits,count,inputs=[self.p,self.faces,self.order,self.basis,offset,j%2,1.])
            wp.launch(k.outside,self.n,inputs=[self.p,self.planes,2.])
        wp.launch(k.face_lift,len(self.faces),inputs=[self.mesh.id,self.p,self.faces,1.7,1,self.lift])
        wp.launch(k.gather,self.n,inputs=[self.mesh.id,self.p,*self.vf,self.lift,1.7,self.r])

    def apply(self,x,y):
        self.x.assign(x.astype('f'))
        self.p.assign(y.astype('f'))
        wp.record_event(self.start)
        wp.capture_launch(self.graph)
        wp.record_event(self.end)
        out=self.r.numpy().astype(float)
        wp.synchronize_device()
        return out,wp.get_event_elapsed_time(self.start,self.end)

class DisplayFit:
    def __init__(self,m,geo,body,guide):
        g=m.g
        # Recover the lower free edge from the pattern, without recorded silhouettes.
        edges,counts=np.unique(np.sort(np.vstack([g['f'][:,[i,i-1]] for i in range(3)]),axis=1),axis=0,return_counts=True)
        border=np.unique(edges[counts==1])
        hem=border[g['height_mm'][border]>.7*g['height_mm'].max()]
        assert len(hem)>0
        tr=SimpleNamespace(code=m.key[:3],m=SimpleNamespace(geo=geo,envelope=m.envelope),
            g=g,pin=m.pin,zones=dict(front=hem,back=hem),y=guide[None])
        self.s=Surface(tr)
        self.skirt=tr.code=='W44'
        if self.skirt:
            self.dev=Display(self.s,body.astype('f'))
            if os.environ.get('TRP_W44_FRONT')=='soft':
                # V09.6.4, fixed at equip time. No access to motion or recorded frames.
                self.dev.rate.assign(self.dev.rate.numpy()*.5)
                self.dev.front.assign(self.dev.front.numpy()*.25)
            self.dev.prepare(tuple(q.astype('f') for q in [body,guide,guide]),32,36,True,-1.,2)
        else:
            self.rate=np.full((len(guide),1),.7)
            self.rate[hem]=.04
            self.dev=m.refine

    def apply(self,x,g,y):
        if self.skirt:
            z,ms,_=self.dev.compute(tuple(q.astype('f') for q in [x,g,y]))
            return z,ms
        target=g+self.s.filter(y-g,24,self.rate)
        return self.dev.apply(x,target)
