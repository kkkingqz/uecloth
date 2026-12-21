"""Audit the saved float32 candidates and test one local edit at the same 2 mm gap."""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
import csv
from study import CODES, BODIES, Geometry, load, save, strain, norm, classes

SAMPLES=np.array([[.5,.5,0.],[0.,.5,.5],[.5,0.,.5],[1/3,1/3,1/3]])


def intersect(locate,geo,x,y):
    out=np.empty((5000,2),'i')
    n=locate(len(geo.t),geo.t,y,len(geo.f),geo.f,x,len(out),out)
    assert n<=len(out)
    return out[:n]


def inspect(locate,geo,x,y):
    pairs=intersect(locate,geo,x,y)
    faces=np.unique(pairs[:,0])
    gap,_,_=geo.closest(x,y)
    result=dict(pairs=len(pairs),faces=len(faces),inside=int((gap<0).sum()),
                min_gap_mm=gap.min(),self=geo.pairs(x,[y])[0,1])
    if not len(faces):
        return result, y, []
    sample=SAMPLES@y[geo.t[faces]]
    d,ix,w=geo.closest(x,sample)
    point=np.einsum('ij,ijk->ik',w,x[ix])
    direction=sample.reshape(-1,3)-point
    normal=direction/d[:,None]
    assert np.isfinite(normal).all()
    # For each hit face, translate all corners by the correction at its
    # deepest midpoint or centroid. Average at vertices shared by hit faces.
    # A single geometric edit only; repeat tests from the untouched candidate.
    distance=d.reshape(-1,4)
    worst=np.argmin(distance,1)+np.arange(len(faces))*4
    offset=normal[worst]*np.maximum(0,2-d[worst])[:,None]
    move=np.zeros_like(y)
    ids=geo.t[faces].ravel()
    np.add.at(move,ids,np.repeat(offset,3,axis=0))
    move/=np.maximum(1,np.bincount(ids,minlength=len(y)))[:,None]
    g=geo.g
    panels=g['panel'][g['face_uv'][faces,0]]
    details=[]
    for name in np.unique(panels):
        select=panels==name
        h=g['height_mm'][geo.t[faces[select]]]
        details.append(dict(panel=name,faces=int(select.sum()),min_height_mm=h.min(),max_height_mm=h.max(),
                            detected=int((distance[select].min(1)<0).sum()),min_sample_mm=distance[select].min()))
    return result,y+move,details


def run(out,lib,patterns,matrix,rigs,basis,src):
    locator=ct.CDLL(str(out.parent/'locate.so')).locate_pairs
    i=ct.c_int
    I=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    D=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    locator.argtypes=[i,I,D,i,I,D,i,I]
    locator.restype=i
    rows,details=[],[]
    with (src/'cases.csv').open() as file:
        controls={(r['code'],r['body'],r['method']):int(r['contact'])
                  for r in csv.DictReader(file) if r['profile']=='catalog'}
    for code in CODES:
        info,g,f,free,dressed,actual=load(code,patterns,matrix,rigs,basis)
        geo=Geometry(lib,f,g)
        for b in BODIES:
            x=free[b]
            with np.load(src/(code+'_'+b+'.npz')) as pack:
                keys,coords=pack['keys'],pack['xyz_mm']
                for (method,source,profile),xyz in zip(keys,coords,strict=True):
                    if method not in ('loose_adjust','height_adjust') or profile!='catalog':
                        continue
                    key=dict(code=code,body=b,method=str(method))
                    y=np.ascontiguousarray(xyz,float)
                    data,z,panels=inspect(locator,geo,x,y)
                    details.extend([{**key,**p} for p in panels])
                    data['original_pairs']=controls[code,b,method]
                    data['new_pairs']=data['pairs']
                    data['new_self']=data['self']
                    data['new_inside']=data['inside']
                    data['max_shift_mm']=0.
                    data['area_change_pp']=0.
                    data['peak_before']=strain(g,y).max()
                    data['peak_after']=data['peak_before']
                    if panels:
                        counts=geo.pairs(x,[y,z])
                        assert counts[0,0]==data['pairs']
                        gap=geo.closest(x,z)[0]
                        s=strain(g,z)
                        def excess(r):
                            return np.average((r>g['work_ratio']).any(1),weights=g['area_mm2'])*100
                        data.update(new_pairs=counts[1,0],new_self=counts[1,1],new_inside=int((gap<0).sum()),
                                    max_shift_mm=norm(z-y).max(),area_change_pp=excess(s)-excess(strain(g,y)),
                                    peak_after=s.max())
                        np.savez(out/f'{code}_{b}_{method}.npz',xyz_mm=z,gap_mm=gap,ratios=s,
                                 zone=classes(g,info['contact_candidate'],gap))
                    rows.append({**key,**data})
    assert len(rows)==30
    save(out/'points.csv',rows)
    save(out/'panels.csv',details)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
