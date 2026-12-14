"""Spread elbow flexion over the adjacent skin using two existing Anny bones."""
from pathlib import Path
import sys
import numpy as np

out=Path(sys.argv[1])
rig=np.load(out/'rig.npz')
top=np.load(Path((out/'input.txt').read_text().strip())/'topology.npz')
names=list(top['labels'])
joints=[names.index(b+'.L') for b in ('upperarm01','upperarm02','lowerarm01','lowerarm02','wrist')]
shoulder,_,elbow,_,wrist=rig['heads'][joints]
unit=lambda v:v/np.linalg.norm(v)
u,v=unit(elbow-shoulder),unit(wrist-elbow)
tangent=unit(u+v)
inside=unit(v-u)
with (out/'whole.bin').open('rb') as f:
    n,m=np.fromfile(f,'<i4',2)
    body=np.fromfile(f,'<f4',4*n).reshape(n,4)
    faces=np.fromfile(f,'<i4',3*m).reshape(m,3)
with (out/'rig.bin').open('r+b') as f:
    bones,k,steps=np.fromfile(f,'<i4',3)
    skin=np.fromfile(f,'<f4',n*k*2).reshape(n,k,2)
    delta=body[:,:3]-elbow
    radius=np.linalg.norm(delta,axis=1)
    mask=radius<12.
    old=skin[mask]
    assert np.isin(old[:,:,0][old[:,:,1]>0],joints[:4]).all()
    lower=np.sum(old[:,:,1]*(old[:,:,0]>=joints[2]),axis=1)
    def smooth(x):
        a=np.clip(x,0,1)
        return a*a*(3.-2.*a)
    # Greater blending length at the compression side of the joint.
    half=5.+3.*smooth((delta[mask]@inside+2.)/4.)
    new=smooth(.5+.5*(delta[mask]@tangent)/half)
    w=lower+(new-lower)*smooth((12.-radius[mask])/4.)
    skin[mask]=0
    skin[mask,0,0]=joints[1]
    skin[mask,1,0]=joints[2]
    skin[mask,0,1]=1-w
    skin[mask,1,1]=w
    assert np.all(body[mask,3]>0)
    np.testing.assert_allclose(skin[:,:,1].sum(1),1,atol=1.e-5)
    f.seek(12)
    skin.tofile(f)
print('elbow',mask.sum(),'vertices, median change',round(float(np.median(abs(w-lower))),4))

if sys.argv[2] not in ('sleeve','shirt'):
    sys.exit(0)

# Measure the actual surface along a bent centre line, with a smooth change
# of the cutting plane near the elbow. The endpoint rings stay free.
cols=32
shirt=sys.argv[2]=='shirt'
stations=np.arange(-13. if shirt else -21.,20.)
axis=unit(np.cross(u,v))
phase=np.arange(cols)*2*np.pi/cols
centres=elbow+np.minimum(0,stations[:,None])*u+np.maximum(0,stations[:,None])*v
near=faces[(np.linalg.norm(body[faces,:3]-elbow,axis=2).min(1)<25)]
a,b,c=body[near,:3].astype(float).transpose(1,0,2)
e1,e2=b-a,c-a
rays=[]
radii=[]
for s,centre in zip(stations,centres):
    t=smooth((s+9)/18)
    normal=unit(np.cross(axis,(1-t)*u+t*v))
    ray=np.outer(np.cos(phase),normal)+np.outer(np.sin(phase),axis)
    p=np.cross(ray[:,None],e2)
    det=(p*e1).sum(-1)
    q=np.cross(centre-a,e1)
    with np.errstate(divide='ignore',invalid='ignore'):
        i=((centre-a)*p).sum(-1)/det
        j=(q*ray[:,None]).sum(-1)/det
        d=(e2*q).sum(-1)/det
    radius=np.where((i>=0)&(j>=0)&(i+j<=1)&(d>0),d,np.inf).min(1)
    assert np.all((radius>1)&(radius<8)),(s,radius)
    rays.append(ray)
    radii.append(radius)
rays,radii=map(np.asarray,(rays,radii))
def tube(radius):
    return centres[:,None]+radius[...,None]*rays
if shirt:
    np.save(out/'arm-placement.npy',tube(radii+.55))
    sys.exit(0)
def circumference(points):
    return np.linalg.norm(points-np.roll(points,1,axis=1),axis=2).sum(1)
