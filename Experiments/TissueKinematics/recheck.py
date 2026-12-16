"""Blender BVH cross-check of selected poses and extremes. Do not modify measurements."""
import sys,csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from geometry import read
from prepare import ids,modes
first,second,dest=map(Path,sys.argv[sys.argv.index('--')+1:])
def verify():
    for k in ids:
        s=np.load(first/(k+'.npz'))
        a=s['active']
        tri=s['faces']
        def pairs(x):
            b=BVHTree.FromPolygons(x.tolist(),tri.tolist(),all_triangles=True)
            return {(i,j) for i,j in b.overlap(b) if i<j and set(tri[i]).isdisjoint(tri[j])}
        metrics=[np.load(d/(k+'_geometry.npy')) for d in (first,second)]
        p=read(first,k,'pose')
        for f in sorted({0,390,558,720,840,990,1116,1140,int(metrics[0][:,5,1].argmax()),int(metrics[0][:,4,4].argmax())}):
            ref=pairs(p[f])
            for variant,path in (('pose',first),('full',first),('full',second),('normal',second)):
                di=int(path==second)
                r=metrics[di][f,modes.index(variant)]
                actual=ref
                if variant!='pose':
                    x=p[f].copy()
                    x[a]+=read(path,k,variant)[f]
                    actual=pairs(x)
                yield dict(figure=k,frame=f,mode=variant,support=di,cpp=int(r[0]),bvh=len(actual),
                           added_cpp=int(r[1]) if variant!='pose' else 0,added_bvh=len(actual-ref))
with dest.open('w') as file:
    w=None
    for r in verify():
        if not w:
            w=csv.DictWriter(file,r,lineterminator='\n')
            w.writeheader()
        w.writerow(r)
        file.flush()
