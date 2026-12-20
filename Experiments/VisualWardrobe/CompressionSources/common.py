"""Shared measurement units and volume calibration. The DCCs generate actual fields."""
import sys
import time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'StaticCompression'))
from geometry import Patch, REGIONS, apply, coefficients, patch, length, volume

def source(folder,body):
    with np.load(folder/'input'/(body+'.npz')) as z:
        return [z[k] for k in ('x','f','weights','depth','gap')]


def calibration(x,f,p):
    mask=np.zeros(len(x),bool)
    mask[p.ids]=True
    t=x[f[mask[f].any(axis=1)]]
    k=coefficients(p,t,15,'balanced')
    assert k[0]==15
    return k


def from_fields(x,f,weights,depth,gap,zone,vectors):
    # No Python shape is read here. Build the sparse indexing on the native fields.
    center=np.average(x,weights=weights**3,axis=0)
    ids=np.flatnonzero(np.any(vectors!=0,axis=(1,2))).astype('i')
    mapping=np.full(len(x),len(ids),'i')
    mapping[ids]=np.arange(len(ids))
    faces=mapping[f[(mapping[f]!=len(ids)).any(1)]]
    press=abs(vectors[:,0,1])
    ix=np.flatnonzero(press)
    caps=np.minimum(depth[ix],gap[ix]*.8)/press[ix]
    j=caps.argmin()
    return Patch(center,ids,vectors[ids],faces,float(caps[j]),int(ix[j]),float(np.min(.8*gap[ix]/press[ix])))


def record(dst,body,zone,delta,k,started,fields):
    assert np.isfinite(delta).all() and len(delta)==68558
    ids=np.flatnonzero(np.any(delta!=0,axis=1)).astype('i')
    path=dst/(body+'_'+zone+'.npz')
    np.savez_compressed(path,ids=ids,delta_mm=delta[ids].astype('f'),coeff_mm=k)
    print('MORPH',dst.name,body,zone,len(ids),path.stat().st_size,round(time.perf_counter()-started,6),fields,flush=True)
