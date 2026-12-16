"""Blender BVH sanity check on first repeats at shared poses and peak penetration."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from records import *
from mathutils.bvhtree import BVHTree

def bvh(x,tri):
    return BVHTree.FromPolygons(x.tolist(),tri.tolist(),all_triangles=True)
def pairs(tree,tri):
    return {(i,j) for i,j in tree.overlap(tree) if i<j and set(tri[i]).isdisjoint(tri[j])}
def check(c,b):
    for k in 'ABHNLOT':
        s=baseline(c,k)
        tri=s['faces']
        for d,name in [(c,'teagan32_'+k+'_moving_1'),(c,'teagan34_'+k+'_moving_1'),(b,'teagan32_'+k+'_sliding_1')]:
            ref=np.load(d/'observed'/(name+'.npy'))
            _,x,z,p,q,y=buffers(d,name)
            if x is not None:ct=np.load(info(d)[name.rsplit('_',2)[0]]['fixed_file'])['tri']
            for f in sorted({300,390,558,1116,1260,int(ref[:,2].argmax())}):
                free=s['pose'][f].copy()
                free[s['active']]+=s['full'][f]
                skin=bvh(y[f],tri)
                added=pairs(skin,tri)-pairs(bvh(free,tri),tri)
                hit=fold=0
                if x is not None:
                    fabric=bvh(x[f],ct)
                    hit=len(fabric.overlap(skin))
                    fold=len(pairs(fabric,ct))
                yield dict(label=name,frame=f,body=int(ref[f,0]),bvh_body=hit,
                           cloth=int(ref[f,3]),bvh_cloth=fold,added=int(ref[f,4]),bvh_added=len(added))
c,b,out=map(Path,sys.argv[sys.argv.index('--')+1:])
records=list(check(c,b))
table(out,records)
print(len(records),[sum(r[k]!=r['bvh_'+k] for r in records) for k in ('body','cloth','added')])
