"""Run in Blender. Check each recorded frame against the uncropped Anny mesh."""
import csv
import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

root = Path(sys.argv[sys.argv.index('--')+1])
meta = dict(np.load(root/'sleeve.npz'))
body, faces, mix, pivot = (meta[k] for k in ('body','faces','mix','pivot'))
selected = meta['selected']
cloth = sorted(f for f in root.glob('*.sample') if not f.name.startswith('omit_'))
assert cloth
starts = {}
tracks = {}
for file in cloth:
    with file.open('rb') as f:
        n, t = np.fromfile(f, '<i4', 2)
        f.seek(60)
        start = np.fromfile(f, '<f4', 3*n).reshape(n,3)
        tri = np.fromfile(f, '<u4', 3*t).reshape(t,3)
    side = Path(str(file)+'.fold')
    if side.exists() and side.stat().st_size > 4:
        start = np.fromfile(side, '<f4', offset=4).reshape(n,3)
    starts[file.stem] = start
    for i in range(3):
        frame = np.fromfile(f'{file}.{i}.raw', '<f4')[n+1:].reshape(360, 2+9*n)
        tracks[(file.stem, i)] = frame[:, 2:].reshape(360, 3, n, 3)[:, 1]
cloth_faces = tri.tolist()
cloth_set = list(map(set, cloth_faces))
all_faces = faces.tolist()
last_angle = None
timing = any(root.glob('*.timing'))
locations = []
with (root/'geometry.csv').open('w') as f:
    w = csv.writer(f, lineterminator='\n')
    w.writerow(['case','rep','frame','body_pairs','outside_pairs','self_pairs'])
    for frame in range(361):
        index = max(0,frame-1)
        angle = meta['angles'][index]
        if last_angle != angle:
            delta = (body-pivot) @ (meta['rotations'][index]-np.eye(3)).T
            arm = BVHTree.FromPolygons((body+mix[:,None]*delta).tolist(),all_faces,all_triangles=True)
            last_angle = angle
        for (case,i),x in tracks.items():
            tree = BVHTree.FromPolygons((x[index] if frame else starts[case]).tolist(),cloth_faces,all_triangles=True)
            pairs = tree.overlap(arm)
            outside = sum(not selected[b] for _,b in pairs)
            hits = [(a,b) for a,b in tree.overlap(tree) if a<b and cloth_set[a].isdisjoint(cloth_set[b])]
            self_count = len(hits)
            if timing:
                local = sum((292 in cloth_set[a] and 322 in cloth_set[b]) or
                            (322 in cloth_set[a] and 292 in cloth_set[b]) for a,b in hits)
                locations.append([case,i,frame,local,*min(hits,default=(-1,-1)),*min(pairs,default=(-1,-1))])
            w.writerow([case,i,frame,len(pairs),outside,self_count])
        if frame % 60 == 0:
            print('measured',frame,flush=True)

if timing:
    with (root/'locations.csv').open('w') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['case','rep','frame','local','self_a','self_b','cloth_face','body_face'])
        w.writerows(locations)

# Localize the first defect. Body pose is constant throughout the first frame.
with (root/'entry.csv').open('w') as f:
    w = csv.writer(f, lineterminator='\n')
    w.writerow(['case','rep','substep','stage','body_pairs','self_pairs','max_shift_mm'])
    for (case,i) in tracks:
        seq = np.fromfile(root/f'{case}.sample.{i}.stages', '<f4', 6*3*n*3).reshape(6,3,n,3)
        for j, stages in enumerate(seq, 1):
            labels = ['input','contact','limit'] if not case.endswith('stock') else ['input','no_limit','contact']
            for label, x in zip(labels, stages):
                tree = BVHTree.FromPolygons(x.tolist(),cloth_faces,all_triangles=True)
                hits = [(a,b) for a,b in tree.overlap(tree) if a<b and cloth_set[a].isdisjoint(cloth_set[b])]
                if j == 1 and i == 0 and label == 'input':
                    np.savetxt(root/(case+'.first_pairs.csv'), hits, fmt='%d', delimiter=',')
                w.writerow([case,i,j,label,len(tree.overlap(arm)),len(hits),10*np.linalg.norm(x-starts[case],axis=1).max()])
