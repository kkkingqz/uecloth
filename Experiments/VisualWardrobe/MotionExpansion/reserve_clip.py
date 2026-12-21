"""V11.3. Interpret the sealed rest-axis curves on any of the 2403 skeletons."""
import json
from pathlib import Path
import sys
import time
import numpy as np
from scipy.spatial.transform import Rotation
from combined import profiles, baseline
from package_io import Package, sha
from prepare_motion import write_pack, matrices, WARM
from TissueLab.layout import layout

reserve=Path.home()/'Projects/TRP-Local/State/VisualWardrobe/V11-research'
spec=reserve/'clip1.json'


def compile_curve(rig):
    data=json.loads(spec.read_text())
    keys=np.asarray(data['frames'],int)
    assert data['fps']==60 and data['root']=='fixed' and keys[0]==0 and (np.diff(keys)>0).all()
    frame=np.arange(keys[-1]+1)
    k=np.minimum(len(keys)-2,np.searchsorted(keys,frame,side='right')-1)
    t=(frame-keys[k])/(keys[k+1]-keys[k])
    weight=t*t*(3-2*t)
    labels=rig['labels'].tolist()
    assert set(data['curves']).issubset(labels) and layout(rig['labels'])==(2403,12)
    h=rig['bone_heads_cm'].astype(float)
    p=rig['parents']
    local=np.tile(np.eye(4),(len(frame),len(h),1,1))
    world=np.empty_like(local)
    for name,curve in data['curves'].items():
        i=labels.index(name)
        values=np.asarray(curve['degrees'])
        angle=values[k]+weight*(values[k+1]-values[k])
        np.testing.assert_allclose(angle[keys],values,atol=1e-10)
        r=Rotation.from_euler(curve['axis'].lower(),angle[:,None],degrees=True).as_matrix()
        local[:,i,:3,:3]=r
        local[:,i,:3,3]=h[i]-r@h[i]
    for i,parent in enumerate(p):
        assert -1<=parent<i
        world[:,i]=local[:,i] if parent<0 else world[:,parent]@local[:,i]
    clip=world[:,:,:3].astype('<f4')
    a=clip.astype(float)
    r=a[...,:3]
    joint=np.column_stack((h,np.ones(len(h))))
    points=np.einsum('tnij,nj->tni',a,joint)
    target=np.einsum('tnij,nj->tni',a[:,p[1:]],joint[1:])
    pivot=np.linalg.norm(points[:,1:]-target,axis=2).max()*10
    foot=[labels.index(k) for k in ('root','foot.L','foot.R')]
    drift=np.linalg.norm(points[:,foot]-h[foot],axis=2).max()*10
    delta=r[:,p[1:]].swapaxes(-1,-2)@r[:,1:]
    err=abs(delta-local[:,1:,:3,:3]).max()
    assert pivot<.001 and drift==0 and err<1.e-6 and np.isfinite(a).all()
    np.testing.assert_array_equal(clip[[0,-1]],np.broadcast_to(np.eye(3,4),clip[[0,-1]].shape))
    return clip,dict(frames=len(clip),channels=len(data['curves']),bytes=clip.nbytes,
                     pivot_mm=float(pivot),fixed_mm=float(drift),local_error=float(err),sha256=sha(spec))


def prepare(cache,dst,route):
    package=Package(cache)
    body=package.body
    rig=package.get('body')
    old=profiles if body.startswith('New') else baseline
    known=np.load(old/body/'live/joined.npy')
    if route=='known':
        # Only bones, never the body or garment positions of the control.
        track=known[WARM:]
    else:
        t=time.perf_counter()
        track,meta=compile_curve(rig)
        meta['build_ms']=(time.perf_counter()-t)*1000
        # Test every non-neutral frame against the rotations in the control sequence.
        def fingerprints(row):
            return {v.tobytes() for v in np.round(row[...,:3]*1.e5).astype('i')}
        poses=fingerprints(track)
        poses.discard(np.broadcast_to(np.eye(3,dtype='i')*100000,(104,3,3)).tobytes())
        meta.update(nonzero_poses=len(poses),common=len(poses&fingerprints(known)))
        assert not meta['common']
        (dst/'compile.json').write_text(json.dumps(meta,indent=2)+'\n')
    stand=np.tile(np.eye(3,4,dtype='f'),(WARM,len(rig['labels']),1,1))
    joined=np.concatenate([stand,track])
    assert len(joined)<=500
    if route=='known':
        np.testing.assert_array_equal(joined,known)
    write_pack(cache,dst,dict(stand=stand,trial=track,whole=joined),2403)
    m=dst/'main/motion'
    np.testing.assert_array_equal(matrices(m,['whole'],[],body)['whole'],joined)
    np.save(dst/'joined.npy',joined)
    (m/'joined.txt').write_text('reset stand\ncontinue trial\n')
    timing=dst.name=='timing'
    if timing:
        np.testing.assert_array_equal(joined,np.load(dst.parent/'live/joined.npy'))
    lines=[]
    selected=('W09_W21','W09_W44') if timing and route=='motion' else package.sets
    for uid in selected:
        kind='bound' if uid=='W09' else 'base'
        key='whole' if timing else 'joined'
        lines.append(f'{uid}_fast0 {uid} {key} full all {kind} {len(joined)} 4 4 1 1 0 3 0 999\n')
    if not timing:
        for uid in package.sets:
            kind='bound' if uid=='W09' else 'base'
            lines.append(f'{uid}_fast1 {uid} stand full all {kind} {WARM} 4 4 1 1 0 3 0 999\n')
    (dst/'main/plan.txt').write_text(''.join(lines))


if __name__=='__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
