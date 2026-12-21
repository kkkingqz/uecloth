"""Check the complete time axis of the full and trimmed profiles and their recorded sources."""
from concurrent.futures import ProcessPoolExecutor
import sys
from pathlib import Path
import ctypes as ct
from review import Input,save,geometry


def worker(args):
    room,out,item,batch,label,clip,ix=args
    a=Input(room,item)
    lib=ct.CDLL(str(out/'contact.so'))
    return list(geometry(a,out/batch,item+'_'+label+'_'+clip,clip,len(a.clips[clip]),lib,ix))


def run(room,out):
    jobs=[]
    for item in ('W44','W30'):
        modes=[('cost','record'),('cost','full'),('refine','trim')]
        if item=='W44':
            modes.append(('refine','local'))
        for clip,n in [('stand',61),('rapid_squats',141),('reversals',175)]:
            for batch,label in modes:
                for i in range(0,n,16):
                    jobs.append((room,out,item,batch,label,clip,range(i,min(i+16,n))))
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=[row for group in pool.map(worker,jobs) for row in group]
    assert len(rows)==2639
    save(out/'metrics/dense.csv',rows)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
