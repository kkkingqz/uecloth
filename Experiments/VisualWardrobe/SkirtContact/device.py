"""Reusable per-fit buffers for the post-Chaos display study. Millimetres."""
from evaluate import model, inputs, np, SETTLE, Path, sys, save
from geometry import smooth
from scipy.sparse import csr_matrix
import warp as wp
import kernels as k
import time


def groups(faces):
    """Colour once at equip time. Adjacent triangles may not write concurrently."""
    bins=[]
    used=[set() for _ in range(faces.max()+1)]
    for i,(a,b,c) in enumerate(faces):
        busy=used[a]|used[b]|used[c]
        j=0
        while j in busy:
            j+=1
        if j==len(bins):
            bins.append([])
        bins[j].append(i)
        for v in (a,b,c):
            used[v].add(j)
    indices=np.concatenate(bins)
    assert np.array_equal(np.sort(indices),np.arange(len(faces)))
    for block in bins:
        assert len(np.unique(faces[block]))==3*len(block)
    sizes=[len(block) for block in bins]
    return indices,list(zip(np.cumsum([0]+sizes[:-1]).tolist(),sizes))


def data(c5,h,s,b,mode,preset,clip):
    return inputs(c5 if b=='T' else h,'W44_'+b,mode,preset,clip,len(s.m.guide),len(s.m.rest))


def frame(records,i,n):
    a,y=records
    j=i+SETTLE
    return tuple(np.ascontiguousarray(x*1000.,np.float32) for x in
                 (a[j,:n],a[j,n:],y[j]))


