"""Prepare P0 once, and regenerate an independent V03.1 control from its inputs."""
from pathlib import Path
import sys
import time
import numpy as np
from common import source, calibration, record, REGIONS, apply, patch, Patch
from series import inputs


def prepare(out,library,rigs,reserve,bases):
    (out/'input').mkdir()
    for b in 'SBT':
        x,f,inspector=inputs(b,library,rigs,reserve,bases)
        with np.load(reserve/b/'controls.npz') as raw:
            weights=raw['region_weights'][:,[list(raw['zones']).index(z) for z in REGIONS]].astype(float)
            np.savez(out/'input'/(b+'.npz'),x=x,f=f,weights=weights,depth=raw['depth_mm'],gap=inspector.distance(x))


def regenerate(out,old):
    dst=out/'python'
    dst.mkdir()
    for b in 'SBT':
        start=time.perf_counter()
        x,f,w,depth,gap=source(out,b)
        for j,zone in enumerate(REGIONS):
            t=time.perf_counter()
            p=patch(x,f,w[:,j],depth,gap,zone)
            k=calibration(x,f,p)
            d=np.zeros_like(x)
            d[p.ids]=apply(p,k)
            record(dst,b,zone,d,k,t,len(p.ids))
            control=Patch.load(old/b/(zone+'.npz'))
            np.testing.assert_array_equal(p.ids,control.ids)
            np.testing.assert_array_equal(p.vectors,control.vectors)
        print('BODY python',b,time.perf_counter()-start,flush=True)


if __name__=='__main__':
    out,old,*rest=map(Path,sys.argv[1:])
    if rest:
        prepare(out,*rest)
    regenerate(out,old)
