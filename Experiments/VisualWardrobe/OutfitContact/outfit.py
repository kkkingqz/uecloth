"""V09.1 editor protocol. No correction is fed back into the next solver step."""
import socket
import struct
from copy import copy
from pipeline import Output, receive, model, wp, save, time
from lite import cheap
from catalog import Path, sys, np, view, has_top, has_belt, SEG, SETTLE, item, patterns


class WithTop:
    def __init__(self,s,x,g,raw,faces):
        self.src=raw
        self.s=s
        if s.tr.code=='W44':
            from device import Display
            alt=copy(s)
            alt.m=copy(s.m)
            alt.m.geo=copy(s.m.geo)
            alt.m.geo.f=np.vstack([s.m.f,faces+len(s.m.rest)])
            self.dev=Display(alt,x*1000.)
            self.dev.prepare((x*1000.,g*1000.,g*1000.),32,36,True,-1.,2)
        else:
            self.ids=np.r_[raw.ids,np.arange(len(s.m.rest),len(x))]

    def apply(self,x,g,y,i):
        if self.s.tr.code=='W44':
            z,gpu,wall=self.dev.compute((x*1000.,g*1000.,y*1000.))
            return z*.001,gpu,wall
        start=time.perf_counter()
        z=cheap(self.s,g.astype(float)*1000,y.astype(float)*1000,
                self.s.tr.t[i,:,:,:3],self.src.delta,x[self.ids].astype(float)*1000)
        return (z*.001).astype('f'),0.,1000*(time.perf_counter()-start)


def run(conn,out,ax,h,c5,configure=None):
    wp.set_device('cuda:0')
    timings=[]
    t,_=item(patterns,'W09')
    for index,line in enumerate((out/'main/plan.txt').read_text().splitlines()):
        fields=line.split()
        name,uid=fields[:2]
        count=int(fields[6])
        closed=out.name=='closed'
        pair=uid[:5]
        mode=uid[6:]
        print(name,'start',flush=True)
        s=model(ax,pair)
        if configure is not None:
            configure(s)
        nb,outer=len(s.m.rest),len(s.m.guide)
        n=outer+3*SEG*has_belt(mode)+len(t['mass'])*has_top(mode)
        data=view(out/'room',uid,'move',n,nb)
        mixed=np.empty((count,n,3),'f')
        blind=np.empty((count,outer,3),'f')
        for tick in range(count):
            def request(phase):
                tag=struct.pack('<6i',0x39505254,index,tick,phase,nb,n)
                if receive(conn,len(tag))!=tag:
                    raise ValueError((name,tick,phase))
                return tag
            tag=request(0)
            x=data[tick,:nb]
            g=data[tick,nb:nb+outer]
            assert np.isfinite(data[tick]).all() and np.any(x)
            if has_top(mode):
                layer=np.vstack([x,data[tick,-len(t['mass']):]])
            i=max(tick-SETTLE,0)
            if closed and (tick==0 or tick>SETTLE):
                env=np.load(out.parent/'cover'/pair/f'{i}.npy')[:nb]*.001
            if tick==0:
                raw=Output(s,x,g,ax,h,c5)
                if closed:
                    shell=Output(s,env,g,ax,h,c5)
                elif has_top(mode):
                    both=WithTop(s,layer,g,raw,t['f'])
            conn.sendall(tag+struct.pack('<ii',1000,int(closed)))
            if closed:
                conn.sendall(env)
            conn.sendall(data[tick])
            tag=request(1)
            mixed[tick]=np.frombuffer(receive(conn,n*12),'<f4').reshape(n,3)
            i=max(tick-SETTLE,0)
            y=mixed[tick,:outer]
            z,gpu,wall=raw.apply(x,g,y,i)
            blind[tick]=z
            if closed:
                z,gpu,wall=shell.apply(env,g,y,i)
            elif has_top(mode):
                z,gpu,wall=both.apply(layer,g,y,i)
            result=mixed[tick].copy()
            result[:outer]=z
            assert np.isfinite(result).all()
            conn.sendall(tag)
            conn.sendall(result)
            timings.append(dict(case=name,tick=tick,frame=i,gpu_ms=gpu,worker_ms=wall))
        np.save(out/'main'/(name+'.npy'),mixed)
        if has_top(mode):
            np.save(out/'main'/(name+'_blind.npy'),blind)
        print(name,'done',flush=True)
    save(out/'worker.csv',timings)


if __name__=='__main__':
    args=[Path(p).resolve() for p in sys.argv[1:5]]
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(sys.argv[5])
        server.listen(1)
        server.settimeout(180)
        with server.accept()[0] as client:
            client.settimeout(120)
            run(client,*args)
