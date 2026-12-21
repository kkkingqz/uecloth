"""Current-pose inputs and display pass. UE owns the clock, Chaos state and mesh."""
from device import Display, model, np, wp, time, Path, sys, save
from lite import cheap, offset, patch
from renewal import view, smooth
from pressure import poses, scaled
from cases import options, MOTION, N, SETTLE, SWITCH
import socket
import struct

# The layer probe is a bonded pad with a feathered edge, not a second solver.
class Pad:
    def __init__(self,x,faces):
        u,v,z=x.T*1000
        w=smooth((z+65)/36)*smooth((110-z)/40)*smooth((210-abs(u))/30)*smooth((v+55)/45)
        self.ids=np.flatnonzero(w>0)
        self.depth=(.006*w[self.ids,None]).astype('f')
        self.faces=faces[(w[faces]>0).any(1)]
        d=self.normal(x)
        self.depth*=np.sign(np.mean((d*x[self.ids]).sum(1)))

    def normal(self,x):
        a,b,c=(x[i] for i in self.faces.T)
        v=np.cross(b-a,c-a)
        n=np.zeros_like(x)
        for j in self.faces.T:
            np.add.at(n,j,v)
        d=n[self.ids]
        return d/np.maximum(1.e-12,np.linalg.norm(d,axis=1,keepdims=True))

    def apply(self,x):
        z=x.copy()
        z[self.ids]+=self.depth*self.normal(x)
        return z


def cases(out):
    if (out/'timing-only').exists():
        for code in ('W44','W21'):
            yield code+'_S_move',code+'_S_band','move','normal'
        return
    yield 'W44_S_live','W44_S_band','move','normal'
    for b in 'SBT':
        for code in ['W44','W21']:
            pair=code+'_'+b
            for clip in ['rest','move']:
                yield pair+'_'+clip,pair+'_band',clip,'normal'
    for preset in ['normal','drop']:
        yield 'W44_B_'+preset,'W44_B_renew'+preset,'move',preset
    yield 'W44_T_drop','W44_T_band','move','drop'
    for code in ['W44','W21']:
        yield code+'_S_switch',code+'_S_band','move','normal'
    yield 'W44_S_pad','W44_S_band','move','normal'


def prepare(out,ax,h,c5):
    room=out/'room'
    folder=out/'main/input'
    folder.mkdir(parents=True)
    room.mkdir()
    plan=[]
    menu={'W21_S_base':h/'room'}
    for name,uid,clip,preset in cases(out):
        code=uid[:3]
        menu[uid]=(c5 if uid[4]=='T' else h)/('second_room' if 'renew' in uid else 'room')
        key,on,off=options(uid[:5],preset)
        plan.append(f'{name} {uid} {clip} full all {key} {N[MOTION[code]]} 4 4 1 1 0 3 {on} {off}\n')
    for uid,path in menu.items():
        (room/uid).symlink_to((path/uid).resolve(strict=True))
        (folder/uid).symlink_to((ax/'batch/input'/(uid[:5]+'_base')).resolve(strict=True))
    (room/'wardrobe.txt').write_text(''.join(f'{u}|{u}\n' for u in menu))
    (folder.parent/'plan.txt').write_text(''.join(plan))


def blend(code,i):
    a,b=SWITCH[code]
    return round(1000*(1-smooth(np.clip(min(i-a,b+8-i)/8.,0.,1.))))


def generate(walk,i):
    start=time.perf_counter()
    m,j,pose,x,d,k=next(walk)
    assert i==j
    body,guide,r=scaled(m,pose,x,d,k,1.)
    slide=r['used']*k['gain']*(k['travel']-k['held'])*m.fade[:,None]*(m.follow@(k['up']*m.w[:,None]))
    skin=body.astype('f')
    raw=guide.astype('f').astype(float)+slide.astype('f')
    mid=time.perf_counter()
    g=m.geo.correct(skin.astype(float),raw,m.geo.g['work_ratio']).astype('f')
    return skin*.001,g*.001,dict(body_ms=1000*(mid-start),fit_ms=1000*(time.perf_counter()-mid),
        pose=pose.step,load=k['load'],carry_mm=r['carry_mm'],volume_cc=r['total_cc'])


