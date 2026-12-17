"""Independent discrete check at every accepted position, in packaged order."""
import csv
import json
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

out = Path(sys.argv[sys.argv.index('--')+1])
print(bpy.app.version_string,flush=True)
with (out/'bvh.csv').open('x') as f:
    w = csv.writer(f,lineterminator='\n')
    w.writerow(['case','accepted','self_hits','body_hits','max_self_pairs','max_body_pairs'])
    for path in sorted((out/'cases').iterdir()):
        if json.loads((path/'driver.json').read_text())['code']:
            continue
        folder = path/'session/bin'
        tri = np.fromfile(folder/'tri.bin','<u8').reshape(-1,3).tolist()
        n = (folder/'vert.bin').stat().st_size//24
        ids = list(map(set,tri))
        body = None
        if (folder/'static_tri.bin').exists():
            v = np.fromfile(folder/'static_vert.bin','<f8').reshape(-1,3)
            t = np.fromfile(folder/'static_tri.bin','<u8').reshape(-1,3)
            body = BVHTree.FromPolygons(v.tolist(),t.tolist(),all_triangles=True)
        rec = np.fromfile(path/'driver/accepted.bin',dtype=[('time','<f8'),('x','<f4',(n,3))])
        self_pairs,body_pairs = [],[]
        for x in rec['x']:
            tree = BVHTree.FromPolygons(x.tolist(),tri,all_triangles=True)
            self_pairs.append(sum(i<j and ids[i].isdisjoint(ids[j]) for i,j in tree.overlap(tree)))
            if body is not None:
                body_pairs.append(len(tree.overlap(body)))
        w.writerow([path.name,len(rec),np.count_nonzero(self_pairs),
                    np.count_nonzero(body_pairs) if body_pairs else '',
                    max(self_pairs),max(body_pairs,default='')])
        f.flush()
