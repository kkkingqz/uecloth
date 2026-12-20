"""Hold the entire input pose after frame 54. Only the solver can move the free panel."""
from pathlib import Path
import sys,shutil
import numpy as np
from review import Input,save,take,dist,rms


def prepare(room,out):
    folder=out/'hold'
    folder.mkdir()
    (folder/'input').symlink_to('../input')
    dst=out/'fixed'
    dst.mkdir()
    (dst/'bodies.txt').write_text('S|Anny S\n')
    keys=('W30','W44')
    (dst/'S').mkdir()
    (dst/'S/wardrobe.txt').write_text(''.join(s for s in (room/'S/wardrobe.txt').read_text().splitlines(True) if s.split('|')[0] in keys))
    for k in keys:
        a=Input(room,k)
        src=room/'S'/k
        p=dst/'S'/k
        p.mkdir()
        lines=(src/'clips.txt').read_text().splitlines()
        clip=next(s for s in lines if s.startswith('rapid_squats|')).split('|')
        clip[2]='175'
        (p/'clips.txt').write_text('\n'.join([lines[0],lines[1],'|'.join(clip)])+'\n')
        for file in ('fabric.txt','color.txt','support.bin'):
            shutil.copy(src/file,p/file)
        with (src/'sf7.bin').open('rb') as f,(p/'sf7.bin').open('xb') as g:
            header=bytearray(f.read(a.clips['stand'].offset))
            header[12:16]=int(2).to_bytes(4,'little')
            g.write(header)
            a.clips['stand'].tofile(g)
            a.clips['rapid_squats'][:55].tofile(g)
            for _ in range(120):
                a.clips['rapid_squats'][54].tofile(g)
        with (folder/'plan.txt').open('a') as f:
            for tag,prop,change,n in [('ref','base',999,175),('damped','damping',55,175),
                                       ('skin','friction',1,55)]:
                print(k+'_'+tag,k,'rapid_squats','trim','local100',prop,n,2,2,1,1,0,0,change,999,file=f)


def measure(room,out):
    rows=[]
    checks=[]
    for k in ('W30','W44'):
        a=Input(out/'fixed',k)
        z=a.clips['rapid_squats']
        assert np.array_equal(z[:55],Input(room,k).clips['rapid_squats'][:55]) and (z[55:]==z[54]).all()
        def read(batch,tag):
            t,x=take(out/batch,k+'_'+tag,a.n)
            assert np.array_equal(x[:,a.pin],z[:len(t),a.nb:][:,a.pin])
            assert (t['gpu_ms']>0).all()
            return x[:,~a.pin].astype(float)
        b=read('hold','ref')
        d=read('hold','damped')
        np.testing.assert_array_equal(b[:55],d[:55])
        np.testing.assert_array_equal(b[:55],read('serial','original'))
        for name,x in [('ref',b),('damped',d)]:
            speed=rms(dist(x[55:],x[54:-1]))*60
            for i in range(0,120,30):
                rows.append(dict(item=k,mode=name,start=i+55,frames=30,anchor_mm_s=0,
                    mean_rms_mm_s=speed[i:i+30].mean(),last_rms_mm_s=speed[i+29]))
        x=read('hold','skin')
        for tag,y in [('original',b[:55]),('friction_start',read('serial','friction_start')),
                      ('friction_live',read('serial','friction_live'))]:
            r=rms(dist(x,y))
            checks.append(dict(item=k,skin_only_step1_vs=tag,peak_mm=r[12:37].max(),end_active_mm=r[36]))
    save(out/'metrics/hold.csv',rows)
    save(out/'metrics/skin.csv',checks)


if __name__=='__main__':
    {'prepare':prepare,'measure':measure}[sys.argv[1]](*map(Path,sys.argv[2:]))
