import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tables import table,geometry,trace,norm
check,out=map(Path,sys.argv[sys.argv.index('--')+1:])
run=Path((check/'source.txt').read_text())
_,size,_,src,folder=(run/'source.txt').read_text().splitlines()
sk=np.load(Path(folder)/'skeleton.npz')
faces=sk['faces']
g=np.load(Path(src)/(size+'.npz'))
cloth=g['tri']
x=trace(run/'B3_T1','trace')
skin=trace(run/'B3_T1','body')
def tree(v,f):return BVHTree.FromPolygons(v.tolist(),f.tolist(),all_triangles=True)
def selfhit(t):return {(a,b) for a,b in t.overlap(t) if a<b and not set(faces[a])&set(faces[b])}
bary=np.array([(i,j,192-i-j) for i in range(193) for j in range(193-i)])/192
rows=[]
for row in geometry(check/'B3_T1'):
    if row['body']==0:continue
    i=row['frame']
    cloth_tree,body_tree=tree(x[i],cloth),tree(skin[i],faces)
    p=body_tree.overlap(cloth_tree)
    fid,tid=np.unique(np.array(p)[:,0]),np.unique(np.array(p)[:,1])
    reverse=0
    for a in np.unique(faces[fid]):
        v=skin[i,a]
        pt,n,_,d=cloth_tree.find_nearest(tuple(v))
        if (v-pt)@np.asarray(n)>0:reverse=max(reverse,d*10)
    depth=0
    for point in (bary@x[i,cloth[tid]]).reshape(-1,3):
        pt,n,_,d=body_tree.find_nearest(tuple(point))
        if d*10>depth and (point-pt)@np.asarray(n)<0:depth=d*10
    rows.append(dict(frame=i,pairs=len(p),coarse_mm=row['depth_mm'],dense_mm=depth,skin_vertex_mm=reverse))
table(out,'dense',rows)
rows=[]
body=trace(run/'T0','body')[720]
reference=selfhit(tree(body,faces))
def area(v):
    a,b,c=v[faces].transpose(1,0,2)
    n=np.cross(b-a,c-a)
    return norm(n)*50,n/np.maximum(norm(n)[:,None],1.e-12)
for m in ['S2_T1','B3_T1x2','B3_T2','LOD_T2']:
    skin=trace(run/m,'body')
    i=geometry(check/m)['rotation'].argmax()
    v=trace(run/'T0','body')[i]
    a,n=area(v)
    b,n1=area(skin[i])
    dp=(n*n1).sum(1)
    j=dp.argmin()
    for k in [720,721,726,732,750,780,840,841,846,960]:
        cross=selfhit(tree(skin[k],faces))
        rows.append(dict(mode=m,peak_frame=i,peak_face=j,rigid_mm2=a[j],soft_mm2=b[j],body_area_median_mm2=np.median(a),
                         recovery_frame=k,added=len(cross-reference),removed=len(reference-cross)))
table(out,'return_geometry',rows)
