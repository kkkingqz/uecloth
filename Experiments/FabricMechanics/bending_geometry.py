"""Independent Blender BVH check on the recorded substeps of 01.5."""
import csv
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def pairs(points, faces, ids):
    tree = BVHTree.FromPolygons(points.tolist(),faces,all_triangles=True)
    return sum(a<b and ids[a].isdisjoint(ids[b]) for a,b in tree.overlap(tree))


root = Path(sys.argv[sys.argv.index('--')+1])
test = np.array([[0,0,0],[2,0,0],[0,2,0],[.5,.5,-1],[.5,.5,1],[1,.5,1]])
faces = [[0,1,2],[3,4,5]]
assert pairs(test,faces,list(map(set,faces)))==1
test[3:,2] += 2
assert pairs(test,faces,list(map(set,faces)))==0
print(bpy.app.version_string,flush=True)
with (root/'bending-geometry.csv').open('w') as stream:
    writer = csv.writer(stream,lineterminator='\n')
    writer.writerow(['case','rep','substeps','hits','pair_sum','max_pairs','first_frame','first_substep'])
    for file in sorted(root.glob('*.sample')):
        with file.open('rb') as handle:
            n,t,_,_,frames,sub,_,_,reps = np.fromfile(handle,'<i4',9)
            handle.seek(60+12*n)
            faces = np.fromfile(handle,'<u4',3*t).reshape(t,3).tolist()
        ids = list(map(set,faces))
        for rep in range(reps):
            seq = np.fromfile(f'{file}.{rep}.stages','<f4').reshape(frames*sub,n,3)
            counts = np.array([pairs(x,faces,ids) for x in seq])
            hit = np.flatnonzero(counts)
            first = divmod(hit[0],sub) if hit.size else (-1,-1)
            writer.writerow([file.stem,rep,len(seq),hit.size,counts.sum(),counts.max(),first[0]+1,first[1]+1])
        stream.flush()