class Output:
    def __init__(self,s,x,g,ax,h,c5):
        self.s=s
        if s.tr.code=='W44':
            self.dev=Display(s,x*1000.)
            self.dev.prepare((x*1000.,g*1000.,g*1000.),32,36,True,-1.,2)
        else:
            self.ids=patch(ax,c5,h,s.m.b)
            self.delta=offset(c5,'W21_'+s.m.b)

    def apply(self,x,g,y,i):
        if self.s.tr.code=='W44':
            q,gpu,wall=self.dev.compute((x*1000.,g*1000.,y*1000.))
            return q*.001,gpu,wall
        start=time.perf_counter()
        q=cheap(self.s,g.astype(float)*1000,y.astype(float)*1000,
                self.s.tr.t[i,:,:,:3],self.delta,x[self.ids].astype(float)*1000)
        return (q*.001).astype('f'),0.,1000*(time.perf_counter()-start)


def receive(conn,n):
    buf=bytearray(n)
    dest=memoryview(buf)
    while dest:
        k=conn.recv_into(dest)
        if not k:
            raise EOFError('UE disconnected')
        dest=dest[k:]
    return buf


def run(conn,out,ax,h,c5):
    wp.set_device('cuda:0')
    timings=[]
    history=[]
    for index,(name,uid,clip,preset) in enumerate(cases(out)):
        print('start',name,flush=True)
        s=model(ax,uid[:5])
        nb,n=len(s.m.rest),len(s.m.guide)
        ref=view(out/'room',uid,clip,n,nb)
        pad=Pad(ref[0,:nb],s.m.f) if name.endswith('_pad') else None
        walk=poses(ax,uid[:5]) if name.endswith('_live') else None
        count=N[MOTION[uid[:3]]]
        mixed=np.empty((count,n,3),'f')
        for tick in range(count):
            def request(phase):
                tag=struct.pack('<6i',0x39505254,index,tick,phase,nb,n)
                if receive(conn,len(tag))!=tag:
                    raise ValueError((name,tick,phase))
                return tag
            tag=request(0)
            i=max(tick-SETTLE,0) if clip=='move' else 0
            if walk:
                if not tick or tick>SETTLE:
                    x,g,row=generate(walk,i)
                    history.append(dict(frame=i,**row))
                    np.testing.assert_array_equal(x,ref[tick,:nb])
                    np.testing.assert_array_equal(g,ref[tick,nb:])
                    if i%10==0:
                        print(name,i,row,flush=True)
            else:
                x,g=ref[tick,:nb],ref[tick,nb:]
            env=pad.apply(x) if pad else x
            adaptive=blend(uid[:3],i) if name.endswith('_switch') else 1000
            conn.sendall(tag+struct.pack('<ii',adaptive,int(pad is not None)))
            conn.sendall(env)
            if pad:
                conn.sendall(x)
            conn.sendall(g)
            if tick==0:
                display=Output(s,env,g,ax,h,c5)
            tag=request(1)
            mixed[tick]=np.frombuffer(receive(conn,n*12),'<f4').reshape(n,3)
            result,gpu,wall=display.apply(env,g,mixed[tick],i)
            assert result.shape==(n,3) and result.dtype==np.float32 and np.isfinite(result).all()
            conn.sendall(tag)
            conn.sendall(result)
            timings.append(dict(case=name,tick=tick,frame=i,adaptive=adaptive,gpu_ms=gpu,worker_ms=wall))
        np.save(out/'main'/(name+'.npy'),mixed)
        if walk:
            save(out/'live.csv',history)
        print('done',name,flush=True)
    save(out/'worker.csv',timings)


if __name__=='__main__':
    args=[Path(x).resolve() for x in sys.argv[1:5]]
    prepare(*args)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(sys.argv[5])
        server.listen(1)
        server.settimeout(180)
        with server.accept()[0] as client:
            client.settimeout(120)
            run(client,*args)
