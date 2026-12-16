"""Blender. Replay the marked fold in N1 at its first and persistent failures."""
import csv
import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

root = Path(sys.argv[sys.argv.index('--')+1])
with (root/'locations.csv').open() as f:
    locations = list(csv.DictReader(f))
with (root/'returning.csv').open('w') as f:
    w = csv.writer(f,lineterminator='\n')
    w.writerow(['case','rep','event','frame','substep','stage','local_pairs','distance_mm'])
    for file in sorted(root.glob('N1*.sample')):
        n,t = np.fromfile(file,'<i4',2)
        tri = np.fromfile(file,'<i4',3*t,offset=60+12*n).reshape(t,3)
        faces = tri[np.isin(tri,[292,322]).any(axis=1)].tolist()
        sets = list(map(set,faces))
        for i in range(3):
            rows = [r for r in locations if r['case']==file.stem and int(r['rep'])==i]
            first = min(int(r['frame']) for r in rows if int(r['local']))
            permanent = 1+max(int(r['frame']) for r in rows if not int(r['local']))
            seq = np.memmap(f'{file}.{i}.stages','<f4','r').reshape(360,6,3,n,3)
            for event, frame in [('first',first),('persistent',permanent)]:
                assert int(rows[frame-1]['local'])==0
                for substep,stages in enumerate(seq[frame-1],1):
                    for stage,x in [('before',stages[0]),('after',stages[2])]:
                        tree = BVHTree.FromPolygons(x.tolist(),faces,all_triangles=True)
                        hits = sum(a<b and sets[a].isdisjoint(sets[b]) for a,b in tree.overlap(tree))
                        w.writerow([file.stem,i,event,frame,substep,stage,hits,
                                    10*np.linalg.norm(x[292]-x[322])])
                assert hits==int(rows[frame]['local'])
