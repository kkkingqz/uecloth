"""Check local area at the elbow and free hem drift relative to the same skin vertices."""
from pathlib import Path
import sys
import numpy as np

out=Path(sys.argv[1])
rig=np.load(out/'rig.npz')
src=Path((out/'input.txt').read_text().strip())
names=list(np.load(src/'topology.npz')['labels'])
joint=names.index('lowerarm01.L')
elbow=rig['heads'][joint]
with (out/'whole.bin').open('rb') as f:
    n,m=np.fromfile(f,'<i4',2)
    rest=np.fromfile(f,'<f4',4*n).reshape(n,4)[:,:3]
    triangles=np.fromfile(f,'<i4',3*m).reshape(m,3)
x=np.memmap(out/'belt.raw',dtype='<f4',mode='r').reshape(721,-1,3)
region=triangles[np.linalg.norm(rest[triangles].mean(1)-elbow,axis=1)<8]
def areas(points):
    a,b,c=points[region].astype(float).transpose(1,0,2)
    return .5*np.linalg.norm(np.cross(b-a,c-a),axis=1)
a=areas(rest)
assert a.min()>0
b=np.stack([areas(sample) for sample in x])
area_ratio=b.sum(1)/a.sum()
smallest=(b/a).min(1)
print(len(region),'triangles, area ratio and minimum at peak flexion',
      round(area_ratio[540],5),round(smallest[540],5))
rows=[np.arange(len(x)),area_ratio,smallest]
fields=['step','area_ratio','smallest_ratio']
if x.shape[1]-n==1792:
    # Estimate relative displacement by following skin points selected once at
    # rest. This avoids counting most shared motion of arm and cloth as sliding.
    sleeve=x[:,n+320:n+320+41*32].reshape(len(x),41,32,3).astype(float)
    for i,anchor in [(0,'upperarm01.L'),(40,'lowerarm01.L')]:
        hem=sleeve[:,i].mean(1)
        bone=names.index(anchor)
        rot=rig['pose'][:,bone,:3,:3]
        axis=rig['heads'][names.index('wrist.L')]-elbow if i else elbow-rig['heads'][bone]
        axis/=np.linalg.norm(axis)
        local=rest-hem[0]
        mask=(np.abs(local@axis)<1.6)&(np.linalg.norm(local,axis=1)<7)
        assert mask.any()
        relative=hem-x[:,:n][:,mask].mean(1)
        # Remove the fitted offset at step 90 and express residual motion in bone space.
        residual=10*np.einsum('fji,fj->fi',rot,relative)
        residual-=residual[90].copy()
        along=residual@axis
        transverse=np.linalg.norm(residual-along[:,None]*axis,axis=1)
        rows.extend([along,transverse])
        fields.extend([f'hem{i}_along_mm',f'hem{i}_transverse_mm'])
        print('edge',i,mask.sum(),'skin vertices, signed axial range, peak transverse, axial at 540/630 mm',
              np.round([along[90:631].min(),along[90:631].max(),transverse[90:631].max(),along[540],along[630]],2))
np.savetxt(out/'elbow.csv',np.column_stack(rows),delimiter=',',header=','.join(fields),comments='',fmt='%.6f')
