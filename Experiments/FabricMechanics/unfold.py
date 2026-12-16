"""Blender. Two fixed changes in placement on the very same Teagan 34 mesh."""
import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

root = Path(sys.argv[sys.argv.index('--')+1])
meta = np.load(root/'sleeve.npz')
body = BVHTree.FromPolygons(meta['body'].tolist(),meta['faces'].tolist(),all_triangles=True)
data = np.load(root/'rest.npz')
x, tri, pin = (data[k] for k in ('x','tri','pin'))
neighbors = [set() for _ in x]
for face in tri:
    for i in face:
        neighbors[i].update(set(face)-{i})
neighbors = [sorted(row) for row in neighbors]

# Use mesh distance to avoid smoothing an unrelated layer at the same point.
hops = np.full(len(x),len(x))
hops[[292,322]] = 0
for level in range(8):
    for j in np.where(hops==level)[0]:
        ids = neighbors[j]
        hops[ids] = np.minimum(hops[ids],level+1)


def redistribute(radius, rounds):
    w = np.clip(1-hops/radius,0,1)
    w = w*w*(3-2*w)
    changed = np.where((w>0) & ~pin)[0]
    pos = x.astype(float)
    for _ in range(rounds):
        last = pos.copy()
        for j in changed:
            candidate = .5*(last[j]+last[neighbors[j]].mean(axis=0))
            near, normal, _, _ = body.find_nearest(candidate.tolist())
            normal = np.asarray(normal)
            gap = np.dot(candidate-np.asarray(near),normal)
            candidate += normal*max(0.,.5-gap)
            pos[j] = x[j]+w[j]*(candidate-x[j])
    print('radius, rounds, moved, distance mm, max shift mm',radius,rounds,len(changed),
          10*np.linalg.norm(pos[292]-pos[322]),10*np.linalg.norm(pos-x,axis=1).max())
    return pos


np.savez(root/'starts.npz',local=redistribute(3,5),broad=redistribute(8,18))

# Tangent planes of the body in the vicinity of the smoothed start.
if 'planes' in sys.argv:
    broad = np.load(root/'starts.npz')['broad']
    points = np.concatenate([broad,broad[tri].mean(axis=1)])
    planes = [body.find_nearest(p.tolist()) for p in points]
    np.savez(root/'planes.npz', points=np.array([list(q[0]) for q in planes]),
             normals=np.array([list(q[1]) for q in planes]))
