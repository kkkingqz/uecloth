"""Replay the actual LOD0 and morph buffers read back from UE on the P0 tracks."""
import sys
from pathlib import Path
import csv
import time

import numpy as np
from export_variants import ORDER, AXES, BASIS, CLIPS
from motions import table
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'Body'))
from dense_motion import skin_matrix

N=68558
METHODS=('individual','morph','corrected')


def read_mesh(path, shared=False):
    with path.open('rb') as f:
        def get(dtype,*shape):
            return np.fromfile(f,dtype,np.prod(shape)).reshape(shape)
        def bind():
            x=get('<f4',2,joints,4,4).astype(float).swapaxes(-1,-2)
            return BASIS@x@BASIS
        count,k,faces=get('i4',3)
        assert faces==137100 and count==70989
        ids=get('i4',count)
        unique,pick=np.unique(ids,return_index=True)
        np.testing.assert_array_equal(unique,np.arange(N))
        def weld(v):
            w=v[pick]
            np.testing.assert_array_equal(w[ids],v)
            return w
        x=weld(get('f4',count,3))[:,AXES]
        inf=weld(get('u2',count,k,2))
        np.testing.assert_array_equal(inf[:,:,1].sum(1),np.full(N,65535))
        # The file ends with one pair of bind matrices per bone and per shape.
        remainder=path.stat().st_size-f.tell()-(2*count*12 if shared else 0)
        joints, extra=divmod(remainder, (3 if shared else 1)*2*16*4)
        assert extra==0 and joints in (104,163) and inf[:,:,0].max()<joints
        poses=[bind()]
        coords=[x]
        if shared:
            for _ in range(2):
                delta=weld(get('f4',count,3))[:,AXES]
                coords.append(x+delta)
                poses.append(bind())
        assert not f.read(1)
    return coords,poses,dict(indices=inf[:,:,0].astype('i'),weights=inf[:,:,1]/65535.),pick


def compose(bind,parents):
    local,inverse=bind
    world=local.copy()
    for i,parent in enumerate(parents[1:],1):
        world[i]=world[parent]@local[i]
    np.testing.assert_allclose((world@inverse),np.broadcast_to(np.eye(4),world.shape),atol=5e-5,rtol=0)
    return world,inverse


def drive(motion,parents,binding):
    # Same cumulative rotation, root travel and timing. Carry the rotation pivot
    # of each branch with its own reference skeleton. No IK, floor snap or scaling.
    rest,inverse=binding
    r=motion[:,:,:3,:3]
    h=rest[:,:3,3]
    pos=np.empty((len(r),len(parents),3))
    # Rest-world to posed-world affine transform. SF7 yaw also rotates the root pivot.
    pos[:,0]=r[:,0]@h[0]+motion[:,0,:,3]
    for i,parent in enumerate(parents[1:],1):
        pos[:,i]=pos[:,parent]+r[:,parent]@(h[i]-h[parent])
    pose=np.empty((len(r),len(parents),3,4))
    pose[:,:,:,:3]=r@rest[None,:,:3,:3]
    pose[:,:,:,3]=pos
    return pose@inverse,pos


def column(m):
    return m.transpose(0,2,1).reshape(-1,3)