class Display:
    def __init__(self,s,skin):
        self.s=s
        self.n=len(s.t)
        f=s.m.geo.t
        self.nf=len(f)
        self.x=wp.array(skin,dtype=wp.vec3)
        self.mesh=wp.Mesh(self.x,wp.array(s.m.geo.f.ravel(),dtype=wp.int32))
        self.g,self.y,self.p,self.q,self.r,self.high,self.low=[wp.empty(self.n,dtype=wp.vec3) for _ in range(7)]
        self.normal,self.axis,self.extra=[wp.empty(self.n,dtype=wp.vec3) for _ in range(3)]
        self.planes=wp.empty(self.n,dtype=wp.vec4)
        self.lift=wp.empty(self.nf,dtype=wp.vec3)
        self.faces=wp.array(f,dtype=wp.vec3i)
        order,self.blocks=groups(f)
        self.order=wp.array(order,dtype=wp.int32)
        # Include the first moving row on both sides of the support transition.
        belt=np.flatnonzero((s.t[f,0]<.29).any(axis=1))
        self.belt=wp.array(belt,dtype=wp.int32)
        self.belt_vertices=wp.array(np.unique(f[belt]),dtype=wp.int32)
        indices,bins=groups(f[belt])
        self.belt_order=wp.array(belt[indices],dtype=wp.int32)
        self.belt_blocks=bins
        g=s.tr.g
        coeff=g['direction_coeff']/g['work_ratio'][:,:,None]
        self.basis=wp.array(np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2),dtype=wp.vec3)
        coeff=g['direction_coeff']/s.m.envelope[:,:,None]
        self.ceiling=wp.array(np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2),dtype=wp.vec3)
        def arr(x):
            return wp.array(x.flatten(),dtype=wp.float32)
        self.t=arr(s.t)
        h=g['height_mm'][:,None]
        self.front=arr(smooth((s.front+.05)/.65)*smooth((h+20.)/130.))
        self.local=arr(.65*smooth(s.front/.6)*smooth((h+20)/65)*smooth((190-h)/70))
        self.rings=wp.array(np.concatenate([r for r,w in s.rings]),dtype=wp.int32)
        self.weights=wp.array(np.vstack([w.T for r,w in s.rings]).copy(),dtype=wp.float32)
        self.upper=len(s.rings[0][0])
        def graph(m):
            return [wp.array(a,dtype=wp.int32) for a in (m.indptr,m.indices)]
        self.adj=graph(s.mean)
        self.adj_w=arr(s.mean.data)
        self.uniform=arr(1./np.diff(s.mean.indptr)[s.mean.tocoo().row])
        self.tiny=arr(.08*(np.diff(s.mean.indptr)>=4))
        vf=csr_matrix((np.ones(f.size),(f.ravel(),np.repeat(np.arange(len(f)),3))),shape=(self.n,len(f)))
        self.vf=graph(vf)
        rate=np.full(self.n,.70)
        rate[s.hem]=.03
        rate[s.tr.pin]=.005
        self.rate=arr(rate)
        self.blur=arr(np.full(self.n,.7))
        self.start=wp.Event(enable_timing=True)
        self.end=wp.Event(enable_timing=True)

    def launch(self,passes,steps,variant,detail,belt):
        def run(func,*args):
            wp.launch(func,self.n,inputs=list(args))
        def avg(x,y,rate,w=None):
            run(k.average,x,*self.adj,self.adj_w if w is None else w,rate,y)
        self.mesh.refit()
        p,q=self.p,self.q
        avg(self.y,p,self.rate)
        for i in range(1,steps):
            avg(p,q,self.rate)
            p,q=q,p
            if detail and i in (2,17):
                wp.copy(self.high if i==2 else self.low,p)
        if getattr(self,'trace',None):
            wp.copy(self.trace['fair'],p)
        run(k.bridge,self.y,p,self.rings,self.weights,self.upper,self.t,self.front,q)
        p,q=q,p
        if getattr(self,'trace',None):
            wp.copy(self.trace['bridge'],p)
        for step in range(passes):
            if step%(8 if variant else 6)==0 or step==passes-1:
                run(k.normals,self.mesh.id,p,self.planes,100. if not variant or step==0 else 14.)
            if not step%2:
                avg(p,q,self.tiny,self.uniform)
                p,q=q,p
            cap=.976 if step<passes*2//3 else .998
            for offset,count in self.blocks[::(-1 if step%2 else 1)]:
                wp.launch(k.limits,count,inputs=[p,self.faces,self.order,self.basis,offset,step%2,cap])
            run(k.outside,p,self.planes,2.)
        if getattr(self,'trace',None):
            wp.copy(self.trace['limits'],p)
        run(k.waist,p,self.g,self.t)
        for _ in range(5):
            avg(p,q,self.local)
            p,q=q,p
        if getattr(self,'trace',None):
            wp.copy(self.trace['waist'],p)
        if detail:
            if detail<0.:
                run(k.surface_normal,p,self.faces,*self.vf,self.normal)
                avg(self.normal,self.axis,self.blur)
                for _ in range(4):
                    avg(self.axis,self.extra,self.blur)
                    avg(self.extra,self.axis,self.blur)
                run(k.aligned_detail,p,self.high,self.low,self.normal,self.axis,self.t,q)
            else:
                run(k.detail,p,self.high,self.low,self.faces,*self.vf,self.t,detail,q)
            p,q=q,p
            for j in range(4):
                for offset,count in self.blocks[::(-1 if j%2 else 1)]:
                    wp.launch(k.limits,count,inputs=[p,self.faces,self.order,self.basis,offset,j%2,1.08])
        if getattr(self,'trace',None):
            wp.copy(self.trace['detail'],p)
        wp.launch(k.face_lift,self.nf,inputs=[self.mesh.id,p,self.faces,1.7,1,self.lift])
        run(k.gather,self.mesh.id,p,*self.vf,self.lift,1.7,self.r)

        if belt:
            # The old guide can put the corrected skin through the waistband.
            basis,cap=(self.ceiling,.97) if belt==2 else (self.basis,1.02)
            for j in range(3):
                for offset,count in self.belt_blocks[::(-1 if j%2 else 1)]:
                    wp.launch(k.limits,count,inputs=[self.r,self.faces,self.belt_order,basis,offset,j%2,cap])
            self.lift.zero_()
            if belt==2:
                wp.launch(k.hit_lift,len(self.belt),inputs=[self.mesh.id,self.r,self.faces,self.belt,self.lift])
                wp.launch(k.hit_touch,len(self.belt_vertices),inputs=[self.r,self.belt_vertices,*self.vf,self.lift])
                return
            wp.launch(k.belt_edges,len(self.belt),inputs=[self.mesh.id,self.r,self.faces,self.belt,self.lift])
            wp.launch(k.belt_touch,len(self.belt_vertices),inputs=[
                self.mesh.id,self.r,self.belt_vertices,*self.vf,self.lift])

    def prepare(self,sample,passes=24,steps=36,variant=False,detail=0.,belt=False):
        self.send(sample)
        self.launch(passes,steps,variant,detail,belt)
        wp.synchronize_device()
        with wp.ScopedCapture() as capture:
            self.launch(passes,steps,variant,detail,belt)
        self.graph=capture.graph
        self.compute(sample)

    def send(self,sample):
        for arr,x in zip((self.x,self.g,self.y),sample):
            arr.assign(x)

    def compute(self,sample):
        start=time.perf_counter()
        self.send(sample)
        wp.record_event(self.start)
        wp.capture_launch(self.graph)
        wp.record_event(self.end)
        result=self.r.numpy()
        wp.synchronize_device()
        elapsed=(time.perf_counter()-start)*1000
        return result,wp.get_event_elapsed_time(self.start,self.end),elapsed
