"""Same synchronous UE protocol. Account for input, calculation, output and writes separately."""
from contextlib import nullcontext
from itertools import cycle
import json,os,socket,struct,sys,time
from pathlib import Path
import numpy as np
from live import receive,Character,Package,wp,clock,save,previous,probe
from StrapTransfer.load_case import Pull

def ms(start):
    return (clock()-start)*1000.

def run(conn,out,p,lean,interactive=False):
    start=clock()
    p.get('body')
    print('read body ms',ms(start),flush=True)
    ready={}
    plan = list(enumerate((out/'main/plan.txt').read_text().splitlines()))
    if interactive:
        assert len(plan)==1 and not lean
    for index,line in (cycle(plan) if interactive else plan):
        name,uid,key,_,_,_,count,*_=line.split()
        count=int(count)
        method=name.rsplit('_',1)[1][:-1]
        assert key in ('whole','joined','stand') and lean==(key=='whole')
        dst=out/name
        dst.mkdir(exist_ok=interactive)
        print('start',name,time.time(),flush=True)
        tt=clock()
        pair=uid,method
        reused=pair in ready
        if not reused:
            if method=='full':
                c=Character(p,uid)
            else:
                from prepared import Prepared
                c=Prepared(p,uid,method,out.parent)
            control=Pull(p,uid,'joined','guard') if uid.endswith('W21') else None
            ready[pair]=(c,control)
        c,control=ready[pair]
        init=ms(tt)
        n,nb=c.total,len(c.rest)
        buffers={}
        if not lean and not interactive:
            for k in ['skin','guide','mixed','shown']:
                buffers[k]=np.lib.format.open_memmap(dst/(k+'.npy'),'w+','f',shape=(count,nb if k=='skin' else n,3))
        rows=[]
        with (nullcontext() if lean or interactive else (dst/'source.bin').open('xb')) as dump:
            for i in range(count):
                magic,*tag=struct.unpack('<6i',receive(conn,24))
                assert tag==[index,i,nb,len(c.gids),104]
                assert magic==(0x39624d54 if key!='joined' else 0x39634d43 if i else 0x39634d52)
                tissue,=struct.unpack('<d',receive(conn,8))
                def request(phase):
                    msg=struct.pack('<6i',0x39505254,index,i,phase,nb,n)
                    assert receive(conn,len(msg))==msg
                    return msg
                t0=clock()
                raw=receive(conn,4*(1248+3*nb+6*len(c.gids)))
                first=request(0)
                inbound=ms(t0)
                t0=clock()
                cpu=time.process_time()
                src=np.frombuffer(raw,'f').astype(float)
                t=src[:1248].reshape(104,3,4)
                base,g,s=np.split(src[1248:].reshape(-1,3)*10,[nb,nb+len(c.gids)])
                cached=bool(i and i<36 and raw==last)
                if cached:
                    row={**row,'body_ms':0.,'guide_ms':0.,'guide_gpu_ms':0.}
                else:
                    body,y,env,row=c.tick(i,t,base,g,s,i==0,True)
                last=raw
                x=(body*.001).astype('f')
                cloth=((control.step(c,y,i) if control else y)*.001).astype('f')
                shell=(env*.001).astype('f') if env is not None else None
                anchor=control.gpu if control and i else 0.
                input_calc=ms(t0)
                core=time.process_time()-cpu
                t0=clock()
                conn.sendall(first+struct.pack('<ii',1000,int(shell is not None)))
                if shell is not None:
                    conn.sendall(shell)
                conn.sendall(x)
                conn.sendall(cloth)
                send=ms(t0)
                second=request(1)
                t0=clock()
                mix=np.frombuffer(receive(conn,n*12),'f').reshape(n,3)
                recv=ms(t0)
                t0=clock()
                cpu=time.process_time()
                z,gpu=c.display(mix) if i else (mix,0.)
                if control and i:
                    z[:c.n]=control.constrain(c,z[:c.n].astype(float)*1000.)*.001
                    gpu+=control.gpu
                output_calc=ms(t0)
                core+=time.process_time()-cpu
                t0=clock()
                conn.sendall(second)
                conn.sendall(z)
                post=ms(t0)
                t0=clock()
                if dump:
                    dump.write(raw)
                    for k,value in zip(buffers,[x,cloth,mix,z]):
                        buffers[k][i]=value
                disk=ms(t0)
                values=dict(step=i,reused=int(reused),equip_ms=init if not i else 0.,tissue_ms=tissue,
                    body_ms=row['body_ms'],guide_ms=row['guide_ms'],guide_gpu_ms=row['guide_gpu_ms'],
                    gap_gpu_ms=getattr(c,'gap_ms',0.) if not cached else 0.,anchor_gpu_ms=anchor,
                    display_gpu_ms=gpu,display_ms=output_calc,cpu_ms=1000*core,calc_ms=input_calc+output_calc,
                    rx_ms=inbound+recv,tx_ms=send+post,record_ms=disk,
                    bytes=136+len(raw)+x.nbytes+cloth.nbytes*3+(shell.nbytes if shell is not None else 0),
                    active=getattr(c,'local_n',n),cached=int(cached),press=row['press'],carry_mm=row['carry_mm'])
                rows.append(values)
                if i%100==0:
                    print(name,i,round(values['calc_ms'],2),flush=True)
        save(dst/'timing.csv',rows)
        for data in buffers.values():
            data.flush()
        print('done',name,round(clock()-tt,3),time.time(),flush=True)
        if lean or os.environ.get("TRP_TRANSFER")=="1":
            # End of trajectory, outside the per-frame measurement. Keep equipped
            # objects and GPU graphs, release temporary Python/NumPy storage.
            import gc,ctypes
            gc.collect()
            ctypes.CDLL(None).malloc_trim(0)

if __name__=='__main__':
    package,out=[Path(v).resolve() for v in sys.argv[1:3]]
    wp.set_device('cuda:0')
    accesses=set()
    def audit(event,args):
        if event not in ('open','ctypes.dlopen') or not isinstance(args[0],str):
            return
        f=Path(args[0]).resolve()
        if f.is_relative_to(out) and event=='open' and args[1] in ('w','x','w+','r+','a'):
            return
        if f.is_relative_to(package) or f in [probe.resolve(),(previous/'geometry.so').resolve(),out/'main/plan.txt',out.parent/'volume.so']:
            accesses.add(str(f))
        elif f.suffix in ('.npy','.npz','.csv','.bin','.solver','.json','.txt','.mesh','.body'):
            raise RuntimeError('unexpected data read '+str(f))
    sys.addaudithook(audit)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(sys.argv[3])
        server.listen(1)
        server.settimeout(420 if os.environ.get('TRP_TRANSFER')=='1' else 180)
        with server.accept()[0] as client:
            interactive = sys.argv[4:]==['shoulder']
            client.settimeout(None if interactive else 120)
            try:
                run(client,out,Package(package),os.environ.get('TRP_FRAME_TIMING')=='1',interactive)
            except (EOFError, BrokenPipeError, ConnectionResetError):
                if not interactive:
                    raise
                print('Preview closed',flush=True)
    (out/'reads.json').write_text(json.dumps(sorted(accesses),indent=2)+'\n')
