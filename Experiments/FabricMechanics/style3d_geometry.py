"""Use Blender only for geometric intersection checks, independent of solver contacts."""
import csv
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


def count_pairs(x, faces, ids):
    tree = BVHTree.FromPolygons(x.tolist(),faces,all_triangles=True)
    return sum(i<j and ids[i].isdisjoint(ids[j]) for i,j in tree.overlap(tree))


suite,out = map(Path,sys.argv[sys.argv.index('--')+1:])
pts = np.array([[0.,0.,0.],[2,0,0],[0,2,0],[.5,.5,-1],[.5,.5,1],[1,.5,1]])
test = [[0,1,2],[3,4,5]]
assert count_pairs(pts,test,list(map(set,test)))==1
pts[3:,2] += 2
assert count_pairs(pts,test,list(map(set,test)))==0
print(bpy.app.version_string,flush=True)
paths = sorted((out/'runs').iterdir())
with (out/'geometry.csv').open('x') as stream:
    writer = csv.writer(stream,lineterminator='\n')
    writer.writerow(['variant','case','steps','hit_steps','max_pairs','first_s'])
    for path in paths:
        variant,name = path.name.split('__')
        source = suite/'scenes'/name
        if not source.exists():
            source = out/'extra'/name
        with np.load(source/'data.npz',allow_pickle=False) as a:
            faces = a['tri'].tolist()
        ids = list(map(set,faces))
        with np.load(path/'data.npz',allow_pickle=False) as a:
            if 'position_m' not in a:
                continue
            counts = np.array([count_pairs(x,faces,ids) for x in a['position_m'][1:]])
            hits = np.flatnonzero(counts)
            writer.writerow([variant,name,len(counts),len(hits),counts.max(),
                             a['time_s'][hits[0]+1] if len(hits) else ''])
        stream.flush()
