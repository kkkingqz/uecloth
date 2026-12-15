"""Close the stage-one seams on the visible copy and preserve all original panel metrics."""
import json
from pathlib import Path
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

av,pattern,trial,base,lib,size=sys.argv[sys.argv.index('--')+1:]
sys.path.insert(0,lib)
import fit_cache
av,pattern,trial,base=map(Path,(av,pattern,trial,base))
dest=base/'cache'/size
dest.parent.mkdir()
fit_cache.save(dest,av,pattern,trial,int(size))
rest,x,panels,seams,_,_=fit_cache.load(dest,av,pattern,18,int(size))
ids=np.arange(len(x))
for pairs in seams.values():
    for i,j in pairs:ids[ids==ids[j]]=ids[i]
_,idx,count=np.unique(ids,return_inverse=True,return_counts=True)
v=np.stack([np.bincount(idx,weights=a)/count for a in (x*.001).T],axis=1)
tri=idx[panels]
def tree(points,faces):
    return BVHTree.FromPolygons(points.tolist(),faces.tolist(),all_triangles=True)
shirt=tree(v,tri)
body=tree(np.load(av/'A.npz')['vertices_cm']*.01,np.load(av/'topology.npz')['faces'])
hits=body.overlap(shirt)
selfhit=[(a,b) for a,b in shirt.overlap(shirt) if a<b and not set(tri[a])&set(tri[b])]
(base/'surfaces').mkdir()
np.savez_compressed(base/'surfaces'/f'{size}_continuous_120.npz',vertices_m=v,tri=tri,
                    original_to_joined=idx,corner_rest_mm=rest[panels],body_hits=hits,crossing=selfhit)
print(json.dumps(dict(body=len(hits),self_hits=len(selfhit),vertices=len(v))),flush=True)
