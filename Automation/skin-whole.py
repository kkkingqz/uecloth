"""Prepare Anny's main connected surface with a waist belt in the same solver."""
from pathlib import Path
import numpy as np
import sys
src,out=map(Path,sys.argv[1:])
body=np.load(src/'base.npz')
top=np.load(src/'topology.npz')
points=body['vertices_cm']
tri=top['faces'].astype(int)
# Remove disconnected eye and mouth components.
i,j=np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]]).T
groups=np.arange(len(points))
while True:
    old=groups.copy()
    np.minimum.at(groups,i,old[j])
    np.minimum.at(groups,j,old[i])
    groups=groups[groups]
    if np.array_equal(old,groups): break
keep=groups==np.bincount(groups).argmax()
tri=np.cumsum(keep)[tri[keep[tri].all(1)]]-1
v=points[keep]
# Work in the unmirrored waist frame, X pointing forward.
pos=(v-[0,-5.4,float(body['waist_z'])]) @ np.array([[0,1,0],[-1,0,0],[0,0,1]])
x,y,z=pos.T
dynamic=(z<34)&(z>-82)&(np.abs(y)<40)
waist=np.fromfile(out/'Anny.zones','<f4',offset=(420*3+4)*12,count=13*64*3).reshape(13,64,3)
band=waist[4:9].copy().reshape(-1,3)
band[:,:2]*=1+.45/np.linalg.norm(band[:,:2],axis=1)[:,None]
with (out/'whole.bin').open('wb') as f:
    np.array([len(pos),len(tri)],'<i4').tofile(f)
    np.column_stack([pos,dynamic]).astype('<f4').tofile(f)
    tri.astype('<i4').tofile(f)
    band.astype('<f4').tofile(f)
print(len(pos),'body vertices,',dynamic.sum(),'dynamic,',len(tri),'triangles')
