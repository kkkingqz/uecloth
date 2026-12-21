"""Isolate skeletal tracks. Recreate the UE tissue input solely from the equipped body and bones."""
from pathlib import Path
import sys
import numpy as np
from package_io import Package,sha
from model import save,stream,root
from motion import knee_weights,elbow_weights
from SecondaryMotion.prepare import anchors

ZONES='chest abdomen flank back glute thigh upperarm forearm calf'.split()
WARM=36
def matrices(src,keys,reads,body='B'):
    # Read only the header, lengths and requested transforms from the V02/V06 files.
    labels=(src/'clips.txt').read_text().splitlines()
    path=src/(body+'.bin')
    data={}
    with path.open('rb',buffering=0) as f:
        v,n,a,j,k=np.frombuffer(f.read(20),'<i4')
        assert (v,n,a,k)==(2401,68558,26767,len(labels))
        f.seek(12*n+137100*12+n*40+j*20+a*4+16*8+16*104*4*8+a*(16+9)*4,1)
        for name in labels:
            frames=int.from_bytes(f.read(4),'little')
            size=frames*104*12*4
            if name not in keys:
                f.seek(size,1)
                continue
            reads.append(dict(path=str(path.relative_to(root)),key=name,offset=f.tell(),bytes=size,metadata=20+4*len(labels)))
            data[name]=np.frombuffer(f.read(size),'<f4').reshape(frames,104,3,4)
        assert f.tell()==path.stat().st_size and set(keys)==set(data)
    return data

def prepare(package,out,pilot=False):
    reads=[]
    a=matrices(root/'2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack',['bend'],reads)
    b=matrices(stream/'parts',['regular_settle','quick_down','quick_up','quick_settle'],reads)
    squat=np.concatenate([b['regular_settle'][-24:],b['quick_down'],b['quick_up'],b['quick_settle']])
    clips={'squat':squat,'bend':a['bend']}
    assert [len(x) for x in clips.values()]==[96,181]
    save(out/'tracks.csv',reads)
    tracks={}
    for key,bones in clips.items():
        stand=np.tile(np.eye(3,4,dtype='f'),(WARM,104,1,1))
        track=np.concatenate([stand,bones])
        tracks[key]=track[np.r_[0,1,36,37,38]] if pilot else track
    counts=write_pack(package,out,tracks)
    cases=[]
    for uid in ['W21','W44','W09_W21','W09_W44']:
        for key,n in counts.items():
            cases.append(f'{uid}_{key} {uid} {key} full all base {n} 4 4 1 1 0 3 0 999\n')
    (out/'main/plan.txt').write_text(''.join(cases))

def write_pack(package,out,clips):
    prepared=Package(package)
    rig=prepared.get('body')
    body=prepared.body
    cache={k[8:]:v for k,v in rig.items() if k.startswith('gravity_')}
    ids=cache['ids']
    p=rig['vertices_cm'].astype('f')
    wt=rig['weights'][:,:8].astype(float)
    assert np.all(np.diff(rig['weights'],axis=1)<=0)
    wt/=wt.sum(axis=1,keepdims=True)
    corr=[]
    for func,factor in [(knee_weights,1.),(elbow_weights,.94)]:
        for ix,i,j,u,v in func(p.astype(float)*10,rig):
            corr.extend((k,i,j,x,y*factor) for k,x,y in zip(ix,u,v,strict=True))
    group=[ZONES.index(k.split('.')[0]) for k in cache['zones']]
    dst=out/'main/motion'
    dst.mkdir()
    (dst/'profiles.txt').write_text(body+'\n')
    (dst/'clips.txt').write_text(''.join(k+'\n' for k in clips))
    counts={}
    with (dst/(body+'.bin')).open('xb') as f:
        def put(value,dtype='<f4'):
            q=np.asarray(value,dtype)
            assert np.isfinite(q).all()
            q.tofile(f)
        put([2401,len(p),len(ids),len(corr),len(clips)],'<i4')
        put(p)
        put(rig['faces'],'<i4')
        put(rig['indices'][:,:8],'u1')
        put(wt)
        put(corr)
        put(ids,'<i4')
        put(group,'<i4')
        put(cache['reps'],'<i4')
        put(anchors(rig,cache),'<f8')
        put(cache['weights'])
        put(np.stack([cache['left'],cache['supine'],-cache['stand']],axis=1)*.1)
        for key,track in clips.items():
            counts[key]=len(track)
            put([len(track)],'<i4')
            put(track)
            np.save(out/(key+'.npy'),track)
    print('model SHA256',sha(dst/(body+'.bin')))
    return counts

if __name__=='__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]),'--pilot' in sys.argv)
