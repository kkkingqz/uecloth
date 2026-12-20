"""Independent NumPy counterpart to the two Houdini topological passes."""
from dataclasses import replace
import sys
import time
from pathlib import Path
import numpy as np
from common import source, calibration, record, REGIONS, patch, apply


def spread(p):
    # On the closed oriented mesh each outgoing half-edge occurs once.
    # The extra local index stands for fixed neighbours outside the support.
    a=p.faces.ravel()
    b=np.roll(p.faces,-1,axis=1).ravel()
    n=len(p.ids)
    v=np.zeros((n+1,3,3),'f')
    v[:n]=p.vectors
    free=np.flatnonzero(np.any(v[:,1:]!=0,axis=(1,2)))
    count=np.bincount(a,minlength=n+1).astype('f')
    for _ in range(2):
        tmp=np.zeros_like(v[:,1:])
        np.add.at(tmp,a,v[b,1:])
        v[free,1:]=.5*(v[free,1:]+tmp[free]/count[free,None,None])
    return replace(p,vectors=v[:n])


def generate(root):
    dst=root/'python_blur'
    dst.mkdir()
    for body in 'SBT':
        start=time.perf_counter()
        x,f,w,depth,gap=source(root,body)
        for j,zone in enumerate(REGIONS):
            stamp=time.perf_counter()
            p=spread(patch(x,f,w[:,j],depth,gap,zone))
            k=calibration(x,f,p)
            d=np.zeros_like(x)
            d[p.ids]=apply(p,k)
            record(dst,body,zone,d,k,stamp,len(p.ids))
        print('BODY python_blur',body,time.perf_counter()-start,flush=True)


if __name__=='__main__':
    generate(Path(sys.argv[1]))
