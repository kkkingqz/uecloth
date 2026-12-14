"""Blend anatomical masks in Anny A's rest pose, in the solver waist frame (cm)."""
import sys
from pathlib import Path
import numpy as np

out=Path(sys.argv[1])
src=Path((out/'input.txt').read_text().strip())
rig=np.load(out/'rig.npz')
base=np.load(src/'base.npz')
top=np.load(src/'topology.npz')
keep=rig['keep']
names=list(top['labels'])
with (out/'whole.bin').open('rb') as f:
    n,m=np.fromfile(f,'<i4',2)
    body=np.fromfile(f,'<f4',4*n).reshape(n,4)
    tri=np.fromfile(f,'<i4',3*m).reshape(m,3)
assert n==keep.sum() and len(keep)==13718
regions=Path(__file__).resolve().parents[1]/'Experiments/BodyStiffness/regions.txt'
(out/'regions.txt').write_bytes(regions.read_bytes())
keys=[line.split()[0] for line in regions.read_text().splitlines()]
basis=np.zeros((n,len(keys)))
def smooth(v):
    v=np.clip(v,0,1)
    return v*v*(3-2*v)
def paint(name,mask):
    basis[:]*=1-mask[:,None]
    basis[:,keys.index(name)]+=mask

# Use mirrored bone landmarks for both limbs. Skinning weights distinguish
# the torso from neighboring arms even at the armpit.
xyz=body[:,:3].astype(float)
xyz[:,1]=abs(xyz[:,1])
x,y,z=xyz.T
ids=top['indices'][keep]
def member(prefix):
    return (np.isin(ids,[i for i,b in enumerate(names) if b.startswith(prefix)])*top['weights'][keep]).sum(1).clip(0,1)
def joint(name):
    return rig['heads'][names.index(name+'.L')]
def unit(v):
    return v/np.linalg.norm(v)

chest=float(base['bust_z']-base['waist_z'])
hips=float(base['hips_z']-base['waist_z'])
front=smooth((x+4)/7)
paint('flank',np.ones(n))
paint('abdomen',smooth((x-1)/5))
paint('ribcage',smooth((z-4)/9))
paint('breast',front*smooth((x-4)/6)*smooth((10-abs(z-chest))/5)*smooth((y-1)/4))
paint('sternum',front*np.maximum(smooth((4-y)/3)*smooth((z-6)/7),smooth((z-chest-5)/6)))
paint('back',smooth((-x-2)/6))
paint('spine',smooth((-x-4)/4)*smooth((5-y)/4))
paint('pelvis',smooth((y-8)/5)*smooth((7-abs(z-hips-9))/4))
paint('gluteal',smooth((-x-3)/6)*smooth((hips+11-z)/7))

knee=joint('lowerleg01')
leg=np.maximum(member(('upperleg','lowerleg')),smooth((hips-3-z)/6))
paint('frontthigh',leg)
paint('backthigh',leg*smooth((knee[0]-x+2)/5))
paint('calf',leg*smooth((knee[2]-z+2)/6))
shin=unit(joint('foot')-knee)
anterior=unit([1,0,0]-shin*shin[0])
paint('shin',leg*smooth((knee[2]-z+2)/6)*smooth(((xyz-knee)@anterior-1)/3))
paint('knee',leg*smooth((8-abs(z-knee[2]))/5)*smooth((x-knee[0]+2)/5))

shoulder,elbow,wrist=map(joint,('upperarm01','lowerarm01','wrist'))
u,v=unit(elbow-shoulder),unit(wrist-elbow)
arm=member(('shoulder','upperarm','lowerarm','wrist','finger'))
paint('upperarm',arm)
paint('shoulder',arm*smooth((11-np.linalg.norm(xyz-shoulder,axis=1))/5))
dist=xyz-elbow
outer=unit(u-v*(u@v))
forearm=arm*smooth((dist@unit(u+v)+3)/6)
paint('innerarm',forearm)
paint('outerarm',forearm*smooth((dist@outer+1.5)/3))
paint('elbow',arm*smooth((7-abs(dist@unit(u+v)))/4)*smooth((dist@unit(u-v)+1)/3))

# Smooth along mesh edges only. Keep a partition of unity for any profile.
a,b=tri.ravel(),np.roll(tri,1,axis=1).ravel()
for _ in range(2):
    other=np.zeros_like(basis)
    np.add.at(other,a,basis[b])
    basis=.5*(basis+other/np.bincount(a)[:,None])
np.testing.assert_allclose(basis.sum(1),1)
assert basis.min()>=0
for key,mask in zip(keys,basis.T):
    count=np.sum((mask>.5)&(body[:,3]>0))
    assert count>0,key
    print(key,'dynamic vertices with majority weight',count)
with (out/'regions.bin').open('wb') as f:
    np.array([n,len(keys)],'<i4').tofile(f)
    basis.astype('<f4').tofile(f)

# Only disconnected eye/mouth vertices are animated outside the solver.
rest=(base['vertices_cm'][~keep]-[0,-5.4,float(base['waist_z'])])@np.array([[0,1,0],[-1,0,0],[0,0,1]])
pose=rig['pose']
mat=np.zeros((len(pose),len(rest),3,4))
for i,w in zip(top['indices'][~keep].T,top['weights'][~keep].T):
    mat+=pose[:,i,:3]*w[None,:,None,None]
other=np.einsum('fnij,nj->fni',mat,np.column_stack([rest,np.ones(len(rest))]))
with (out/'display.bin').open('wb') as f:
    rig['center'].astype('<f4').tofile(f)
    rig['axes'].astype('<f4').tofile(f)
    keep.astype('u1').tofile(f)
    ((other-rest)@rig['axes']).astype('<f4').tofile(f)
