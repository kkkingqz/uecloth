"""Compare UE positions with P1 and with independent numpy interpolation."""
from pathlib import Path
import sys, hashlib
import numpy as np
from model import Model, rotate, norm, table
from common import tracks
from shape import Probe

methods = ('patch','local42','sum','grid')


def expected(m,base,r,delta,blend):
    bend,lift = blend
    key = lift*8
    i = min(7,int(key))
    lo,hi = delta[:,:,i],delta[:,:,i+1]
    upright,bent = ((1-(key-i))*lo+(key-i)*hi).transpose(1,0,2)
    return np.array([base,base+rotate(bend*m.delta[0]+min(1.,2*lift)*m.delta[1],r),
                     base+rotate(upright+bend*m.delta[0],r),
                     base+rotate((1-bend)*upright+bend*bent,r)])


def run(p,a,o,k):
    m = Model(p,a,k)
    probe = Probe(o,m)
    n,g = len(m.rest),len(m.shirt)
    rows = []
    summary = []
    previous = None
    for order in ('raise','turn'):
        folder = o/order/k
        delta = np.load(folder/'offsets.npy')
        raw = np.memmap(folder/'readback.bin','<f4','r').reshape(1207,n+4*g,3)
        if previous is not None:
            assert np.array_equal(previous[:,:-g],raw[:,:-g])
        previous = raw
        j = 0
        cache = {}
        archive = {}
        for clip,motion,weights in tracks(m.folder,1):
            begin = j
            for frame,(pose,blend) in enumerate(zip(motion,weights)):
                j += 1
                sample = raw[j-1]
                if frame in (0,33,38,42,52,69,90):
                    archive[f'{clip}_{frame}'] = sample
                if order=='turn' and clip!='bend_arms':
                    assert np.array_equal(first[j-1],sample)
                    continue
                key = (pose.tobytes(),blend.tobytes())
                if key not in cache:
                    skin = m.skin(pose)
                    base,r = m.patch(skin)
                    ref = expected(m,base,r,delta,blend)
                    cloth = sample[n:].astype(float).reshape(4,g,3)
                    assert np.isfinite(sample).all()
                    diff = norm(ref-cloth).max(1)*10
                    err = norm(sample[:n]-skin).max()*10
                    measures = probe.test(sample[:n],*cloth)
                    axis,up = m.directions(pose)
                    stats = []
                    for i,x in enumerate(cloth):
                        peak,over,edges = m.g.limits(x)
                        q = np.percentile(m.g.stretch(x),95,axis=0)
                        offset = (x-cloth[0])*10
                        cuff = np.median((offset*axis).sum(1)[m.cuffs])
                        side = np.median(offset[m.side]@up)
                        hem = np.median(offset[m.hem]@up)
                        hits,folds,depth,face = measures[i]
                        stats.append(dict(hits=int(hits),folds=int(folds),depth=depth,face=int(face),
                                          ratio=peak,over=over,edges=edges,across95=q[0],along95=q[1],
                                          cuff=cuff,side=side,hem=hem,body_err=err,err=diff[i]))
                    cache[key] = j-1,stats
                idx,stats = cache[key]
                assert np.array_equal(sample,raw[idx])
                for i,name in enumerate(methods):
                    if order=='turn' and name!='grid':
                        continue
                    rows.append(dict(body=k,order=order,clip=clip,method=name,frame=frame,**stats[i]))
            assert np.array_equal(raw[0],raw[begin]) and np.array_equal(raw[0],raw[j-1])
            for name in methods:
                part = [r for r in rows if r['clip']==clip and r['method']==name and r['order']==order]
                if not part:
                    continue
                fields = ('hits','folds','depth','ratio','over','edges','across95','along95','body_err','err')
                high = {f:round(float(max(r[f] for r in part)),7) for f in fields}
                peak = part[90 if len(part)>90 else 0]
                summary.append(dict(body=k,order=order,clip=clip,method=name,frames=len(part),
                                    contact_frames=sum(r['hits']>0 for r in part),
                                    fold_frames=sum(r['folds']>0 for r in part),
                                    over_frames=sum(r['ratio']>1 for r in part),**high,
                                    **{s:round(peak[s],2) for s in ('cuff','side','hem')}))
            print(k,order,clip,j,flush=True)
        assert j==len(raw)
        if order=='raise':
            first=raw
        np.savez_compressed(folder/'samples.npz',**archive)
        with (folder/'readback.bin').open('rb') as f:
            (folder/'readback.sha256').write_text(hashlib.file_digest(f,'sha256').hexdigest()+'  readback.bin\n')
    table(o/f'{k}_frames.csv',rows)
    table(o/f'{k}_motion.csv',summary)

if __name__=='__main__':
    p,a,o,k = sys.argv[1:]
    run(Path(p),Path(a),Path(o),k)
