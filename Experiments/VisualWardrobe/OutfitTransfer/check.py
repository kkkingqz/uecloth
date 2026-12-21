"""All poses, exact inputs and returns. Preserves the four V09.6.2 geometry stages."""
import os,sys,json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from DressedMotion import audit
from package_io import Package
from costs import read,save,values


def jobs(folder,body,selected):
    p=Package(folder/'fit/package')
    assert p.body==body
    out=folder/'live'
    routes=(out/'main/plan.txt').read_text().splitlines()
    assert len(routes)==11
    for ix,line in enumerate(routes):
        name,uid,key,level,proxy,method,count,*_=line.split()
        if selected and name not in selected:
            continue
        recorded=read(out/'main'/(name+'.csv'))
        wr=read(out/name/'timing.csv')
        assert len(recorded)==len(wr)==int(count)
        assert (method=='bound')==(uid=='W09')
        assert key==('joined' if name.endswith('0') else 'stand')
        a,layers,_=p.open(uid)
        dynamic=sum(int((~v['pin']).sum()) for _,v in layers)
        for j,(r,w) in enumerate(zip(recorded,wr)):
            assert int(r['step'])==int(w['step'])==j
            assert int(r['restart'])==int(j==0)
            assert int(w['reused'])==int(key=='stand')
            assert int(r['dynamic'])==dynamic and not float(r['pin_mm']) and not float(r['proxy_mm'])
            assert int(r['sub'])==int(r['it'])==(4 if j and dynamic else 0)
            assert float(r['gpu_ms'])>0.
        count=int(count)
        yield from ((out,name,uid,key,count,j,min(j+10,count)) for j in range(0,count,10))


def check(folder,body,selected):
    work=list(jobs(folder,body,selected))
    assert work
    with ProcessPoolExecutor(max_workers=int(os.getenv('TRP_JOBS','4')),initializer=audit.init,
                             initargs=(folder/'fit/package',)) as pool:
        rows=[]
        for task,result in zip(work,pool.map(audit.part,work)):
            rows.extend(result)
            if task[-1]==task[4]:
                assert len(rows)==4*task[4]
                # Do not round the fabric ratio before testing it against one.
                audit.save(task[0]/task[1]/'geometry.csv',rows)
                print('verified',body,task[1],task[4],flush=True)
                rows=[]


if __name__=='__main__':
    check(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
