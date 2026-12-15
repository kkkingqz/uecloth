"""Stage-three sampling on all contact frames of one copy of each deterministic trace."""
import sys
import csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

data,run,out=map(Path,sys.argv[sys.argv.index('--')+1:])
bary=np.array([(i,j,24-i-j) for i in range(25) for j in range(25-i)])/24
edge=bary.min(1)==0
def tree(points,faces):
    return BVHTree.FromPolygons(points.tolist(),faces,all_triangles=True)
with (out/'surface.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['label','track','size','frame','pairs','faces','elbow','wrist','elsewhere','edge_mm','sample_mm','worst_zone'])
    for label in 'ADF':
        for track in ('common','paths'):
            folder=data/label/track
            body=np.load(folder/'body.npy',mmap_mode='r')
            sk=np.load(folder/'skeleton.npz')
            faces=sk['faces'].tolist()
            for size in ('32','34'):
                d=run/f'{label}_{track}_{size}_glide_720steps'
                g=np.load(folder/f'{size}.npz')
                tri=g['tri']
                cloth=tri.tolist()
                rest=g['x'][tri].mean(1)
                zones=np.where(np.abs(rest[:,0])>41,'wrist',np.where((rest[:,0]>28)&(rest[:,0]<38),'elbow','other'))
                x=np.memmap(d/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
                for row in csv.DictReader((d/'check/geometry.csv').open()):
                    if int(row['repeat'])!=1:break
                    if int(row['body'])==0:continue
                    i=int(row['frame'])
                    bvh=tree(body[i],faces)
                    pairs=bvh.overlap(tree(x[i],cloth))
                    assert len(pairs)==int(row['body'])
                    ids=np.unique(np.array(pairs)[:,1])
                    depth=[]
                    for pt in (bary@x[i][tri[ids]]).reshape(-1,3):
                        q,n,_,dist=bvh.find_nearest(tuple(pt))
                        depth.append(-10*dist*np.sign((pt-np.asarray(q))@np.asarray(n)))
                    z=np.array(depth).reshape(-1,len(bary))
                    best=ids[np.argmax(z.max(1))]
                    w.writerow([label,track,size,i,len(pairs),len(ids),*[(zones[ids]==name).sum() for name in
                                ('elbow','wrist','other')],round(z[:,edge].max(initial=0),5),
                                round(z.max(initial=0),5),zones[best]])
                f.flush()
                print(label,track,size,flush=True)
