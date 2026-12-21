"""Procedural V06.4 inputs. All poses are authored once on the S skeleton."""
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Retarget'))
from prepare_tracks import align, direction, rotate, table, AXES


def ease(u):
    x=np.clip(u,0.,1.)
    return x*x*(3-2*x)


def sequence():
    # Rig controls: arm L/R, trunk bend/twist, squat, progress. No garment channels.
    keys=[('rest',18,[0]*5),('half',42,[56,56,0,0,0]),('half_hold',18,[56,56,0,0,0]),
          ('left',40,[108,0,0,0,0]),('right',50,[0,108,0,0,0]),
          ('diagonal',45,[10,34,34,-32,0]),('cross',36,[34,10,34,32,0]),
          ('recover',45,[0]*5)]
    prev=np.zeros(5)
    controls=[]
    parts=[]
    def add(key,x,reset=False):
        parts.append(dict(key=key,frame=len(controls),frames=len(x),reset=int(reset)))
        controls.extend(x)
    for name,n,end in keys:
        end=np.array(end)
        u=ease(np.arange(1,n+1)/n)
        add(name,prev+(end-prev)*u[:,None],name=='rest')
        prev=end
    for kind,n,wait in [('slow',54,15),('regular',36,6),('quick',18,0)]:
        for suffix,k in [('down',n),('bottom',wait),('up',n),('settle',36)]:
            if not k:
                continue
            u=ease(np.arange(1,k+1)/k)
            x=np.zeros((k,5))
            x[:,4]=dict(down=u,bottom=1,up=1-u,settle=0)[suffix]
            add(kind+'_'+suffix,x)
    begin=len(controls)
    add('load',np.zeros((24,5)))
    for i in range(6):
        add('stride'+str(i+1),np.zeros((36,5)))
    add('brake',np.zeros((24,5)))
    add('still',np.zeros((60,5)))
    # A jump in world space during the return from a second rapid squat.
    r=np.zeros((30,5))
    r[:,4]=ease(np.arange(1,31)/18)*ease(np.arange(35,5,-1)/18)
    add('before_cut',r)
    cut=len(controls)
    add('relocate',np.zeros((61,5)),True)
    return np.array(controls),parts,begin,cut


def animate(rig):
    x,parts,start,cut=sequence()
    left,right,bend,twist,squat=x.T
    h=rig['heads']
    ids=list(rig['labels'])
    root=np.zeros((len(x),3))
    height=h[2,2]-h[6,2]
    root[:,1]=.32*height*squat
    root[:,2]=-.36*height*squat
    t=np.arange(len(x))-start-23
    # 6 swings (first step and feet-together finish). Position of the stance
    # ankle stays fixed. Root accelerates and brakes over the first/last steps.
    phase=np.clip(t/36,0,6)
    path=np.where(phase<1,.5*phase**2,np.where(phase>5,5-.5*(6-phase)**2,phase-.5))
    root[:,1]-=30*path
    root[:,0]=-2.3*np.sin(np.pi*phase)
    load=ease((t+24)/24)*ease((240-t)/24)
    root[:,2]-=load*(5.2-1.8*np.sin(np.pi*phase)**2)
    root[cut:,0]+=300
    offsets={}
    for k in ids:
        if k.startswith('spine'):
            offsets[k]=rotate('x',(bend+32*squat)/5)@rotate('z',twist/5)
    support=[]
    for sign,side,lift in ((1,'.L',left),(-1,'.R',right)):
        y=np.zeros(len(x))
        z=np.zeros(len(x))
        for j in range(0 if sign==1 else 1,6,2):
            u=np.clip((phase-j-.08)/.84,0,1)
            y+=(30 if j in (0,5) else 60)*ease(u)
            z+=6*np.sin(np.pi*u)**2
        y[cut:]=150
        support.append(z<1e-8)
        swing=18*(y-30*path)/15
        offsets['clavicle'+side]=rotate('y',-sign*.24*lift)
        offsets['upperarm01'+side]=rotate('y',-sign*.76*lift)@rotate('x',swing)
        hip,knee,ankle=[ids.index(k+side) for k in ('upperleg01','lowerleg01','foot')]
        a=h[hip]+root
        c=h[ankle]+np.column_stack([300*(np.arange(len(x))>=cut),-y,z])
        up,lo=h[knee]-h[hip],h[ankle]-h[knee]
        d=np.linalg.norm(c-a,axis=1)
        side_len=(up@up-lo@lo+d*d)/(2*d)
        assert np.all(side_len**2<up@up)
        axis=direction(c-a)
        rest=h[ankle]-h[hip]
        pole=up-rest*(up@rest)/(rest@rest)
        normal=direction(pole-axis*(axis@pole)[:,None])
        b=a+axis*side_len[:,None]+normal*np.sqrt(up@up-side_len**2)[:,None]
        thigh=align(up,b-a)
        shin=align(lo,c-b)
        offsets[ids[hip]]=thigh
        offsets[ids[knee]]=thigh.swapaxes(1,2)@shin
        offsets[ids[ankle]]=shin.swapaxes(1,2)
    local=np.tile(np.eye(3),(len(x),len(ids),1,1))
    for k,r in offsets.items():
        local[:,ids.index(k)]=r
    # A planted ankle and a swing with an explicit clearance both have world targets.
    return local,root,np.array(support).T,parts


def source(src,previous,out):
    import shutil
    rig=dict(np.load(src/'S/bind_cm.npz'))
    assert list(rig['labels'])==(previous/'input/bones.txt').read_text().splitlines()
    local,root,stance,parts=animate(rig)
    dst=out/'input'
    shutil.copytree(previous/'input',dst,ignore=shutil.ignore_patterns('motion.bin'))
    q=Rotation.from_matrix(local[:,:,AXES,:][:,:,:,AXES].reshape(-1,3,3)).as_quat()
    n=len(root)
    record=np.column_stack([np.zeros(n),root[:,AXES],np.ones((n,2)),q.reshape(n,-1)]).astype('<f4')
    for p in parts:
        record.view('<i4')[p['frame']+p['frames']//2,0]=1
    assert np.isfinite(record).all()
    with (dst/'motion.bin').open('xb') as f:
        np.array([602,len(rig['labels']),n,60],'<i4').tofile(f)
        for parent,head in zip(rig['parents'],rig['heads'],strict=True):
            np.array(parent,'<i4').tofile(f)
            head[AXES].astype('<f4').tofile(f)
        record.tofile(f)
    table(out/'segments.csv',parts)
    np.save(out/'stance.npy',stance)
    print(len(parts),n,'frames, first double support after walk',parts[-3])


if __name__=='__main__':
    source(*map(Path,sys.argv[1:]))
