"""Identify the main skin influences at the deepest sampled contact and largest patch."""
from pathlib import Path
import csv
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

data,motion,surface,out=map(Path,sys.argv[sys.argv.index('--')+1:])
records=list(csv.DictReader((surface/'surface.csv').open()))
with open(out/'locations.csv','w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['label','track','size','event','frame','front_cm2','back_cm2','left_cm2','right_cm2','body_bones','rest_cm','deepest_bones','depth_mm'])
    for label in 'ADF':
        for track in ['common','paths']:
            av=data/label/track
            sk=np.load(av/'skeleton.npz')
            faces=sk['faces']
            bones=sk['labels'][sk['bi'][:,0]]
            body=np.load(av/'body.npy',mmap_mode='r')
            for size in ('32','34'):
                d=motion/f'{label}_{track}_{size}_glide_720steps'
                g=np.load(av/f'{size}.npz')
                tri=g['tri']
                x=np.memmap(d/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
                series=list(csv.DictReader((d/'check/geometry.csv').open()))[:721]
                subset=[r for r in records if (r['label'],r['track'],r['size'])==(label,track,size)]
                def maximum(a,k):return int(max(a,key=lambda r:float(r[k]))['frame'])
                for event,i in [('deep',maximum(subset,'sample_mm')),('area',maximum(series,'hit_cm2'))]:
                    tree=BVHTree.FromPolygons(body[i].tolist(),faces.tolist(),all_triangles=True)
                    cloth=BVHTree.FromPolygons(x[i].tolist(),tri.tolist(),all_triangles=True)
                    a,b=np.array(tree.overlap(cloth)).T
                    names=sorted(set(bones[faces[a]].ravel()))
                    weights=np.array([(k,l,24-k-l) for k in range(25) for l in range(25-k)])/24
                    peak=0
                    where=[]
                    for pt in (weights@x[i][tri[np.unique(b)]]).reshape(-1,3):
                        q,n,h,distance=tree.find_nearest(tuple(pt))
                        depth=-10*distance*np.sign((pt-np.asarray(q))@np.asarray(n))
                        if depth>peak:
                            peak=depth
                            where=sorted(set(bones[faces[h]]))
                    center=g['x'][tri[np.unique(b)]].mean((0,1))
                    w.writerow([label,track,size,event,i,*[series[i][name+'_cm2'] for name in ('front','back','left','right')],
                                '/'.join(names),' '.join(map(str,center.round(1))),'/'.join(where),round(peak,5)])
