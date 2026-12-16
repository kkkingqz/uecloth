"""Recheck contacts with Blender's triangle BVH."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from observe import *
from mathutils.bvhtree import BVHTree

def tree(v,t):return BVHTree.FromPolygons(v.tolist(),t.tolist(),all_triangles=True)
def pairs(b,t):return {(i,j) for i,j in b.overlap(b) if i<j and set(t[i]).isdisjoint(t[j])}
def tests(d):
    for r in jobs7(d):
        if r['rep']!='1':continue
        name=r['label']
        a,x,z,p,q,y=read7(d,r)
        s=load7(d,r)
        obs=np.load(d/'observed'/(name+'.npy'))
        faces=s['faces']
        pattern=dict(np.load(info(d)[r['key']]['fixed_file']))
        tri=pattern['tri']
        cut,side=regions9(pattern,s)
        for f in (0,300,375,675,705,915,1074,1260):
            b=tree(y[f],faces)
            g=tree(x[f],tri)
            free=s['pose'][f].copy()
            free[s['active']]+=s['full'][f]
            hit=g.overlap(b)
            added=pairs(b,faces)-pairs(tree(free,faces),faces)
            v=obs[f]
            yield dict(label=name,frame=f,body=int(v[0]),bvh_body=len(hit),cloth=int(v[3]),bvh_cloth=len(pairs(g,tri)),
                added=int(v[4]),bvh_added=len(added),lower=int(v[16]),bvh_lower=sum(cut[i]==2 for i,j in hit),
                left=int(v[18]),bvh_left=sum(side[j]==1 for i,j in hit))
if __name__=='__main__':
    d,out=map(Path,sys.argv[sys.argv.index('--')+1:])
    rows=list(tests(d))
    table(out,rows)
    print(len(rows),[sum(r[k]!=r['bvh_'+k] for r in rows) for k in ['body','cloth','added','lower','left']])
