"""Unsigned nearest-body distance per vertex, independent of overlap counts."""
import csv
import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

avatar,surface,result=map(Path,sys.argv[sys.argv.index('--')+1:])
body=np.load(avatar/'A.npz')['vertices_cm']*.01
faces=np.load(avatar/'topology.npz')['faces']
tree=BVHTree.FromPolygons(body.tolist(),faces.tolist(),all_triangles=True)
with result.open('w') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['size','mode','frame','region','vertices','min_mm','p05_mm','median_mm','p95_mm','max_mm'])
    for s in (30,32,34):
        for mode in ('continuous','fine','paired'):
            for frame in (120,420):
                mesh=np.load(surface/f'{s}_{mode}_{frame}.npz')
                xyz=mesh['vertices_m']
                d=np.array([tree.find_nearest(tuple(p))[3]*1000 for p in xyz])
                assert np.isfinite(d).all()
                for region,idx in [('all',np.ones(len(d),bool)),('upper',xyz[:,2]>.54),
                                   ('elbows',(abs(xyz[:,0])>.28)&(abs(xyz[:,0])<.38)),
                                   ('ends',abs(xyz[:,0])>.43)]:
                    writer.writerow([s,mode,frame,region,int(idx.sum()),
                                     *np.round(np.percentile(d[idx],[0,5,50,95,100]),3)])
