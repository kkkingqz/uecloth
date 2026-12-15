"""Sample the interior of faces involved in first intersection events."""
import csv
from pathlib import Path
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

source,report,out=map(Path,sys.argv[sys.argv.index('--')+1:])
faces=np.load(source/'skeleton.npz')['faces'].tolist()
samples=np.array([(i,j,16-i-j) for i in range(17) for j in range(17-i)])/16
rows=[]
for item in csv.DictReader((report/'sources.csv').open()):
    mode=item['mode']
    if mode not in ('base','substeps','thick','distance','skin'):continue
    d=source.parent/item['analysis']
    size=item['size']
    tri=np.load(source/(size+'.npz'))['tri']
    for rep in (1,2,3):
        path=d/f'{rep}_first_body.npz'
        if not path.exists():continue
        data=np.load(path)
        xyz=data['cloth_cm']
        body=data['body_cm']
        bvh=BVHTree.FromPolygons(body.tolist(),faces,all_triangles=True)
        def depth(points):
            deepest=0.
            for p in points:
                q,n,_,dist=bvh.find_nearest(tuple(p))
                if (p-np.asarray(q))@np.asarray(n)<0:deepest=max(deepest,dist)
            return round(deepest*10,5)
        hits=xyz[tri[np.unique(data['pairs'][:,1])]]
        v=depth(hits.reshape(-1,3))
        fine=depth((samples@hits).reshape(-1,3))
        rows.append(dict(size=size,mode=mode,repeat=rep,frame=int(data['frame']),
                         triangles=len(hits),vertices_mm=v,subdivided_mm=fine))
with (out/'probes.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
