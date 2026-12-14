"""Check recorded Chaos contact, compare both runs and prepare a seekable UE replay."""
import subprocess,sys
from pathlib import Path
import numpy as np

out=Path(sys.argv[1]).resolve()
src=Path((out/'input.txt').read_text().strip())
replay=out/'replay'
replay.mkdir(exist_ok=True)
subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=out,check=True)
subprocess.run(['g++','-std=c++17','-O3','-fopenmp',str(Path(__file__).with_name('skin-intersections.cpp')),
                '-o',str(out/'inspect')],check=True)
rig=np.load(out/'rig.npz')
top=np.load(src/'topology.npz')
keep,pose,axes,center=(rig[k] for k in ('keep','pose','axes','center'))
n=int(keep.sum())
with (out/'whole.bin').open('rb') as f:
    count,m=np.fromfile(f,'<i4',2)
    body=np.fromfile(f,'<f4',4*n).reshape(n,4)
    assert count==n
fixed=body[:,3]==0
fabric=(out/'belt.raw').stat().st_size//(721*12)-n
assert fabric in (640,1792)
arm_rows=(fabric-480)//32
def trace(name):
    x=np.fromfile(out/(name+'.raw'),'<f4').reshape(721,n+fabric,3)
    assert np.isfinite(x).all()
    np.testing.assert_allclose(x[0,:n],body[:,:3],atol=.00001)
    with (out/(name+'.csv')).open('w') as f:
        subprocess.run(['./inspect',name+'.raw'],cwd=out,stdout=f,check=True)
    pairs=np.loadtxt(out/(name+'.csv'),delimiter=',')
    assert pairs.shape==(721,7)
    print(name,'frames with crossings (waist, forearm, thigh, three self, between)',(pairs>0).sum(0))
    with (out/(name+'-self.csv')).open('w') as f:
        subprocess.run(['./inspect',name+'.raw','--skin'],cwd=out,stdout=f,check=True)
    hits=np.loadtxt(out/(name+'-self.csv'),delimiter=',',dtype=int).reshape(-1,3)
    initial=set(map(tuple,hits[hits[:,0]==0,1:]))
    extra=[frame for frame,a,b in hits if (a,b) not in initial]
    print(name,'skin pairs in rest',len(initial),'frames with new pairs',len(set(extra)),
          'range',(int(min(extra)),int(max(extra))) if extra else None)
    return x
control=trace('control')
test=trace('belt')
np.testing.assert_allclose(test[:,:n][:,fixed],control[:,:n][:,fixed],atol=.0001)
# Verify UE's fixed particles against independent linear blend skinning.
vertices=np.load(src/'base.npz')['vertices_cm']
origin=np.array([0,-5.4,np.load(src/'base.npz')['waist_z']])
rest=(vertices-origin)@np.array([[0,1,0],[-1,0,0],[0,0,1]])
ids,weights=top['indices'],top['weights']
def lbs(samples,mask):
    mat=np.zeros((len(samples),mask.sum(),3,4))
    for i,w in zip(ids[mask].T,weights[mask].T):
        mat+=pose[samples[:,None],i,:3]*w[:,None,None]
    return np.einsum('fnij,nj->fni',mat,np.column_stack([rest[mask],np.ones(mask.sum())]))
kinematic=keep.copy()
kinematic[keep]=fixed
samples=np.arange(0,721,30)
error=np.max(np.linalg.norm(lbs(samples,kinematic)-test[samples,:n][:,fixed],axis=2))
print('maximum fixed vertex error, mm',round(error*10,5))
assert error<.001
# Track the same vertices relative to the uncompressed trajectory, using the
# local radial direction at rest, rotated by the segment's reference bone.
rows=[np.arange(721)]
header=['step']
for key,offset,c,bone in [('waist',0,64,'spine04'),('arm',320,32,'lowerarm01.L'),('leg',fabric-160,32,'upperleg01.L')]:
    count=arm_rows if key=='arm' else 5
    band=test[:,n+offset:n+offset+count*c].astype(float).reshape(721,count,c,3)
    # Compare the forearm section 11 cm beyond the elbow to the previous cuff.
    row=32 if count==41 else 2
    mid=band[:,row]
    length=np.linalg.norm(mid-np.roll(mid,1,axis=1),axis=2).sum(1)*10
    r=body[:,:3]-mid[0].mean(0)
    axis=band[0,row+2].mean(0)-band[0,row-2].mean(0)
    axis/=np.linalg.norm(axis)
    z=r@axis
    r-=z[:,None]*axis
    radius=np.linalg.norm(r,axis=1)
    mask=(abs(z)<1.6)&(radius<np.linalg.norm(mid[0]-mid[0].mean(0),axis=1).max()+.5)
    rot=pose[:,list(top['labels']).index(bone),:3,:3]
    normal=np.einsum('fij,nj->fni',rot,r[mask]/radius[mask,None])
    delta=10*np.sum(normal*(control[:,:n][:,mask]-test[:,:n][:,mask]),2).mean(1)
    rows.extend([length,delta])
    header.extend([key+'_length_mm',key+'_mean_mm'])
    print(key,'points',mask.sum(),'length and depth at 90,180,360,540,630,720')
    print(np.round(np.column_stack((length,delta))[[90,180,360,540,630,720]],3))
if arm_rows==41:
    sleeve=test[:,n+320:n+320+41*32].reshape(721,41,32,3).astype(float)
    for station,anchor in [(0,'upperarm01.L'),(21,'lowerarm01.L'),(40,'lowerarm01.L')]:
        k=list(top['labels']).index(anchor)
        ring=sleeve[:,station]
        centre=ring.mean(1)
        desired=pose[:,k,:3,:3]@centre[0]+pose[:,k,:3,3]
        offset=10*np.linalg.norm(centre-desired,axis=1)
        length=10*np.linalg.norm(ring-np.roll(ring,1,axis=1),axis=2).sum(1)
        rows.extend([offset,length])
        header.extend([f'ring{station}_offset_mm',f'ring{station}_length_mm'])
        print('station',station,'offset and length, fitted, bent, returned, max offset',
              np.round(np.column_stack((offset,length))[[90,540,630]],2).tolist(),round(offset.max(),2))
np.savetxt(out/'motion.csv',np.column_stack(rows),delimiter=',',header=','.join(header),comments='',fmt='%.5f')
# Disconnected eye and mouth geometry follows the skeleton, outside Chaos.
other=lbs(np.arange(721),~keep)
with (replay/'Anny.motion').open('wb') as f:
    np.array([len(keep),721,fabric],'<i4').tofile(f)
    for i,x in enumerate(test):
        delta=np.empty_like(rest)
        delta[keep]=x[:n]-body[:,:3]
        delta[~keep]=other[i]-rest[~keep]
        (delta@axes).astype('<f4').tofile(f)
        (x[n:]@axes+center).astype('<f4').tofile(f)