length=circumference(tube(radii))
# Relaxed tubular pattern: smooth out local contour noise along the arm.
kernel=np.exp(-.5*((stations[:,None]-stations)/2.)**2)
size=(kernel@length)/kernel.sum(1)*.94
start=tube(radii+.55)
tight=tube(size[:,None]/(2*cols*np.sin(np.pi/cols)))
# A shaped pattern shortens the fabric on the inside of the elbow. Change only
# the relaxed geometry; the body and initial placement stay identical.
prebend=float(sys.argv[3]) if len(sys.argv)>3 else 0.
if not 0<=prebend<=45: raise ValueError('Unsupported pattern angle')
takeup=float(sys.argv[4]) if len(sys.argv)>4 else 0.
if not 0<=takeup<=25: raise ValueError('Unsupported elbow shortening')
shape=sys.argv[5] if len(sys.argv)>5 else 'arc'
if shape=='adaptive' and not takeup: raise ValueError('Specify shortening for the initial fit')
if takeup and shape in ('arc','adaptive'):
    # Integrate a continuous tangent along the rest pattern. Shorten only
    # around the joint, without changing the cross sections or initial fit.
    mids=(stations[:-1]+stations[1:])/2
    angle=(np.arccos(u@v)+np.deg2rad(prebend))*smooth((mids+9)/18)
    normal=np.cross(axis,u)
    arc=1-takeup*.01*np.cos(np.pi*np.clip(mids/10,-1,1)/2)**2
    segments=arc[:,None]*(np.outer(np.cos(angle),u)+np.outer(np.sin(angle),normal))
    path=centres[0]+np.vstack((np.zeros(3),np.cumsum(segments,axis=0)))
    for row,s in enumerate(stations):
        a=(np.arccos(u@v)+np.deg2rad(prebend))*smooth((s+9)/18)
        direction=normal*np.cos(a)-u*np.sin(a)
        ring=np.outer(np.cos(phase),direction)+np.outer(np.sin(phase),axis)
        tight[row]=path[row]+ring*size[row]/(2*cols*np.sin(np.pi/cols))
    np.testing.assert_allclose(circumference(tight),size)
    print('curved pattern, centreline reduction mm',10*(1-arc).sum())
if shape=='adaptive':
    relaxed=tight.copy()
    takeup=0
    prebend=32.
if shape=='adaptive' or (prebend and (not takeup or shape=='corner')):
    def turn(a,t):
        return a*np.cos(t)+np.cross(axis,a)*np.sin(t)
    end=turn(v,np.deg2rad(prebend))
    for row,s in enumerate(stations):
        mix=smooth((s+9)/18)
        direction=unit(np.cross(axis,(1-mix)*u+mix*end))
        normal=np.outer(np.cos(phase),direction)+np.outer(np.sin(phase),axis)
        # Retain the short inside of the original bend, reducing excess
        # along the outside by shortening the centreline near the joint.
        fraction=np.clip(s/10,-1,1)
        offset=takeup*.05*(fraction+np.sin(np.pi*fraction)/np.pi)
        centre=elbow+(s-offset)*(u if s<0 else end)
        tight[row]=centre+normal*size[row]/(2*cols*np.sin(np.pi/cols))
    np.testing.assert_allclose(circumference(tight),size)
if shape=='adaptive':
    # A pose corrective on the pattern only. Derive the angle from relative
    # bone rotations so bending or twisting the torso never triggers it.
    pose=rig['pose']
    relative=pose[:,joints[1],:3,:3].transpose(0,2,1)@pose[:,joints[2],:3,:3]
    degrees=np.rad2deg(np.arccos(np.clip((np.trace(relative,axis1=1,axis2=2)-1)/2,-1,1)))
    blend=smooth((degrees-5)/28)
    with (out/'fold.bin').open('wb') as f:
        blend.astype('<f4').tofile(f)
        (tight-relaxed).astype('<f4').tofile(f)
    tight=relaxed
print('additional pattern flexion',sys.argv[3] if len(sys.argv)>3 else 0,shape)
print('sleeve, shoulder to wrist, relaxed mm',np.round(size[::5]*10,1))
# The old fixed-hand boundary crosses the distal hem of a full-length sleeve.
# Retain the hand as an anchor beyond the wrist.
arm_weight=np.sum(skin[:,:,1]*np.isin(skin[:,:,0],joints[:4]),axis=1)
body[arm_weight>.25,3]=1
with (out/'whole.bin').open('r+b') as f:
    f.seek(8)
    body.tofile(f)
with (out/'rig.bin').open('r+b') as f:
    f.seek(12+8*n*k+320*24)
    f.seek(160*24,1)
    tail=f.read()
    f.seek(12+8*n*k+320*24)
    np.concatenate((start,tight),axis=2).astype('<f4').tofile(f)
    f.write(tail)
print('sleeve dynamic vertices',int(body[:,3].sum()))
