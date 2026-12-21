"""Receive current UE tissue state. Change pressure relative to the dressed reference."""
import os,socket,struct,sys,time,json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from package_io import Package
from restore import reconstruct
from drive import Equipped
from model import save,mul,length,cap,Geometry,previous,probe
from fit_surface import snapshot,balance,volume,free_surface
from cover import Cover
from refine import wp,Project,DisplayFit

clock=time.perf_counter
def peak(d):
    return length(d).max()

def receive(c,n):
    b=bytearray(n)
    dest=memoryview(b)
    while dest:
        k=c.recv_into(dest)
        if not k:
            raise EOFError('UE disconnected')
        dest=dest[k:]
    return b

class Character:
    def __init__(self,p,uid):
        self.uid=uid
        b,layers,_=p.open(uid)
        self.joints=len(b['labels'])
        self.gids=b['gravity_ids']
        self.start,self.y=reconstruct(p,uid)
        self.models=[Equipped(p,uid,code) for code in uid.split('_')]
        m=self.models[-1]
        self.f=m.f
        self.n=len(m.guide)
        self.total=sum(len(y) for y in self.y)
        self.rest=m.rest
        self.ids=ids=np.unique(np.concatenate([v.ids for v in self.models]))
        self.faces=m.f[np.isin(m.f,ids).any(1)]
        self.depth=np.full(len(ids),np.inf)
        for v in self.models:
            v.local=np.searchsorted(ids,v.ids)
            j=v.local[v.active]
            self.depth[j]=np.minimum(self.depth[j],v.depth[v.active])
        self.active=np.isfinite(self.depth)
        self.static=self.start[ids]-self.rest[ids]
        self.geo=m.geo
        self.cover=None
        if len(layers)>1:
            faces=np.vstack([m.f,self.models[0].geo.t+len(self.rest)])
            self.geo=Geometry(previous/'geometry.so',faces,m.g)
            if uid.endswith('W44'):
                self.cover=Cover(b,self.y[0])

    def tick(self,i,t,base,gravity,spring,reset=False,route=False):
        begin=clock()
        x=base.copy()
        x[self.gids]+=gravity
        d=np.zeros_like(x)
        d[self.gids]=spring-gravity
        pose=SimpleNamespace(matrix_cm=t,step=i,reset=not i or reset)
        m=self.models[-1]
        if not i:
            np.testing.assert_allclose(t,np.tile(np.eye(3,4),(self.joints,1,1)),atol=1.e-7)
            self.bias=x-self.rest
            self.noise=d.copy()
        # Remove only sub-millimetre numerical differences in the two bind exports.
        x-=self.bias
        d-=self.noise
        ids=self.ids
        response=np.zeros_like(self.static)
        rot=np.zeros((len(ids),3,3))
        fields=[]
        if route:
            shared=free_surface(m,pose,x,d,ids)
            free=shared[2]
        for v in self.models:
            k=v.step(pose,base,x,d)
            if route:
                absolute,guide,r=snapshot(v,pose,x,d,k,shared=shared)
            else:
                absolute,guide,r=snapshot(v,pose,x,d,k)[3]
            if not route and v is self.models[0]:
                free=x.copy()
                free[self.gids]+=cap(d[self.gids],v.ins.distance(x[self.gids]))
            if not i:
                v.origin=absolute[v.ids]-free[v.ids]
                v.initial=k['travel']
                v.raw_gap=peak(absolute-v.p['skin_mm'])
                v.guide_gap=peak(guide-v.p['return_xyz_mm'])
            response[v.local]+=absolute[v.ids]-free[v.ids]-mul(k['r'],v.origin)
            rot[v.local]=k['r']
            fields.append((k,r))
        # Keep the static compression once. Transport only the difference from V08 at rest.
        req=mul(rot,self.static)+response
        gap=m.ins.distance(free[ids])
        if not i:
            self.gap0=gap
        # Guard the amount already allowed in the static fit when the gap narrows.
        room=np.minimum(self.depth,np.maximum(.8*gap,length(self.static)*np.minimum(1.,gap/np.maximum(1.e-9,self.gap0))))
        limited=req*np.minimum(1.,room/np.maximum(1.e-9,length(req)))[:,None]
        press=limited*self.active[:,None]
        rim=limited-press
        a,b=balance(free,self.faces,ids,press,rim)
        body=free.copy()
        body[ids]+=a*press+b*rim
        moved=body[ids]-free[ids]
        dv=(volume(body[self.faces])-volume(free[self.faces]))/1000.
        mid=clock()
        parts=[]
        bound=body
        adjusted=gpu=0.
        for v,(k,r) in zip(self.models,fields):
            orient=(v.cloth@t[:,:,:3].reshape(-1,9)).reshape(-1,3,3)
            slide=r['used']*(k['travel']-v.initial-k['held'])*v.fade[:,None]*(v.follow@(k['up']*v.w[:,None]))
            y=v.bind@body+mul(orient,v.offset_mm)+slide
            geo=self.geo if v is m else v.geo
            if not hasattr(v,'refine'):
                v.refine=Project(geo,bound,y)
            corrected,ms=v.refine.apply(bound,y)
            gpu+=ms
            correction=corrected-y
            if not i:
                v.rest_correction=correction
            # A full uncalibrated refit moves the anchors even in the bind pose.
            delta=correction-mul(orient,v.rest_correction)
            adjusted=max(adjusted,peak(delta))
            parts.append(y+delta)
            if v is not m:
                bound=np.vstack([body,parts[0]])
        env=self.cover(body,parts[0]) if self.cover else None
        self.bound=bound
        self.current=parts[-1]
        if self.uid!='W09' and not hasattr(self,'show'):
            self.show=DisplayFit(m,self.geo,bound,self.current)
        g=np.vstack(parts[::-1])
        row=dict(base_gap_mm=peak(self.bias),noise_mm=peak(self.noise),inertia_mm=peak(d),
                 raw_gap_mm=m.raw_gap,raw_guide_mm=m.guide_gap,body_from_stand_mm=peak(body-self.start),
                 guide_from_stand_mm=peak(g-np.vstack(self.y[::-1])),response_mm=peak(response),
                 limit_mm=peak(req-limited),room_excess_mm=max(0.,(length(moved)-room).max()),
                 shift_mm=peak(moved),volume_ml=dv,load=k['load'],carry_mm=k['held'],press=a,return_scale=b,
                 rest_fix_mm=peak(m.rest_correction),fit_fix_mm=adjusted,body_ms=1000*(mid-begin),
                 guide_gpu_ms=gpu,guide_ms=1000*(clock()-mid))
        if route:
            for j,(drive,_) in enumerate(fields):
                row.update({f'layer{j}_'+key:drive[key] for key in ('load','held','travel')})
        return body,g,env,row

    def display(self,y):
        if self.uid=='W09':
            assert self.models[0].pin.all()
            return y,0.
        z=y.copy()
        raw=y[:self.n].astype(float)*1000.
        corrected,ms=self.show.apply(self.bound,self.current,raw)
        z[:self.n]=corrected*.001
        return z,ms

