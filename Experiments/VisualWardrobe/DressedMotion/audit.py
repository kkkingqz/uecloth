"""Offline geometry verification. This module never runs inside the synchronous worker."""
import csv,sys,time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from model import save,length,cap,column,correction,skin_matrix,Inspector,probe
from restore import reconstruct
from package_io import Package,sha
from inputs import strain
from geometry import smooth
from inspect_outfit import contacts,KEYS

def peak(d):
    return length(d).max()

def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def init(cache):
    global package,ins,shell,fix,rig
    package=Package(cache)
    rig=package.get('body')
    guard={k[6:]:v for k,v in rig.items() if k.startswith('guard_')}
    ins=Inspector(probe,guard)
    fix=correction(guard['v'],rig)
    shell=skin_matrix(dict(vertices_cm=guard['v']/10,indices=guard['indices'],
                           weights=guard['weights'],labels=rig['labels']))

def part(args):
    out,name,uid,key,count,lo,hi=args
    layers=package.open(uid)[1]
    g,v=layers[-1]
    n=len(g['mass'])
    total=sum(len(t['mass']) for t,_ in layers)
    pin=np.concatenate([s['pin'] for _,s in layers[::-1]])
    retained=pin[g['f']].all(1)
    w=np.concatenate([s['blend'] for _,s in layers[::-1]]).astype(float)[:,None]
    main=out/'main'
    dst=out/name
    def data(k):
        return np.load(dst/(k+'.npy'),mmap_mode='r')
    skin,guide,mixed,shown=map(data,['skin','guide','mixed','shown'])
    shape=(count,total,3)
    raw=np.memmap(main/(name+'.solver'),'<f4','r',shape=shape)
    final=np.memmap(main/(name+'.bin'),'<f4','r',shape=shape)
    sl=slice(lo,hi)
    np.testing.assert_array_equal(shown[sl],final[sl])
    np.testing.assert_array_equal(raw[sl][:,pin],guide[sl][:,pin])
    if not lo:
        body,q=reconstruct(package,uid)
        assert peak(guide[0]*1000.-np.vstack(q[::-1]))<.001
        assert peak(skin[0]*1000.-body)<.001
        np.testing.assert_array_equal(guide[0],raw[0])
    top=len(layers)==2
    empty=np.empty((0,3),'i')
    inner=layers[0][0]['f'] if top else empty
    stages={'guide':guide,'solver':raw,'mix':mixed,'display':final}
    hits=contacts(out.parent/'measure.so',rig['faces'],g['f'],empty,inner,n,0,
                  skin[sl],[stage[sl] for stage in stages.values()])
    ids=rig['gravity_ids']
    joints=len(rig['labels'])
    src=np.memmap(dst/'source.bin','<f4','r',shape=(count,joints*12+3*len(skin[0])+6*len(ids)))
    poses=src[:,:joints*12].reshape(count,joints,3,4)
    np.testing.assert_array_equal(poses[sl],np.load(out/(key+'.npy'))[sl])
    rows=[]
    for i in range(lo,hi):
        anchor=guide[i].astype(float)*1000
        delta=raw[i].astype(float)*1000-anchor
        weight=w+w*(1-w)*smooth((length(delta)[:,None]-4.)/14.)
        predicted=anchor+weight*delta
        error=peak(predicted-mixed[i].astype(float)*1000)
        assert error<.001,error
        # Compare to the same moving skin without clothing, including inertia limits.
        base,G,S=np.split(src[i,joints*12:].astype(float).reshape(-1,3)*10,[len(skin[i]),len(skin[i])+len(ids)])
        t=poses[i].astype(float)
        ins.v=np.ascontiguousarray(fix(shell@column(t)*10,t))
        base[ids]+=G
        base[ids]+=cap(S-G,ins.distance(base[ids]))
        actual=skin[i].astype(float)*1000
        bare,dressed,added,core=ins.pairs(base,np.ascontiguousarray(rig['faces'],'i'),[actual])[0]
        common=dict(case=name,tick=i,frame=i-36,free_skin=bare,skin=dressed,added=added,reserve=core,
                    mix_error_mm=error,display_pin_mm=peak((final[i,pin]-guide[i,pin])*1000.),
                    solver_display_mm=peak((raw[i]-final[i])*1000.))
        for j,(stage,points) in enumerate(stages.items()):
            q=points[i].astype(float)*1000.
            ratios=strain(g,q[:n])/g['hard_ratio']
            worst=ratios.max()
            if top:
                tg=layers[0][0]
                worst=max(worst,(strain(tg,q[n:])/tg['hard_ratio']).max())
            rows.append(dict(**common,stage=stage,limit=worst,held=ratios[retained].max(),
                             **dict(zip(KEYS,hits[i-lo,j]))))
    return rows

def verify(cache,out,names,restarts=None):
    jobs=[]
    for line in (out/'main/plan.txt').read_text().splitlines():
        name,uid,key,_,_,_,count,*_=line.split()
        if names and name not in names:
            continue
        count=int(count)
        trace=read(out/'main'/(name+'.csv'))
        assert len(trace)==count
        starts={0} if restarts is None else restarts[key]
        for i,r in enumerate(trace):
            assert int(r['step'])==i and int(r['restart'])==int(i in starts)
            assert float(r['pin_mm'])==float(r['proxy_mm'])==0
            assert int(r['it'])==int(r['sub'])==(0 if i in starts else 4)
        jobs.extend((out,name,uid,key,count,k,min(k+12,count)) for k in range(0,count,12))
    assert jobs
    result={}
    with ProcessPoolExecutor(max_workers=5,initializer=init,initargs=(cache,)) as pool:
        for args,rows in zip(jobs,pool.map(part,jobs)):
            case=args[1]
            result.setdefault(case,[]).extend(rows)
            if args[-1]==args[4]:
                save(out/case/'geometry.csv',result.pop(case))
                print('verified',case,flush=True)

if __name__=='__main__':
    verify(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
