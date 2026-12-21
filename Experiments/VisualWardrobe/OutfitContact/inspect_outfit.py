"""Audit every measured step independently of frame timing and GPU smoothing."""
import csv
import ctypes as ct
import time
from concurrent.futures import ProcessPoolExecutor
from catalog import (Path,sys,np,view,has_top,has_belt,strip,SEG,BELT_MM,SETTLE,patterns,
                     item,garment,rigs,cases,N,MOTION)
from inputs import strain
from tracks import save
from renewal import take

KEYS='body_outer body_belt body_top outer_self outer_belt outer_top belt_self belt_top top_self reversed_outer reversed_belt'.split()


def norm(x):
    return np.linalg.norm(x,axis=-1)


def contacts(lib,body,outer,belt,top,n,b,x,stages):
    test=ct.CDLL(str(lib)).layers
    test.restype=None
    f=np.ascontiguousarray(body,'i')
    t=np.ascontiguousarray(np.vstack([outer,belt+n,top+n+b]),'i')
    def ptr(q):
        assert q.flags.c_contiguous
        return ct.c_void_p(q.ctypes.data)
    counts=np.zeros((len(x),len(stages),len(KEYS)),'i')
    for lo in range(0,len(x),24):
        sl=slice(lo,lo+24)
        skin=np.ascontiguousarray(x[sl],float)*1000.
        cloth=np.ascontiguousarray(np.stack([v[sl] for v in stages],axis=1),float)*1000.
        assert f.min()>=0 and t.min()>=0 and f.max()<skin.shape[1] and t.max()<cloth.shape[2]
        assert np.isfinite(cloth).all() and np.isfinite(skin).all()
        test(skin.shape[1],len(f),ptr(f),cloth.shape[2],len(t),ptr(t),len(outer),len(belt),n,b,
             len(skin),len(stages),ptr(skin),ptr(cloth),ptr(counts[sl]))
    return counts


def cap(code,b):
    from model import fit as FITS
    return np.load(FITS/'fit'/f'{code}_{b}_press.npz')['hard_ratio']


def inspect(job):
    root,ax,line=job
    name,uid,_,_,_,_,count,*_=line.split()
    pair,mode=uid[:5],uid[6:]
    code,b=uid[:3],uid[4]
    main=root/'main'
    d=root/'room'/uid
    data=(d/'support.bin').read_bytes()
    _,total,_,_=np.frombuffer(data,'i',4)
    pin=np.frombuffer(data,'u1',total,16).astype(bool)
    weight=np.frombuffer(data,'f',total,16+total)
    g,band=garment(ax,code,b)
    t,_=item(patterns,'W09')
    rig=np.load(rigs/b/'rig.npz')
    n,nb=len(g['mass']),len(rig['vertices_cm'])
    belt=has_belt(mode)
    top=has_top(mode)
    v=3*SEG if belt else 0
    assert total==n+v+len(t['mass'])*top
    assert not pin[n:n+v].any() and pin[n+v:].all()
    src=view(root/'room',uid,'move',total,nb)[:int(count)]
    x=src[:,:nb]
    guide=src[:,nb:]
    tr,z=take(main,name,total)
    raw=np.memmap(main/(name+'.solver'),'<f4','r',shape=z.shape)
    mix=np.load(main/(name+'.npy'),mmap_mode='r')
    assert len(tr)==len(x)==len(mix) and (tr['step']==np.arange(len(tr))).all()
    assert tr['restart'].sum()==tr['restart'][0]==1 and (tr['dynamic']==(~pin).sum()).all()
    assert tr['pin_mm'].max()==tr['proxy_mm'].max()==0 and (tr['gpu_ms']>0).any()
    assert (tr['it'][1:]==4).all() and (tr['sub'][1:]==4).all()
    assert (tr['particles']==(n if mode=='ghost' else total)).all()
    for y in (raw,mix):
        np.testing.assert_array_equal(y[:,pin],guide[:,pin])
    np.testing.assert_array_equal(z[:,n+v:],guide[:,n+v:])
    np.testing.assert_allclose(z[:,n:n+v],raw[:,n:n+v],atol=1.e-6,rtol=0)
    stages={'chaos':raw,'mix':mix,'display':z}
    if top:
        blind=z.copy()
        blind[:,:n]=np.load(main/(name+'_blind.npy'),mmap_mode='r')
        stages['blind']=blind
    empty=np.empty((0,3),'i')
    hits=contacts(root.parent/'measure.so',rig['faces'],g['f'],strip()[0] if belt else empty,
                  t['f'] if top else empty,n,v,x,list(stages.values()))
    target=cap(code,b)
    th=cap('W09',b)
    rows=[]
    for j in range(len(z)):
        # Store frame zero of the opening separately from the 36 setup steps.
        frame=j-SETTLE
        for a,(stage,y) in enumerate(stages.items()):
            cloth=y[j].astype(float)*1000
            k=dict(case=name,tick=j,frame=frame,stage=stage,**dict(zip(KEYS,hits[j,a])))
            outer=cloth[:n]
            row=dict(outer_limit=(strain(g,outer)/target).max(),
                top_limit=(strain(t,cloth[n+v:])/th).max() if top else '',
                belt_mm='',belt_peak='',belt_offset_mm='',correction_mm='')
            if belt:
                rings=cloth[n:n+v].reshape(3,SEG,3)
                length=norm(rings-np.roll(rings,1,axis=1))
                # Height in the fitted waistband plane, relative to that same frame.
                center=outer[band].mean(0)
                axis=np.linalg.svd(outer[band]-center,full_matrices=False)[2][-1]
                axis*=np.sign(axis[2])
                row.update(belt_mm=length[1].sum(),belt_peak=length.max()*SEG/BELT_MM,
                           belt_offset_mm=np.median((rings[1]-center)@axis))
            if stage=='display':
                row['correction_mm']=norm(outer-mix[j,:n].astype(float)*1000).max()
            rows.append(dict(**k,**row))
    save(root/'checks'/(name+'.csv'),rows)
    print('audited',name,len(rows),flush=True)


def run(root,ax):
    jobs=[]
    (root/'checks').mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for line in (root/'main/plan.txt').read_text().splitlines():
            key=line.split()[0]
            for _ in range(900):
                # UE closes the readback files independently of the worker.
                log=root/'main/run.log'
                if (key+' done' in (root/'worker.log').read_text().splitlines() and log.exists()
                        and 'V07_END '+key+'\n' in log.read_text()):
                    break
                if 'Traceback' in (root/'worker.log').read_text():
                    raise RuntimeError(key)
                time.sleep(1)
            else:
                raise RuntimeError(key)
            if not (root/'checks'/(key+'.csv')).exists():
                jobs.append(pool.submit(inspect,(root,ax,line)))
        for result in jobs:
            result.result()


if __name__=='__main__':
    run(*[Path(p).resolve() for p in sys.argv[1:3]])
