"""Read the UE mesh, compare it to independent interpolation and inspect UV strain."""
import hashlib
from pathlib import Path
import sys
import numpy as np
from model import Model, table, norm, rotate
from shape import Probe
from fixture import sequence, sample
from bake import body


def quality(m,probe,skin,shirt):
    hits,folds,depth,_=probe.test(skin,shirt)[0]
    peak,over,edges=m.g.limits(shirt)
    tr=shirt[m.g.tri]
    grad=m.g.inv @ (tr[:,1:]-tr[:,:1])
    angle=(grad[:,0]*grad[:,1]).sum(1)/np.maximum(norm(grad).prod(1),1.e-12)
    return dict(hits=int(hits),folds=int(folds),depth=depth,ratio=peak,faces=over,edges=edges,
                shear95=np.percentile(np.rad2deg(np.arcsin(abs(angle).clip(0,1))),95),
                area01=np.percentile(norm(np.cross(grad[:,0],grad[:,1])),1))


def audit(p,a,o,z,k,label):
    m=body(p,a,z,k,label)
    orig=Model(p,a,k)
    probe=Probe(z,m)
    folder=z/label/k
    off=np.load(folder/'offsets.npy')
    old=np.load(o/'turn'/k/'offsets.npy')
    values=np.memmap(folder/'readback.bin','<f4','r').reshape(-1,len(m.rest)+4*len(m.shirt),3)
    assert np.isfinite(values).all()
    n=len(m.rest)
    j=0
    rows=[]
    summary=[]
    stored={}
    for name,motion,params in sequence(m,label):
        begin=j
        cache={}
        result=[]
        for i,(pose,u) in enumerate(zip(motion,params)):
            key=(pose.tobytes(),u.tobytes())
            v=values[j]
            if key not in cache:
                skin=m.skin(pose)
                base,r=m.patch(skin)
                ref=base+rotate(sample(off,u),r)
                prev=v[n:n+len(base)].astype(float)
                if label not in ('extra','local','compact','joint','center'):
                    start,s=orig.patch(orig.skin(pose))
                    prev=start+rotate(sample(old,u),s)
                shirt=v[-len(base):].astype(float)
                err=10*max(norm(skin-v[:n]).max(),norm(ref-shirt).max())
                assert err<.001,err
                delta=norm(shirt-prev)*10
                cache[key]=(j,dict(**quality(m,probe,v[:n],shirt),error=err,
                                   shift95=np.percentile(delta,95),shift=delta.max()))
            idx,data=cache[key]
            assert np.array_equal(values[idx],v)
            result.append(dict(body=k,variant=label,clip=name,frame=i,**data))
            j+=1
        assert np.array_equal(values[begin],values[j-1])
        # Only the grid section carries the chosen motion in the auxiliary table.
        assert np.array_equal(values[0,-len(m.shirt):],values[begin,-len(m.shirt):])
        q=values[begin:j,-len(m.shirt):].astype(float)
        prev=values[begin:j,n:n+len(m.shirt)].astype(float)
        accel=lambda x: np.percentile(norm(np.diff(x,n=2,axis=0))*10,99.9)
        peak=75 if name=='walk' else 90 if len(q)>90 else 0
        stored[name]=q[peak]
        metrics={f:round(float((min if f=='area01' else max)(r[f] for r in result)),6)
                 for f in data}
        desc=dict(body=k,variant=label,clip=name,frames=len(result),
                  contact=sum(r['hits']>0 for r in result),fold=sum(r['folds']>0 for r in result),
                  over=sum(r['ratio']>1 for r in result),**metrics,
                  diff2_mm=round(accel(q),5),patch_diff2_mm=round(accel(prev),5))
        summary.append(desc)
        print(*desc.values(),flush=True)
        rows.extend(result)
    assert j==len(values)
    table(folder/'motion.csv',summary)
    table(folder/'frames.csv',rows)
    np.savez_compressed(folder/'peaks.npz',**stored)
    with (folder/'readback.bin').open('rb') as fp:
        (folder/'readback.sha256').write_text(hashlib.file_digest(fp,'sha256').hexdigest()+'  readback.bin\n')

if __name__=='__main__':
    audit(*map(Path,sys.argv[1:5]),*sys.argv[5:])
