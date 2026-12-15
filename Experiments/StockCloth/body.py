"""Reconstruct Anny with exactly the eight bone weights packed for Chaos."""
import sys
import csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

source,out=map(Path,sys.argv[sys.argv.index('--')+1:])
sk=np.load(source/'skeleton.npz')
poses=sk['poses']
f=sk['faces']
bi=sk['bi']
bw=sk['bw'].astype('f')
base=sk['body'].astype('f')
history=np.lib.format.open_memmap(out/'body.npy',mode='w+',dtype='f',shape=(len(poses),*base.shape))
seen={}
with (out/'body.csv').open('w') as fd:
    w=csv.writer(fd,lineterminator='\n')
    w.writerow(['frame','first','self_pairs'])
    for i,m in enumerate(poses):
        key=m.tobytes()
        if key not in seen:
            points=np.zeros_like(base)
            for ids,weights in zip(bi.T,bw.T):
                r=m[ids,:3]
                points+=(np.einsum('nij,nj->ni',r[:,:,:3],base)+r[:,:,3])*weights[:,None]
            history[i]=points
            tree=BVHTree.FromPolygons(points.tolist(),f.tolist(),all_triangles=True)
            crossed=[(a,b) for a,b in tree.overlap(tree) if a<b and not set(f[a])&set(f[b])]
            seen[key]=i,len(crossed)
            if crossed:np.save(out/f'skin_{i}.npy',crossed)
        first,count=seen[key]
        if first!=i:history[i]=history[first]
        w.writerow([i,first,count])
history.flush()
