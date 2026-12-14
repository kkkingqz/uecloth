"""Reduce mobile skin only in a disposable copy of the Anny band trial."""
from pathlib import Path
import sys
import numpy as np

root=Path(sys.argv[1])
def read(name,dtype,offset=0):
    return np.fromfile(root/name,dtype,offset=offset)
def write(name,*arrays):
    with (root/name).open('wb') as f:
        for a in arrays: a.tofile(f)

n,m=read('whole.bin','<i4')[:2]
assert (n,m)==(13348,26692)
raw=read('whole.bin','<f4',8)
body=raw[:4*n].reshape(-1,4)
tri=raw[4*n:4*n+3*m].view('<i4').reshape(-1,3)
edges=np.unique(np.sort(np.stack((tri, np.roll(tri,-1,1)),2).reshape(-1,2),1),axis=0)
active=body[:,3]>0
nbr=[set() for _ in range(n)]
for a,b in edges:
    nbr[a].add(b)
    nbr[b].add(a)
mapping=np.arange(n)
kept=set()
centers=body[:,:3].copy()
# Independent, shortest-first edge contractions. Require the link condition
# and prevent flips in surviving incident triangles in the reference pose.
incident=[set() for _ in range(n)]
for f,t in enumerate(tri):
    for j in t: incident[j].add(f)
for i in np.argsort(np.linalg.norm(centers[edges[:,0]]-centers[edges[:,1]],axis=1)):
    a,b=edges[i]
    if a in kept or b in kept or not (active[a] and active[b]):continue
    if len(nbr[a]&nbr[b])!=2: continue
    idx=list(incident[a]^incident[b])
    current=mapping[tri[idx]]
    mid=.5*(centers[a]+centers[b])
    prev=centers[current]
    after=prev.copy()
    after[(current==a)|(current==b)]=mid
    def normal(x):
        return np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0])
    u,v=normal(prev),normal(after)
    if np.any((u*v).sum(1)<.15*(u*u).sum(1)):continue
    kept.update([a,b])
    mapping[b]=a
    centers[a]=mid
    nbr[a]=(nbr[a]|nbr[b])-{a,b}
    for j in nbr[b]-{a}:
        nbr[j].discard(b)
        nbr[j].add(a)

ids,projection=np.unique(mapping,return_inverse=True)
reduced=body[ids].copy()
reduced[:,:3]=centers[ids]
faces=projection[tri]
faces=faces[(faces!=np.roll(faces,1,1)).all(1)]
N=len(ids)
assert len(faces)==m-2*(n-N)
def check_closed(t):
    _,count=np.unique(np.sort(np.stack([t,np.roll(t,1,1)],2).reshape(-1,2),1),axis=0,return_counts=True)
    assert np.all(count==2)
check_closed(faces)
print(n,N,active.sum(),active[ids].sum(),len(faces))
np.savez(root/'transfer.npz',ids=ids,projection=projection)
write('whole.bin',np.array([N,len(faces)],'<i4'),reduced,faces.astype('<i4'),raw[4*n+3*m:])
rig=read('rig.bin','<f4',12)
write('rig.bin',read('rig.bin','<i4')[:3],rig[:18*n].reshape(n,18)[ids],rig[18*n:])
regions=read('regions.bin','<f4',8).reshape(n,-1)
write('regions.bin',np.array([N,regions.shape[1]],'<i4'),regions[ids])
