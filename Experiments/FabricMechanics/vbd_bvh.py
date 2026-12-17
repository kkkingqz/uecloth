"""Second discrete check of clean trajectories and 60 Hz linear midpoints."""
import csv
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

src, out = map(Path, sys.argv[sys.argv.index('--')+1:])
print(bpy.app.version_string, flush=True)
data = np.load(src/'B03_A_sport.npz')
arm, cloth = [data[k].tolist() for k in ('body_tri', 'cloth_tri')]
ids = list(map(set, cloth))


def check(x):
    a = BVHTree.FromPolygons(x[:696].tolist(), arm, all_triangles=True)
    b = BVHTree.FromPolygons(x[696:].tolist(), cloth, all_triangles=True)
    return bool(a.overlap(b)), any(i < j and ids[i].isdisjoint(ids[j]) for i, j in b.overlap(b))


with (out/'vbd-bvh.csv').open('w') as f:
    writer = csv.writer(f, lineterminator='\n')
    writer.writerow(['case','states','arm_hits','self_hits','midpoints','mid_arm_hits','mid_self_hits'])
    for row in csv.DictReader((out/'vbd.csv').open()):
        name = row['case']
        if int(row['post_steps']) or name.startswith(('repeat_', 'restart_')):
            continue
        x = np.memmap(out/'main'/(name+'.raw'), '<f4', 'r').reshape(-1, 1200, 3)
        sub = np.full(600, 8 if name.endswith('-480') else 4)
        if name.endswith('-burst'):
            sub[240:295] = 8
        frames = x[np.r_[0, sub.cumsum()]]
        values = np.array([check(p) for p in x]).sum(0)
        mid = np.array([check(p) for p in (frames[1:]+frames[:-1])*.5]).sum(0)
        print(name, values, mid, flush=True)
        writer.writerow([name,len(x),*values,600,*mid])
        f.flush()
