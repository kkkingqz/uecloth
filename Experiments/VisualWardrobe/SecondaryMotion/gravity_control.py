"""Swap only the static displacement. Keep the UE controller and dynamic fields identical."""
from pathlib import Path
import sys
import numpy as np
from prepare import skin
from measure import NAMES, intervals, reducer, save, Recording


def compare(dest, source, basis, body, clip):
    path=dest/body/clip
    data=np.load(path/'displacements.npy',mmap_mode='r')
    ref=Recording(source/body,'gravity' if clip=='roll' else 'reference')
    cache=dict(np.load(basis/body/'basis.npz'))
    rig=dict(np.load(source/body/'rig.npz'))
    ids=cache['ids']
    active=np.searchsorted(ref.ids,ids)
    np.testing.assert_array_equal(ref.ids[active],ids)
    zones,reduce=reducer(rig,ids)
    weights=skin(rig,ids)
    fields=np.stack((cache['left'],cache['supine'],-cache['stand']),axis=1)
    vertical=np.zeros((len(ids),3))
    vertical[:,2]=cache['stand'][:,2]
    energy=np.load(path/'motion_stats.npz')['error2']
    result=np.zeros((len(data),3,len(NAMES)-2,len(zones)))
    result[:,0]=energy[:,2:]
    # |residual + correction|^2 = |residual|^2 + 2 dot + |correction|^2.
    for i,m in enumerate(ref.m):
        r=m[:,:,:3]
        rot=(weights@r.reshape(-1,9)).reshape(-1,3,3)
        coeff=-rot[:,2,:]
        local=np.einsum('ni,nij->nj',coeff,fields)
        skin3=np.einsum('nij,nj->ni',rot,local)
        reference=(ref.x[i,active]-ref.p[ref.ix[i],ids])*1000
        residual=data[i]-reference
        for j,other in enumerate((skin3,vertical),1):
            delta=other-data[i,0]
            linear=np.einsum('knj,nj->nk',residual,delta)
            result[i,j]=result[i,0]+(reduce@(2*linear+(delta**2).sum(1,keepdims=True))).T
    assert result.min()>-1e-4
    ranges=intervals(body,clip)
    if clip=='roll':
        ranges.update(bent_hold=(99,108),kneel_hold=(191,200))
    for phase,(start,end) in ranges.items():
        block=np.sqrt(np.maximum(0,result[start:end+1].mean(0)))
        for j,method in enumerate(NAMES[2:]):
            for zone in ('all','chest','abdomen'):
                a,b,c=block[:,j,zones.index(zone)]
                yield dict(body=body,clip=clip,phase=phase,method=method,zone=zone,
                           zone3_mm=a,skin3_mm=b,vertical_mm=c)


if __name__=='__main__':
    dest,motion,roll,basis=map(Path,sys.argv[1:5])
    rows=[]
    for b in 'BST':
        for clip,source in [('motion',motion),('roll',roll)]:
            rows.extend(compare(dest,source,basis,b,clip))
            print(b,clip,flush=True)
    save(dest/'gravity.csv',rows)
