from mathutils.bvhtree import BVHTree
import numpy as np,sys
from pathlib import Path
d,fix,av=map(Path,sys.argv[sys.argv.index('--')+1:])
def tree(x,t):return BVHTree.FromPolygons(x.tolist(),t.tolist(),all_triangles=True)
body=tree(np.load(av/'A.npz')['vertices_cm'],np.load(av/'topology.npz')['faces'])
for p in d.glob('*/*.npy'):
    x=np.load(p)
    g=np.load(fix/(p.parent.name.split('_')[0]+'.npz'))
    t=g['tri'];u=g['uv'][g['panels']];J=np.linalg.inv(u[:,1:]-u[:,:1])@(x[t[:,1:]]-x[t[:,:1]])
    y=np.linalg.norm(J,axis=2)/g['scale']
    cloth=tree(x,t)
    c=[(i,j) for i,j in cloth.overlap(cloth) if i<j and not set(t[i])&set(t[j])]
    peak=x[t[y.max(1).argmax()]].mean(0)
    print(p.parent.name,p.name,len(body.overlap(cloth)),len(c),np.round(y.max(),6),np.sum(y>1),peak.round(2),flush=True)
