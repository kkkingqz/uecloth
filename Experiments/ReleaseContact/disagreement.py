"""Check noncoplanar edge crossings using exact arithmetic on recorded float coordinates."""
import sys,csv,json,ctypes as ct
from fractions import Fraction
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from first_hit import tree,trace

def sub(x,y):return [a-b for a,b in zip(x,y)]
def det(a,b,c):
    return sum(a[i]*(b[i-2]*c[i-1]-b[i-1]*c[i-2]) for i in range(3))

def crossings(first,second):
    a,b,c=second
    u,v=sub(b,a),sub(c,a)
    for i,p in enumerate(first):
        q=first[i-1]
        w=sub(p,q)
        denom=det(u,v,w)
        if not denom:continue
        r=sub(p,a)
        x,y,t=det(r,v,w)/denom,det(u,r,w)/denom,det(u,v,r)/denom
        if 0<x and 0<y and x+y<1 and 0<t<1:
            yield np.array([float(l+t*(h-l)) for l,h in zip(p,q)])

d,lib=map(Path,sys.argv[sys.argv.index('--')+1:])
fn=ct.CDLL(str(lib)).self_pairs
fn.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p]
fn.restype=ct.c_int
sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
for line in (d/'cases.txt').read_text().splitlines():
    key,m,name,test=line.split('|')
    n=int(json.loads((d/'observed'/(name+'.json')).read_text())['fold'])
    if n==json.loads((d/'ends'/(name+'.json')).read_text())['fold_bvh']:continue
    x=np.ascontiguousarray(trace(d,key,m,name)[0][-1],float)
    tri=np.ascontiguousarray(np.load(sel[key]['fixed_file'])['tri'],'i')
    pairs=np.empty((n,2),'i')
    assert fn(len(tri),tri.ctypes.data,x.ctypes.data,n,pairs.ctypes.data)==n
    mesh=tree(x,tri)
    bvh={(i,j) for i,j in mesh.overlap(mesh) if i<j and set(tri[i]).isdisjoint(tri[j])}
    full=set(map(tuple,pairs.tolist()))
    for i,j in sorted(full^bvh):
        a,b=[[[Fraction(float(val)) for val in p] for p in x[tri[k]]] for k in (i,j)]
        points=[*crossings(a,b),*crossings(b,a)]
        length=np.linalg.norm(points[0]-points[1])*10 if len(points)==2 else None
        print(name,i,j,'C++',(i,j) in full,'BVH',(i,j) in bvh,'strict crossings',len(points),'length_mm',length)
