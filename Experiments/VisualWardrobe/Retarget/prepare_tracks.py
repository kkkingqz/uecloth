"""Write one 60 Hz source skeleton stream for the V01 editor, in cm."""
from pathlib import Path
import shutil
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'BodyVariants'))
from compare import CLIPS, AXES, table


def rotate(axis, degrees):
    return Rotation.from_euler(axis, degrees[:,None], degrees=True).as_matrix()


def direction(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)


def align(a,b):
    axis=np.cross(direction(a),direction(b))
    c=np.sum(direction(a)*direction(b),axis=-1)
    return Rotation.from_quat(np.column_stack((axis,1+c))).as_matrix()


def turning(rig):
    """Two independent planted feet, with no reference to a target character."""
    h=rig['heads']
    labels=list(rig['labels'])
    t=np.arange(181)
    def ease(start,end):
        a=np.clip((t-start)/(end-start),0,1)
        return a*a*(3-2*a)
    u=ease(18,154)
    yaw=rotate('z',32*u)
    travel=np.column_stack((8*u,-32*u,-9*(ease(6,37)-ease(130,162))))
    v=np.broadcast_to(yaw[:,None],(len(t),len(h),3,3)).copy()
    offsets={}
    for side,start,sign in (('.R',22,1),('.L',90,-1)):
        hip,knee,ankle=[labels.index(j+side) for j in ('upperleg01','lowerleg01','foot')]
        step=ease(start,start+56)
        a=h[0]+travel+yaw@(h[hip]-h[0])
        end=h[0]+travel[-1]+yaw[-1]@(h[ankle]-h[0])
        c=h[ankle]+step[:,None]*(end-h[ankle])
        c[:,2]+=7*np.sin(np.pi*step)**2
        upper,lower=h[knee]-h[hip],h[ankle]-h[knee]
        d=np.linalg.norm(c-a,axis=1)
        along=(upper@upper-lower@lower+d*d)/(2*d)
        assert np.all(along**2<upper@upper),d.max()
        axis=direction(c-a)
        # Retain the source knee plane as the leg bends.
        leg=h[ankle]-h[hip]
        pole=yaw@(upper-leg*(leg@upper)/(leg@leg))
        normal=direction(pole-axis*np.sum(axis*pole,axis=1)[:,None])
        b=a+along[:,None]*axis+np.sqrt(upper@upper-along**2)[:,None]*normal
        v[:,hip:knee]=(align(yaw@upper,b-a)@yaw)[:,None]
        v[:,knee:ankle]=(align(yaw@lower,c-b)@yaw)[:,None]
        offsets[ankle]=rotate('z',32*step)
        swing=sign*15*np.sin(2*np.pi*u)
        offsets[labels.index('upperarm01'+side)]=yaw@rotate('x',swing)
    p=np.zeros_like(v[...,0])
    p[:,0]=h[0]+travel
    for i,parent in enumerate(rig['parents'][1:],1):
        if i in offsets:
            v[:,i]=offsets[i]
        elif labels[i].startswith(('toe','upperarm02','lowerarm','wrist','finger','metacarpal')):
            v[:,i]=v[:,parent]
        p[:,i]=p[:,parent]+v[:,parent]@(h[i]-h[parent])
    return np.concatenate([v,(p-(v@h[None,:,:,None])[...,0])[...,None]],axis=-1)


def clips(src):
    for name in CLIPS:
        with np.load(src/'S'/(name+'.npz')) as z:
            m=z['transform_cm']
            np.testing.assert_allclose(z['seconds'],np.arange(len(m))/60)
            yield name,m,int(z['peak'])
    yield 'travel',turning(dict(np.load(src/'S/bind_cm.npz'))),90


def create(src,profiles,out):
    dst=out/'input'
    dst.mkdir()
    editor=profiles/'Precision16/Editor'
    controls=profiles/'ControlTrial/Precision16/Editor'
    for name in ('bones.txt','input.bin'):
        assert (editor/name).read_bytes()==(controls/name).read_bytes()
        shutil.copyfile(editor/name,dst/name)
    names=[]
    for root in (controls,editor):
        for name in (root/'profiles.txt').read_text().splitlines():
            (dst/name).mkdir()
            shutil.copyfile(root/name/'body.bin',dst/name/'body.bin')
            names.append(name)
    assert len(set(names))==len(names)==9
    (dst/'profiles.txt').write_text(''.join(x+'\n' for x in names))
    write_tracks(src,out,dst)


def write_tracks(src,out,dst):
    names=(dst/'profiles.txt').read_text().splitlines()
    rig=np.load(src/'S/bind_cm.npz')
    assert list(rig['labels'])==(dst/'bones.txt').read_text().splitlines()
    parents=rig['parents']
    heads=rig['heads']
    index=[]
    total=0
    records=[]
    for name,m,peak in clips(src):
        world=m[:,:,:,:3]
        local=world.copy()
        local[:,1:]=world[:,parents[1:]].swapaxes(-1,-2)@world[:,1:]
        rotation=local[:,:,AXES,:][:,:,:,AXES]
        q=Rotation.from_matrix(rotation.reshape(-1,3,3)).as_quat().reshape(len(m),-1)
        root=world[:,0]@heads[0]+m[:,0,:,3]-heads[0]
        # V01 source motions use flat feet for position targets. A foot rotating
        # rigidly with the entire leg is a free swing, not a world-space target.
        drives=np.ones((len(m),2))
        for side,suffix in enumerate(('.L','.R')):
            ankle=list(rig['labels']).index('foot'+suffix)
            if (np.allclose(world[:,ankle],world[:,ankle-4],atol=1.e-7)
                    and not np.allclose(world[:,ankle,:,2],[0,0,1],atol=1.e-7)):
                drives[:,side]=0.
        frame=np.column_stack((np.zeros(len(m)),root[:,AXES],drives,q)).astype('<f4')
        frame.view('<i4')[peak,0]=1
        assert np.isfinite(frame).all()
        records.append(frame)
        index.append(dict(clip=name,offset=total,frames=len(m),snapshot=peak,left=int(drives[0,0]),right=int(drives[0,1])))
        total+=len(m)
    with (dst/'motion.bin').open('xb') as f:
        np.array([602,len(heads),total,60],'<i4').tofile(f)
        for parent,head in zip(parents,heads):
            np.array(parent,'<i4').tofile(f)
            head[AXES].astype('<f4').tofile(f)
        np.vstack(records).tofile(f)
    table(out/'tracks.csv',index)
    print(names,total,(dst/'motion.bin').stat().st_size)


if __name__=='__main__':
    create(*map(Path,sys.argv[1:]))
