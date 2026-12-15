"""Replay triangle contacts outside UE. Bisection interpolates saved states, not solver internals."""
from pathlib import Path
import csv
import sys
import numpy as np
import warp as wp

@wp.kernel
def test_pairs(q:wp.array(dtype=wp.vec3d), flags:wp.array(dtype=wp.int32)):
    i=wp.tid()
    k=6*i
    flags[i]=wp.intersect_tri_tri(q[k],q[k+1],q[k+2],q[k+3],q[k+4],q[k+5])

def intersects(x):
    # Warp uses a fixed epsilon on unnormalized plane tests. Use millimeters.
    points=wp.array(np.ascontiguousarray(1000*x.reshape(-1,3)),dtype=wp.vec3d,device='cpu')
    flags=wp.zeros(len(x),dtype=wp.int32,device='cpu')
    wp.launch(test_pairs,dim=len(x),inputs=[points],outputs=[flags],device='cpu')
    return flags.numpy().copy().astype(bool)

def point_triangle(p,t):
    a,b,c=t
    u,v=np.linalg.lstsq(np.stack((b-a,c-a),axis=1),p-a,rcond=None)[0]
    if min(u,v,1-u-v)>=0:
        return np.linalg.norm(p-(a+(b-a)*u+(c-a)*v))
    def distance(a,b):
        d=b-a
        return np.linalg.norm((p-a)-d*np.clip((p-a)@d/(d@d),0,1))
    return min(distance(a,b),distance(b,c),distance(c,a))

def classify(x):
    # A point lying on a triangle at first contact is a vertex-face event.
    # Otherwise two edges met in their interiors.
    cloth=min(point_triangle(p,x[:3]) for p in x[3:])
    skin=min(point_triangle(p,x[3:]) for p in x[:3])
    return ('edge_edge' if min(cloth,skin)>1e-8 else
            'cloth_vertex' if cloth<skin else 'body_vertex'),cloth*1000,skin*1000

root=Path(sys.argv[1])
wp.config.kernel_cache_dir=str(root/'warp-cache')
wp.init()
rows=[]
for f in sorted((root/'replay').glob('*.npz')):
    d=np.load(f)
    prev,chaos,end=d['xyz_m']
    h0,h1,h2=[intersects(v) for v in (prev,chaos,end)]
    assert np.array_equal(h1,intersects(chaos*10))
    assert np.array_equal(h0,intersects(prev*10))
    assert not h0.any()
    assert (h2 if f.stem.endswith('projected') else h1).all()
    to=chaos if h1.any() else end
    lo,hi=0.,1.
    for _ in range(35):
        mid=(lo+hi)*.5
        if intersects(prev+(to-prev)*mid).any(): hi=mid
        else: lo=mid
    touch=prev+(to-prev)*hi
    idx=int(np.flatnonzero(intersects(touch))[0])
    kind,gap,body=classify(touch[idx])
    def samples(pair):
        skin,cloth=pair[:3],pair[3:]
        mid=(cloth+np.roll(cloth,1,axis=0))*.5
        return min(point_triangle(p,skin) for p in mid)*1000,point_triangle(cloth.mean(0),skin)*1000
    midgap,center=samples(prev[idx])
    rows.append(dict(case=f.stem,substep=int(d['substep']),pairs=len(prev),after_chaos=int(h1.sum()),
                     after_projection=int(h2.sum()) if f.stem.endswith('projected') else '',
                     first_feature=kind,cloth_vertex_min_mm=round(gap,6),body_vertex_min_mm=round(body,6),
                     prev_midpoint_mm=round(midgap,6),prev_center_mm=round(center,6),
                     skin_face=d['pair_ids'][idx,0],cloth_face=d['pair_ids'][idx,1]))
assert len(rows)==12
with (root/'warp.csv').open('w') as stream:
    w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
