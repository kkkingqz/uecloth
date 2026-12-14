"""Build Anny LBS motion and three fitted bands in the whole-skin waist frame."""
import runpy, sys
from pathlib import Path
import numpy as np

angle=float(sys.argv.pop()) if len(sys.argv)==4 else 65.
if not 0<=angle<=90: raise ValueError('Expected an elbow angle between 0 and 90 degrees')
base=runpy.run_path(str(Path(__file__).with_name('skin-whole.py')))
src,out=map(Path,sys.argv[1:])
data,top,keep=base['body'],base['top'],base['keep']
# Keep the hand kinematic but allow the complete forearm below the cuff to respond.
pos=base['pos']
mobile=base['dynamic']|((pos[:,1]>35)&(pos[:,1]<46)&(pos[:,2]>-2)&(pos[:,2]<16))
with (out/'whole.bin').open('r+b') as f:
    f.seek(8)
    np.column_stack([pos,mobile]).astype('<f4').tofile(f)
print('motion dynamic vertices',mobile.sum())
names=list(top['labels'])
parents=top['parents']
to_local=np.array([[0,1,0],[-1,0,0],[0,0,1.]])
origin=np.array([0,-5.4,float(data['waist_z'])])
heads=(data['bone_heads_cm']-origin)@to_local
index=names.index
# Each peak is held for 30 frames, with a smooth transition in either direction.
t=np.arange(721)
def pulse(center):
    return .5+.5*np.cos(np.pi*np.clip((abs(t-center)-15)/60,0,1))
bend,twist,flex=map(pulse,(180,360,540))
X,Y,Z=np.eye(3)
upper,elbow,wrist=(heads[index(n+'.L')] for n in ('upperarm01','lowerarm01','wrist'))
axis=np.cross(elbow-upper,wrist-elbow)
axis/=np.linalg.norm(axis)
u,v=elbow-upper,wrist-elbow
rest_angle=np.rad2deg(np.arccos((u@v)/(np.linalg.norm(u)*np.linalg.norm(v))))
print('elbow flexion degrees, rest and additional',round(rest_angle,2),angle)
rotations={f'spine0{5-i}':[(Y,bend*a),(Z,twist*b)] for i,(a,b) in enumerate(
    [(6,3),(8,6),(7,9),(5,8),(2,4)])}
rotations.update({'lowerarm01.L':[(axis,angle*flex)],'upperleg01.L':[(Y,-32*flex)],
                  'lowerleg01.L':[(Y,58*flex)]})
if (out/'pattern.json').exists():
    # Raise the arms symmetrically after returning from elbow flexion.
    lift=.5+.5*np.cos(np.pi*np.clip((abs(t-675)-5)/40,0,1))
    rotations['upperarm01.L']=[(X,35*lift)]
    rotations['upperarm01.R']=[(X,-35*lift)]
def rotate(axis,degrees,p):
    x,y,z=axis
    k=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    a=np.deg2rad(degrees)[:,None,None]
    r=np.eye(3)+np.sin(a)*k+(1-np.cos(a))*(k@k)
    m=np.tile(np.eye(4),(len(t),1,1))
    m[:,:3,:3]=r
    m[:,:3,3]=p-r@p
    return m
pose=np.tile(np.eye(4),(len(t),len(names),1,1))
for j,name in enumerate(names):
    if parents[j]>=0:
        assert parents[j]<j
        pose[:,j]=pose[:,parents[j]]
    for axis,angle in rotations.get(name,[]):
        pose[:,j]=pose[:,j]@rotate(axis,angle,heads[j])
assert np.allclose(pose[::180][[0,-1]],np.eye(4))
with (out/'Anny.zones').open('rb') as f:
    zones=[np.fromfile(f,'<f4',3*(13*c+4)).reshape(-1,3) for c in (32,32,32,64,64)]
# Transform from mirrored UE coordinates to right-handed solver coordinates.
ue_center=zones[3][0]
ue_axes=zones[3][1:4]
rings=[]
for z,cols,size in [(3,64,64.5),(1,32,16.9),(2,32,43.6)]:
    zone=zones[z]
    local=zone[4:].reshape(13,cols,3)[4:9].copy()
    local[:,:,:2]*=1+.45/np.linalg.norm(local[:,:,:2],axis=2,keepdims=True)
    unit=local.copy()
    unit[:,:,:2]*=size/(2*cols*np.sin(np.pi/cols))/np.linalg.norm(local[:,:,:2],axis=2,keepdims=True)
    def place(a):
        return (zone[0]-ue_center+a.reshape(-1,3)@zone[1:4])@ue_axes.T
    rings.append(np.column_stack([place(local),place(unit)]))
np.testing.assert_allclose(rings[0][:,:3],base['band'],atol=1e-5)
with (out/'rig.bin').open('wb') as f:
    ids=top['indices'][keep]
    weights=top['weights'][keep]
    ids=np.where(weights>0,ids,0)
    np.testing.assert_allclose(weights.sum(1),1,atol=1e-5)
    np.array([len(names),ids.shape[1],len(t)],'<i4').tofile(f)
    np.stack([ids,weights],axis=2).astype('<f4').tofile(f)
    np.vstack(rings).astype('<f4').tofile(f)
    pose.transpose(0,1,3,2).astype('<f4').tofile(f)
np.savez(out/'rig.npz',keep=keep,pose=pose,center=ue_center,axes=ue_axes,heads=heads)
