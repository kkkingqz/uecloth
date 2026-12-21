"""Reuse V09.6.2's independent CPU geometry tests on every stored frame."""
from concurrent.futures import ProcessPoolExecutor
import os,sys
from pathlib import Path
from DressedMotion import audit
from costs import save


def run(cache,root):
    jobs=[]
    for stage in ('reference','compare'):
        out=root/stage
        for line in (out/'main/plan.txt').read_text().splitlines():
            name,uid,key,_,_,_,count,*_=line.split()
            count=int(count)
            assert count==390 and key=='joined'
            jobs.extend((out,name,uid,key,count,k,min(k+10,count)) for k in range(0,count,10))
    assert len(jobs)==8*39
    with ProcessPoolExecutor(max_workers=int(os.getenv('TRP_JOBS','8')),initializer=audit.init,initargs=(cache,)) as pool:
        records=[]
        for job,rows in zip(jobs,pool.map(audit.part,jobs)):
            records.extend(rows)
            if job[-1]==job[4]:
                assert len(records)==390*4
                save(job[0]/job[1]/'geometry.csv',records)
                records=[]
                print('verified',job[1],flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
