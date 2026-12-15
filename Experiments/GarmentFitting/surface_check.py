"""Check every stored frame of each distinct hold after closing the seams."""
import csv
import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree


def tree(x, faces):
    return BVHTree.FromPolygons(x.tolist(),faces.tolist(),all_triangles=True)


def joined(folder):
    c=np.load(folder/'cut.npz')
    ids=np.arange(len(c['rest_mm']))
    for k in c.files:
        if k.endswith(('+','-')):
            for i,j in c[k]:
                ids[ids==ids[j]]=ids[i]
    _,idx,n=np.unique(ids,return_inverse=True,return_counts=True)
    tri=idx[c['tri']]
    edges=np.concatenate([tri[:,[i,i-1]] for i in range(3)])
    assert len(np.unique(edges,axis=0))==len(edges)
    assert len(n)-len(np.unique(np.sort(edges,axis=1),axis=0))+len(tri)==-2
    uv=c['rest_mm'][c['tri']]
    lengths=np.linalg.norm(uv-np.roll(uv,1,axis=1),axis=2)
    adj={(a,b):j%len(tri) for j,(a,b) in enumerate(edges)}
    pairs=np.array([(j,adj[b,a]) for (a,b),j in adj.items() if a<b and (b,a) in adj])
    history=np.load(folder/'motion_m.npy',mmap_mode='r')[-301:]
    assert len(history)==301
    for frame,p in enumerate(history):
        v=np.stack([np.bincount(idx,weights=coord)/n for coord in p.T],axis=1)
        mesh=tree(v,tri)
        hits=body.overlap(mesh)
        bad=[(a,b) for a,b in mesh.overlap(mesh) if a<b and not set(tri[a])&set(tri[b])]
        if frame in (0,300) or hits or bad:
            np.savez_compressed(out/f'{size}_{mode}_{frame+120}.npz',vertices_m=v,tri=tri,
                                original_to_joined=idx,corner_rest_mm=uv,body_hits=hits,crossing=bad)
        if frame==300:
            t=v[tri]
            normal=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
            normal/=np.linalg.norm(normal,axis=1)[:,None]
            a,b=pairs.T
            angle=np.degrees(np.arccos(np.clip((normal[a]*normal[b]).sum(1),-1,1)))
            ratio=np.linalg.norm(t-np.roll(t,1,axis=1),axis=2)*1000/lengths
            assert np.isfinite(angle).all()
            stats.append([size,mode,len(v),*np.round(np.percentile(angle,[50,95,100]),3),
                          *np.round(np.percentile(ratio,[95,100]),5)])
            if mode in ('continuous','fine'):
                end[mode]=v,mesh
        yield [size,mode,frame+120,len(hits),len(bad)]


avatar,study,paired,out=map(Path,sys.argv[sys.argv.index('--')+1:])
body=tree(np.load(avatar/'A.npz')['vertices_cm']*.01,np.load(avatar/'topology.npz')['faces'])
stats=[['size','mode','vertices','angle50_deg','angle95_deg','angle_max_deg','edge95','edge_max']]
distance=[['size','from','to','mm50','mm95','mm_max']]
with (out/'joined.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['size','mode','aligned_frame','body','crossings'])
    for size in (32,34,30):
        end={}
        for mode in ('continuous','fine','paired','reload'):
            folder=paired/f'{size}_1' if mode=='paired' else study/f'{size}_{mode}_1'
            w.writerows(joined(folder))
            f.flush()
        for a,b in [('continuous','fine'),('fine','continuous')]:
            d=[1000*end[b][1].find_nearest(tuple(x))[3] for x in end[a][0]]
            distance.append([size,a,b,*np.round(np.percentile(d,[50,95,100]),3)])
for name,rows in [('folds',stats),('density',distance)]:
    with (out/(name+'.csv')).open('w') as f:
        csv.writer(f,lineterminator='\n').writerows(rows)
