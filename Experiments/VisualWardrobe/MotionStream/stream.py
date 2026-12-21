"""Connect retargeted matrices to V02.5 without using surface caches."""
import csv
from pathlib import Path
import sys

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from MotionHistory.prepare import unpack


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def slices(out):
    total=0
    for row in rows(out/'segments.csv'):
        start,n,reset=[int(row[k]) for k in ('frame','frames','reset')]
        key=row['key']
        if start!=total or n<=0 or reset not in (0,1) or (not total and not reset):
            raise ValueError(row)
        if not key or not key.replace('_','').isalnum():
            raise ValueError(key)
        total+=n
        yield key,slice(start,total),bool(reset)


def guided(out,b,n):
    path=out/'check'/b/'mesh.bin.motion'
    joints=len((out/"check/bones.txt").read_text().splitlines())
    if path.stat().st_size!=n*4*joints*16*4:
        raise ValueError(path)
    ue=np.memmap(path,'<f4','r',shape=(n,4,joints,4,4))
    # V06.1 mode guided. Convert UE row vectors into Anny rest axes.
    m=ue[:,3].swapaxes(-1,-2)[:,:,[1,0,2],:][:,:,:,[1,0,2,3]]
    if not np.isfinite(m).all():
        raise ValueError('non-finite transforms')
    return np.ascontiguousarray(m)


def pack(out,bodies,dest,segments,reverse=True):
    dest.mkdir()
    n=segments[-1][1].stop
    keys=[p[0] for p in segments]
    if len(set(keys))!=len(keys):
        raise ValueError('duplicate id')
    profiles=(bodies/'profiles.txt').read_text()
    (dest/'profiles.txt').write_text(profiles)
    storage=segments[::-1] if reverse else segments
    (dest/'clips.txt').write_text(''.join(k+'\n' for k,_,_ in storage))
    (dest/'route.txt').write_text(''.join(('reset ' if r else 'continue ')+k+'\n' for k,_,r in segments))
    for b in profiles.splitlines():
        header,_,_=unpack(bodies,b)
        m=guided(out,b,n)
        with (dest/(b+'.bin')).open('xb') as f:
            f.write(header[:16]+len(keys).to_bytes(4,'little')+header[20:])
            for _,span,_ in storage:
                if len(m[span])>5000:
                    raise ValueError('split the segment at 5000 samples')
                f.write(len(m[span]).to_bytes(4,'little'))
                m[span].tofile(f)
        _,_,clips=unpack(dest,b)
        np.testing.assert_array_equal(np.concatenate([clips[k] for k in keys]),m)
        print(dest.name,b,len(segments),n)


def annotate(out,dest):
    # Include only the bind metadata needed to recover velocities and support.
    # No dependency on the full editor dumps when consuming a published pack.
    from Reserve.motion import read_body_mesh,compose
    src=out/'check'
    names=(src/'bones.txt').read_text().splitlines()
    parents=np.fromfile(src/'input.bin','<i4',len(names))
    assert len(names)==len(parents) in (104,163)
    for body in (dest/'profiles.txt').read_text().splitlines():
        rig=compose(read_body_mesh(src,body)[1],parents)[0][:,:3,3]
        np.savez(dest/(body+'.rig.npz'),heads_cm=rig,parents=parents,labels=names,rate=60)
    stance=np.load(out/'stance.npy')
    index={k:span for k,span,_ in slices(out)}
    assert stance.shape==(max(v.stop for v in index.values()),2)
    np.savez(dest/'support.npz',**{k:stance[span] for k,span in index.items()})


def build(out,bodies):
    segments=list(slices(out))
    pack(out,bodies,out/'parts',segments)
    annotate(out,out/'parts')
    breaks=[s.start for _,s,r in segments if r]+[segments[-1][1].stop]
    long=[('take'+str(i),slice(u,v),True) for i,(u,v) in enumerate(zip(breaks,breaks[1:]))]
    pack(out,bodies,out/'whole',long)
    # Rename and reorder all physical clips while preserving the logical timeline.
    alt=[('item'+str(i),s,r) for i,(_,s,r) in enumerate(segments)]
    pack(out,bodies,out/'alias',alt,reverse=False)


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
