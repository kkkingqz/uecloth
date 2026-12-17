"""Use existing UE P1.1 fixture unchanged. Each replay uses one 2 x 9 table."""
import sys
from pathlib import Path
import numpy as np
from model import Model
from common import tracks

FRAMES={'walk':[35,38,40,45,65,68,70,75],'turn':[33,42,51,90],'elbow':[33,42,51,90]}


def controls(m,name,poses,compact):
    bone={'turn':'spine01','walk':'upperarm01.L','elbow':'lowerarm01.L'}[name]
    rot=poses[:,m.labels.index(bone),:,:3]
    if name=='walk':
        angle=np.arctan2(rot[:,2,1],rot[:,1,1])
    else:
        angle=np.arccos(np.clip((np.trace(rot,axis1=1,axis2=2)-1)/2,-1.,1.))
    peaks=np.abs(angle[FRAMES[name][-4:]])
    assert (np.diff(peaks)>0).all() and np.abs(angle).max() < peaks[-1]+1e-7
    column=np.interp(abs(angle),[0,*peaks],np.arange(5))
    if compact:
        column=np.minimum(4,4*abs(angle)/peaks[-1])
    column*=np.sign(angle)*(-1 if name=='elbow' else 1)
    return np.stack((np.full(len(poses),int(name!='walk')), .5+column/8),1)


def combined(poses,turn):
    # The P0 turn about each spine joint is applied in root space.
    ids=np.arange(len(poses))
    if len(poses)==241:
        ids=np.r_[ids[:90],np.full(60,90),ids[90:181]]
    yaw=turn[ids]
    root=poses[:,0,:,3]
    motion=np.empty_like(poses)
    motion[:,:,:,:3]=yaw[:,:,:,:3] @ poses[:,:,:,:3]
    motion[:,:,:,3]=np.einsum('tnij,tnj->tni',yaw[:,:,:,:3],poses[:,:,:,3]-root[:,None])+yaw[:,:,:,3]+root[:,None]
    return motion,ids


def sequence(m,label):
    if label in ('joint','center'):
        clips={name:v for name,v,_ in tracks(m.folder,1)}
        motion,idx=combined(clips['walk'],clips['turn'])
        u=controls(m,'walk',clips['walk'],True)
        u[:,0]=2*controls(m,'turn',clips['turn'],True)[idx,1]-1
        yield 'turn_walk',motion,u
        return
    for name,motion,params in tracks(m.folder,1):
        if (name in FRAMES)!=(label in ('extra','local','compact')):
            continue
        if name in FRAMES:
            params=controls(m,name,motion,label=='compact')
        yield name,motion,params


def sample(offsets,u):
    b,t=u
    i=min(7,int(8*t))
    d=8*t-i
    A,B=((1-d)*offsets[:,:,i]+d*offsets[:,:,i+1]).transpose(1,0,2)
    return (1-b)*A+b*B


def pack(p,a,o,z,k,label):
    m=Model(p,a,k)
    folder=z/label/k
    folder.mkdir(parents=True,exist_ok=True)
    src=o/'turn'/k
    ref=np.load(src/'offsets.npy')
    if label=='compact':
        # Four extrema plus a shared neutral. Intermediate entries are linear
        # duplicates to preserve the P1.1 reader without a new UE format.
        delta=np.load(z/'local'/k/'offsets.npy')
        for i in (1,2,3):
            delta[:,:,4-i]=delta[:,:,0]*(i/4)
            delta[:,:,4+i]=delta[:,:,8]*(i/4)
        np.save(folder/'offsets.npy',delta)
    if label=='filtered':
        # Filter only the change relative to P1.1 in the local surface frame.
        d=np.load(z/'weave'/k/'offsets.npy')-ref
        v=np.pad(d,((0,0),(0,0),(1,1),(0,0)),mode='edge')
        delta=ref+.2*(v[:,:,:-2]+2*d+v[:,:,2:])
        delta[:,:,0]=ref[:,:,0]
        np.save(folder/'offsets.npy',delta)
    if label=='mix':
        fresh=np.load(z/'fixed'/k/'offsets.npy')
        np.save(folder/'offsets.npy',.35*ref+.65*fresh)
    delta=np.load(folder/'offsets.npy')
    buf=bytearray((src/'input.bin').read_bytes())
    header=np.frombuffer(buf,'<i4',7)
    assert header[0]==0x33505254 and header[-1]==1207
    start=len(buf)-1207*(2+12*int(header[5]))*4-ref.size*4
    assert np.array_equal(np.frombuffer(buf,'<f4',ref.size,start),ref.astype('f').ravel())
    if label=='smooth':
        np.frombuffer(buf,'<f4',m.rest.size,28)[:]=np.load(z/f'{k}_smooth.npy').ravel()
    data=np.concatenate([np.column_stack([params,motion.reshape(len(motion),-1)])
                         for _,motion,params in sequence(m,label)])
    header[-1]=len(data)
    with (folder/'input.bin').open('wb') as f:
        f.write(buf[:start])
        delta.astype('<f4').tofile(f)
        data.astype('<f4').tofile(f)


if __name__=='__main__':
    for k in 'BST':
        pack(*map(Path,sys.argv[1:5]),k,sys.argv[5])