def replay(src,run,b):
    index=ORDER.index(b)
    folder=src/b
    dense=dict(np.load(folder/'dense.npz'))
    rig=dict(np.load(folder/'bind_cm.npz'))
    labels=rig['labels']
    parents=rig['parents']
    shape,bind,weights,pick=read_mesh(run/f'mesh{index}.bin')
    morph,mbind,common,_=read_mesh(run/'shared.bin',True)
    coords=[shape[0],morph[index],morph[index]]
    bindings=[compose(x,parents) for x in (bind[0],mbind[0],mbind[index])]
    skin=[skin_matrix(dict(vertices_cm=x,labels=labels,**w)) for x,w in zip(coords,(weights,common,common))]
    native=np.memmap(run/f'mesh{index}.bin.native',dtype='f4',mode='r',shape=(len(CLIPS),70989,3))
    exact=skin_matrix(dict(labels=labels,**dense))
    anchor=labels[dense['indices'][np.arange(N),dense['weights'].argmax(1)]]
    feet=[np.flatnonzero((np.char.startswith(anchor,'foot.')|np.char.startswith(anchor,'toe')) &
                        np.char.endswith(anchor,'.'+s)) for s in 'LR']
    ankle=[labels.tolist().index('foot.'+s) for s in 'LR']
    floor=[dense['vertices_cm'][f,2].min() for f in feet]
    heads=rig['heads']
    cache={}
    results=[]
    checks=[]
    bindings_err=[]
    for key,binding,points in zip(METHODS,bindings,coords):
        offset=np.linalg.norm(binding[0][:,:3,3]-heads,axis=1)*10
        bindings_err.append(dict(body=b,method=key,rest_surface_max_mm=np.linalg.norm(points-dense['vertices_cm'],axis=1).max()*10,
             rest_joint_max_mm=offset.max(),joint=labels[offset.argmax()],
             root_mm=offset[0],left_wrist_mm=offset[labels.tolist().index('wrist.L')],left_ankle_mm=offset[ankle[0]]))
    for ci,clip in enumerate(CLIPS):
        start=time.monotonic()
        track=np.load(folder/f'{clip}.npz')
        motion=track['transform_cm']
        peak=int(track['peak'])
        poses=[drive(motion,parents,x) for x in bindings]
        true_heads=motion[:,:,:,:3]@heads[None,:,:,None]
        true_heads=true_heads[...,0]+motion[:,:,:,3]
        observed=native[ci,pick][:,AXES]
        native_delta=np.linalg.norm(observed-skin[0]@column(motion[peak]),axis=1)*10
        assert native_delta.max()<.005, (b,clip,native_delta.max())
        checks.append(dict(body=b,clip=clip,peak=peak,max_native_difference_mm=native_delta.max()))
        for i,t in enumerate(motion):
            key=t.tobytes()
            if key not in cache or i==peak:
                ref=exact@column(t)
                xyz=[s@column(p[0][i]) for s,p in zip(skin,poses)]
                if i==peak:
                    np.savez(run/f'{b}_{clip}.npz',ref=ref,**dict(zip(METHODS,xyz)))
                on_floor=[abs(true_heads[i,a,2]-heads[a,2])<1e-5 for a in ankle]
                records=[]
                for mode,pts,(_,h) in zip(METHODS,xyz,poses):
                    diff=np.linalg.norm(pts-ref,axis=1)*10
                    joint=np.linalg.norm(h[i]-true_heads[i],axis=1)*10
                    rel=np.linalg.norm(pts-xyz[0],axis=1)*10
                    sole=np.array([pts[f,2].min() for f in feet])
                    refsole=np.array([ref[f,2].min() for f in feet])
                    stance=(sole-refsole)[on_floor]*10
                    gap=(sole-floor)[on_floor]*10
                    slide=[np.linalg.norm(h[i,a,:2]-true_heads[i,a,:2])*10
                           for a,down in zip(ankle,on_floor) if down]
                    records.append(dict(method=mode,max_vertex_mm=diff.max(),
                        rms_vertex_mm=np.sqrt(np.mean(diff**2)),max_individual_delta_mm=rel.max(),
                        max_joint_mm=joint.max(),joint=labels[joint.argmax()],
                        stance_feet=sum(on_floor),min_gap_mm=gap.min() if len(gap) else None,
                        max_gap_mm=gap.max() if len(gap) else None,
                        max_sole_error_mm=np.abs(stance).max() if len(stance) else None,
                        max_xy_ankle_error_mm=max(slide,default=None)))
                cache[key]=records
            for r in cache[key]:
                results.append(dict(body=b,clip=clip,frame=i,**r))
        print(b,clip,len(cache),round(time.monotonic()-start,2),flush=True)
    for name,rows in [('frames',results),('native',checks),('bind',bindings_err)]:
        table(run/f'{name}_{b}.csv',rows)


if __name__=='__main__':
    replay(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
