"""Localize all already observed body intersections by physical pattern piece."""
from pathlib import Path
import sys,json,csv
import numpy as np
from mathutils.bvhtree import BVHTree
run,d,base,geometry,out=map(Path,sys.argv[sys.argv.index('--')+1:])
g=np.load(d/'paths/34.npz')
pieces=json.loads((d/'assembled/cache/34/index.json').read_text())['simulation']['pieces']
tags=np.empty(len(g['tri']),'U20')
for k,(a,b) in pieces.items():
    tags[((g['panels']>=a)&(g['panels']<b)).all(axis=1)]=k
sk=np.load(base/'skeleton.npz')
faces=sk['faces'].tolist()
tri=g['tri'].tolist()
skin=np.memmap(run/'body_1.bin','f','r').reshape(721,-1,3)
cloth=np.memmap(run/'trace_1.bin','f','r').reshape(721,-1,3)
def tree(v,f):return BVHTree.FromPolygons(v.tolist(),f,all_triangles=True)
with (out/'locations.csv').open('w') as file:
    w=csv.writer(file,lineterminator='\n')
    w.writerow(['frame','skin','cloth','piece'])
    for row in csv.DictReader((geometry/'geometry.csv').open()):
        if int(row['body'])==0:continue
        i=int(row['frame'])
        hits=tree(skin[i],faces).overlap(tree(cloth[i],tri))
        assert len(hits)==int(row['body'])
        for a,b in hits:w.writerow([i,a,b,tags[b]])
