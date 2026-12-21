"""V06.2: inputs use only guided V06.1, target-specific rest geometry and the V01 joint maps."""
from pathlib import Path
import csv
import sys
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Reserve'))
from motion import knee_weights, elbow_weights, read_body_mesh, compose, skin_matrix, column, table
from compare import AXES

N=2112
JOINTS=('knee.L','knee.R','elbow.L','elbow.R')
KEYS=np.arange(4)*30.
SWEEP=np.arange(0,121,5.)
TWIST=np.array([15.,45.,75.])
COUNT=N+len(SWEEP)+2*len(TWIST)


def load(src,body):
    root=src/'check'/body
    vertices,bind,w,_=read_body_mesh(src/'check',body)
    labels=np.array((src/'input/bones.txt').read_text().splitlines())
    parent=np.fromfile(src/'input/input.bin','<i4',len(labels))
    h=compose(bind,parent)[0][:,:3,3]
    p=vertices.astype(float)
    rig=dict(labels=labels,bone_heads_cm=h)
    skin=skin_matrix(dict(vertices_cm=p,labels=labels,**w))
    m=np.memmap(root/'mesh.bin.motion',dtype='<f4',mode='r',shape=(N,4,len(labels),4,4))
    # Matrices, including translations, stay in the precision of the V02 input.
    m=m[:,3].swapaxes(-1,-2)[:,:,AXES,:][:,:,:,AXES+[3]].astype(float)
    terms=list(knee_weights(p*10,rig))
    terms.extend((v,a,b,t,mix*.94) for v,a,b,t,mix in elbow_weights(p*10,rig))
    ids=np.concatenate([t[0] for t in terms])
    assert len(np.unique(ids))==len(ids)
    return m,h,skin,p,parent,terms


def read_tracks(src):
    with (src/'tracks.csv').open() as stream:
        return {r['clip']:slice(int(r['offset']),int(r['offset'])+int(r['frames']))
                for r in csv.DictReader(stream)}


def relative(m,a,b):
    return m[:,a,:,:3].swapaxes(-1,-2)@m[:,b,:,:3]


def bank(m,h,terms,j,tracks):
    _,a,b,_,_=terms[j]
    r=relative(m,a,b)
    if j==3: # No right elbow bend in the source; mirror the left axis.
        _,la,lb,_,_=terms[2]
        mirror=np.diag([-1,1,1])
        example=mirror@relative(m,la,lb)@mirror
    else:
        example=r
    key='sit' if j<2 else 'elbow'
    axis=Rotation.from_matrix(example[tracks[key].start+90]).as_rotvec()
    axis/=np.linalg.norm(axis)
    twist=h[b+2]-h[b]
    twist/=np.linalg.norm(twist)
    def rotation(degrees,vector=axis):
        return Rotation.from_rotvec(np.deg2rad(degrees)[:,None]*vector).as_matrix()
    probes=[rotation(SWEEP)]
    for angle in (-20.,20.):
        probes.append(rotation(TWIST)@rotation(np.array([angle]),twist))
    return rotation(KEYS),np.concatenate([r,*probes])


def quaternion(r):
    # Swap anatomical X/Y in the rotation matrix before converting to UE XYZW.
    return Rotation.from_matrix(r[:,AXES,:][:,:,AXES]).as_quat()


def expanded(keys,h,b):
    axis=h[b+2]-h[b]
    axis/=np.linalg.norm(axis)
    side=Rotation.from_rotvec(np.deg2rad([-30.,30.])[:,None]*axis).as_matrix()
    return np.vstack((keys,keys@side[0],keys@side[1]))


def prepare(src,out,wide=False):
    names=(src/'input/profiles.txt').read_text().splitlines()
    tracks=read_tracks(src)
    assert len(names) in (3,9) and max(t.stop for t in tracks.values())==N
    out.mkdir()
    with (out/'rotations.bin').open('xb') as f:
        np.array([len(names)*len(JOINTS),COUNT],'<i4').tofile(f)
        for body in names:
            m,h,_,_,_,terms=load(src,body)
            for j in range(len(JOINTS)):
                keys,rot=bank(m,h,terms,j,tracks)
                if wide:
                    keys=expanded(keys,h,terms[j][2])
                quaternion(keys).astype('<f4').tofile(f)
                q=quaternion(rot)
                angle=np.degrees(2*np.arccos(np.clip(abs(q[:,3]),0,1)))
                np.c_[q,angle].astype('<f4').tofile(f)
            print(body,[len(t[0]) for t in terms],flush=True)


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:3]),wide='--twist' in sys.argv[3:])
