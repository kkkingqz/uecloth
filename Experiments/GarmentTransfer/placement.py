"""Probe initial envelope transport only. Leave the actual pattern and all motion inputs unchanged."""
import csv
from pathlib import Path
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

study,out=map(Path,sys.argv[sys.argv.index('--')+1:])
def model(label):
    av=study/label/'avatar'
    return np.load(av/'A.npz')['vertices_cm']*10,np.load(av/'topology.npz')['faces']
def bvh(v,t):
    return BVHTree.FromPolygons(v.tolist(),t.tolist(),all_triangles=True)

a,faces=model('A')
reference=bvh(a,faces)
with (out/'placement.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['label','size','method','body','self','max_shift_mm'])
    for size in ['32','34']:
        cut=np.load(study/'A'/size/'panels/cut.npz')
        tri,x=cut['tri'],cut['start_mm']
        # Bind the initial envelope to the surface of the reference rig once.
        bind=[]
        for p in x:
            q,_,k,_=reference.find_nearest(tuple(p))
            ids=faces[k]
            u,v=np.linalg.lstsq((a[ids[1:]]-a[ids[0]]).T,np.asarray(q)-a[ids[0]],rcond=None)[0]
            bind.append((ids,np.array([1-u-v,u,v])))
        for label in 'ADF':
            b,t=model(label)
            assert np.array_equal(t,faces)
            body=bvh(b,t)
            warped=x+np.array([weight@(b[ids]-a[ids]) for ids,weight in bind])
            for name,y in [('original',x),('carried',warped)]:
                mesh=bvh(y,tri)
                crossed=sum(1 for i,j in mesh.overlap(mesh) if i<j and not set(tri[i])&set(tri[j]))
                w.writerow([label,size,name,len(body.overlap(mesh)),crossed,np.linalg.norm(y-x,axis=1).max()])
                np.save(out/f'{label}_{size}_{name}.npy',y)