def run(conn,out,p):
    cases=(out/'main/plan.txt').read_text().splitlines()
    equipped={}
    for index,line in enumerate(cases):
        name,uid,key,_,_,_,count,*_=line.split()
        route=key in ('joined','cold')
        print('begin',name,flush=True)
        tick0=clock()
        if uid not in equipped:
            equipped[uid]=Character(p,uid)
        c=equipped[uid]
        init=(clock()-tick0)*1000
        n=c.total
        nb=len(c.rest)
        rows=[]
        control=None
        if os.environ.get('TRP_W21_TEST'):
            from StrapTransfer.load_case import Pull
            control=Pull(p,uid,key,os.environ['TRP_W21_TEST'])
        dst=out/name
        dst.mkdir()
        def storage(key,width):
            return np.lib.format.open_memmap(dst/(key+'.npy'),'w+','<f4',(int(count),width,3))
        skin,guide,mixed,shown=[storage(k,w) for k,w in [('skin',nb),('guide',n),('mixed',n),('shown',n)]]
        with (dst/'source.bin').open('xb') as dump:
            for i in range(int(count)):
                magic,*tag=struct.unpack('<6i',receive(conn,24))
                assert tag==[index,i,nb,len(c.gids),c.joints]
                assert magic in ((0x39634d52,0x39634d43) if route else (0x39624d54,))
                reset=magic==0x39634d52
                tissue_ms,=struct.unpack('<d',receive(conn,8))
                values=c.joints*12
                raw=receive(conn,4*(values+nb*3+len(c.gids)*6))
                dump.write(raw)
                src=np.frombuffer(raw,'<f4').astype(float)
                t=src[:values].reshape(c.joints,3,4)
                base,gravity,spring=np.split(src[values:].reshape(-1,3)*10,[nb,nb+len(c.gids)])
                def request(phase):
                    tag=struct.pack('<6i',0x39505254,index,i,phase,nb,n)
                    assert receive(conn,24)==tag
                    return tag
                tag=request(0)
                fixed=control is not None and control.static
                if fixed:
                    assert np.array_equal(t,np.tile(np.eye(3,4),(c.joints,1,1)))
                if not reset and i and (fixed or (i<36 and raw==last)):
                    row={**row,'body_ms':0.,'guide_ms':0.,'guide_gpu_ms':0.}
                    cached=1
                else:
                    body,g,env,row=c.tick(i,t,base,gravity,spring,reset,route)
                    cached=0
                last=raw
                skin[i]=body*.001
                guide[i]=(control.step(c,g,i) if control else g)*.001
                conn.sendall(tag+struct.pack('<ii',1000,int(env is not None)))
                if env is not None:
                    conn.sendall((env*.001).astype('<f4'))
                conn.sendall(skin[i])
                conn.sendall(guide[i])
                tag=request(1)
                mixed[i]=np.frombuffer(receive(conn,n*12),'<f4').reshape(n,3)
                begin=clock()
                shown[i],ms=c.display(mixed[i]) if i else (mixed[i],0.)
                if control and control.guard and i:
                    row['anchor_gpu_ms']=control.gpu
                    shown[i,:c.n]=control.constrain(c,shown[i,:c.n].astype(float)*1000.)*.001
                    ms+=control.gpu
                if control and control.guard and not i:
                    row['anchor_gpu_ms']=0.
                assert np.isfinite(shown[i]).all()
                conn.sendall(tag)
                conn.sendall(shown[i])
                rows.append(dict(case=name,step=i,key=p.index['keys'][uid],init_ms=init if not i else 0.,
                                 tissue_ms=tissue_ms,cached=cached,display_gpu_ms=ms,display_ms=(clock()-begin)*1000,
                                 display_fix_mm=peak(shown[i]-mixed[i])*1000,**row))
                if route:
                    rows[-1]['reset']=int(reset)
                if i%25==0:
                    save(dst/'worker.csv',rows)
                    print(i,{k:round(float(row[k]),4) for k in ('base_gap_mm','noise_mm','body_from_stand_mm',
                          'guide_from_stand_mm','press','body_ms','guide_ms')},flush=True)
        save(dst/'worker.csv',rows)
        for buf in [skin,guide,mixed,shown]:
            buf.flush()
        print('end',name,round(clock()-tick0,2),flush=True)

if __name__=='__main__':
    package,out=[Path(v).resolve() for v in sys.argv[1:3]]
    wp.set_device('cuda:0')
    wp.load_module(module='kernels',device='cuda:0')
    accesses={}
    def audit(event,args):
        if event not in ('open','ctypes.dlopen') or not isinstance(args[0],str):
            return
        f=Path(args[0]).resolve()
        if f.is_relative_to(out) and event=='open' and args[1] in ('w','x','w+','r+','a'):
            return
        if f.is_relative_to(package) or f in [probe.resolve(),(previous/'geometry.so').resolve(),out/'main/plan.txt']:
            accesses[str(f)]=accesses.get(str(f),0)+1
        elif f.suffix in ('.npy','.npz','.csv','.bin','.solver','.json','.txt','.mesh','.body'):
            raise RuntimeError('unexpected data read '+str(f))
    sys.addaudithook(audit)
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
            server.bind(sys.argv[3])
            server.listen(1)
            server.settimeout(180)
            with server.accept()[0] as client:
                client.settimeout(120)
                run(client,out,Package(package))
    finally:
        (out/'reads.json').write_text(json.dumps(accesses,indent=2)+'\n')
