"""Compare independent Blender BVH queries to the recorded integer counts."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from geo import *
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
        reg=regions(s)
        tri=np.load(info(d)[r['key']]['fixed_file'])['tri']
        for f in [300,301,390,558,714,840,1116,1260]:
            i=f-(1261-len(x))
            b=tree(y[i],faces)
            g=tree(x[i],tri)
            free=s['pose'][f].copy()
            free[s['active']]+=s['full'][f]
            hit=g.overlap(b)
            added=pairs(b,faces)-pairs(tree(free,faces),faces)
            gap=min(g.find_nearest(tuple(y[i,m]))[3]*10 for m in s['marks'][:2])
            v=obs[i]
            yield dict(label=name,frame=f,body=int(v[0]),bvh_body=len(hit),cloth=int(v[3]),bvh_cloth=len(pairs(g,tri)),
                added=int(v[4]),bvh_added=len(added),elbow=int(v[15]),bvh_elbow=sum(reg[j]==1 for _,j in hit),
                gap=abs(v[20:]).min(),bvh_gap=gap)
if __name__=='__main__':
    d,out=map(Path,sys.argv[sys.argv.index('--')+1:])
    rows=list(tests(d))
    table(out,rows)
    print(len(rows),[sum(r[k]!=r['bvh_'+k] for r in rows) for k in ['body','cloth','added','elbow']],max(abs(r['gap']-r['bvh_gap']) for r in rows))
