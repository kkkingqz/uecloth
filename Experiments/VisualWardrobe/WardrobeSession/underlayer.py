"""Unloaded body and W09 alone, on the same V06 pose histories as the outer garments."""
from pathlib import Path
import sys
import json
import numpy as np
from library import (rigs, dimensions, SETTLE, original, prior, ax, MOTION, write_panels)
from refit import top, source, configure, load, SimpleNamespace, guide, offset, cap

def surface(pair,rows):
    code,b=pair.split('_')
    t=top(b)
    m,start,n=source(ax,code,b,MOTION[code])
    t.reader=m.reader
    local=configure(t,'W09',rows)
    for j in range(0 if code=='W44' else start,start+n):
        pose=SimpleNamespace(matrix_cm=m.reader.data[j]['m'],step=j,reset=j==0 or (j==start and code=='W21'))
        x,d,_=t.reader.at(pose)
        k=t.drive(pose,x,d)
        if j<start:
            continue
        skin,_,r=load(t,pose,x,d,k,local)
        raw=offset(t,guide(t,pose,skin,k,r),local,1.72)
        cloth=t.geo.correct(skin,raw,local[2])
        ids=np.flatnonzero(np.any(d!=0,axis=1))
        bare=x.copy()
        bare[ids]+=cap(d[ids],t.ins.distance(x[ids]))
        yield bare,skin,cloth,t.geo.t

def header(fp,b,g):
    np.array([0x31504653,1,60,1],'i').tofile(fp)
    rig=np.load(rigs/b/'rig.npz')
    for n,f in [(len(rig['vertices_cm']),rig['faces']),g]:
        np.array([n,n,f.size],'i').tofile(fp)
        np.arange(n,dtype='i').tofile(fp)
        f.astype('i').tofile(fp)
        np.zeros((n,4),'f').tofile(fp)

def build(root,pair,edit=None):
    inner=pair+'_inner'
    rows=original(inner) if edit is None else edit
    nb,n,count=dimensions(inner)
    def folder(uid):
        p=root/uid/'room'/uid
        p.mkdir(parents=True)
        (p/'clips.txt').write_text(f'Anny {pair[-1]}|{uid}|{uid}|L\nmove|{MOTION[pair[:3]]}|{count}|0|0\n')
        write_panels(root/uid,uid,dimensions(uid)[1])
        return p/'sf7.bin'
    from contextlib import ExitStack
    with ExitStack() as stack:
        if edit is None:
            bare=stack.enter_context(folder(pair+'_skin').open('xb'))
            out=stack.enter_context(folder(inner).open('xb'))
            check=np.load(prior/'prepared'/pair/'solo.npy',mmap_mode='r')
        else:
            out=stack.enter_context((root/'display.bin').open('xb'))
        peak=0.
        for i,(x,y,q,f) in enumerate(surface(pair,rows)):
            if i==0:
                header(out,pair[-1],(n,f))
                if edit is None:
                    header(bare,pair[-1],(0,np.empty(0,'i')))
            assert len(x)==len(y)==nb and len(q)==n
            if edit is None:
                np.testing.assert_array_equal(check[i],q.astype('f'))
            peak=max(peak,float(np.max(np.linalg.norm(y-x,axis=1))))
            data=np.vstack([y,q])
            assert np.isfinite(data).all() and np.isfinite(x).all()
            for _ in range(SETTLE+1 if i==0 else 1):
                (data*.001).astype('f').tofile(out)
                if edit is None:
                    (x*.001).astype('f').tofile(bare)
        assert i+1+SETTLE==count
        print(pair,'frames',i+1,'peak difference mm',peak,flush=True)

if __name__=='__main__':
    build(Path(sys.argv[1]),sys.argv[2],json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv)>3 else None)
