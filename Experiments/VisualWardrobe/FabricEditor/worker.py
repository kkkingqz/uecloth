"""One editor and one private socket per session. Publish a cache only after the last frame."""
import os
import socket
import sys
import time
import traceback
from library import (Path, setup, ax, h, c5, groups, parse, digest, fingerprint, files_hash, dimensions,
                     view, np)
from prepare_fit import prepare

def atomic(path,text):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(text)
    tmp.replace(path)

def checks(uid):
    actions=['seek 94','shot initial','color D43067','shot recolor','fit','color 319DFA','fit']
    if uid.startswith('W21'):
        actions+=['preset jersey_ce','select W21_front','set 0 480','set 8 0.65','set 9 18']
        if uid=='W21_B_base':
            actions+=['set 12 15']
    else:
        actions+=['select W44_waistband','set 4 460','set 6 3.2','set 8 0.5','set 10 42']
    actions+=['color 3394EE','save','fit','seek 94','shot changed','heat','shot heat',
              'reset','fit','load','fit','fit cold','reset all','fit','seek 94','shot restored']
    return '\n'.join(actions)+'\n'

def session(root,uid,mode):
    test=mode in ('check','focus')
    root.mkdir(parents=True)
    setup(root,uid)
    if mode=='focus':
        assert uid=='W21_B_base'
        (root/'checks.txt').write_text('seek 94\nshot initial\n'
            +'preset jersey_ce\nselect W21_front\nset 0 480\nset 8 0.65\nset 9 18\nset 12 15\n'
            +'color 3394EE\nsave\nreset all\nload\nfit\nseek 205\nshot peak\nheat\nshot map\n')
    elif test:
        (root/'checks.txt').write_text(checks(uid))
    mark=fingerprint(uid)
    (root/'inputs').write_text(mark)
    from outfit import run,model
    # The process owns the model cache. Rebuild when loading another set of directional limits.
    addr=os.environ['TRP_FRAME_SOCKET']
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(addr)
        server.listen(1)
        server.settimeout(150)
        for index in range(1,100000):
            job=root/str(index)
            while not any((job/k).is_file() for k in ('cold','fit')):
                time.sleep(.02)
            try:
                cold=(job/'cold').exists()
                rows=parse(uid,(job/('cold' if cold else 'fit')).read_text())
                key=digest(uid,mark,rows)
                atomic(job/'key',key)
                cache=root/'cache'/key
                if cache.exists() and not cold:
                    saved=Path(cache.read_text())
                    if (saved/'display.bin').exists() and files_hash([saved/'display.bin'])==(saved/'checksum').read_text():
                        atomic(job/'ready','hit|'+str(saved))
                        continue
                dst=job/groups[uid]
                print('prepare',index,key,flush=True)
                prepare(dst,uid,rows)
                model.cache_clear()
                def configure(s):
                    with np.load(dst/'main/directions.npz') as d:
                        s.tr.g['work_ratio']=s.m.g['work_ratio']=s.m.warp=d['work']
                        s.m.envelope=np.where(np.isfinite(d['limit']),d['limit'],s.m.envelope)
                atomic(job/'ready','solve|'+str(dst))
                with server.accept()[0] as conn:
                    conn.settimeout(120)
                    run(conn,dst,ax,h,c5,configure)
                # UE writes the displayed mesh one tick later, after submission and read-back.
                main=dst/'main'
                for _ in range(3000):
                    if (main/(uid+'.solver')).exists():
                        break
                    time.sleep(.02)
                else:
                    raise TimeoutError('missing UE result')
                nb,n,count=dimensions(uid)
                data=view(dst/'room',uid,'move',n,nb)
                y=np.memmap(main/(uid+'.bin'),'f','r',shape=(count,n,3))
                with (dst/'display.bin').open('wb') as fp:
                    with (dst/'room'/uid/'sf7.bin').open('rb') as src:
                        fp.write(src.read(data.offset))
                    for frame,shown in zip(data,y):
                        frame[:nb].tofile(fp)
                        shown.tofile(fp)
                atomic(dst/'checksum',files_hash([dst/'display.bin']))
                cache.parent.mkdir(exist_ok=True)
                if not cold:
                    atomic(cache,str(dst))
                atomic(job/'done','done|'+str(dst))
            except Exception:
                traceback.print_exc()
                atomic(job/'error','fit failed, see worker.log')
                if test:
                    raise

if __name__=='__main__':
    session(Path(sys.argv[1]).resolve(),sys.argv[2],sys.argv[3])
