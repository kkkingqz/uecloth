"""Sleeve lag relative to a rigidly carried settled cuff, from measured trajectories."""
import csv
from pathlib import Path
import sys
import numpy as np

old,study=map(Path,sys.argv[1:])
ref=old/'Carry-A-100-sport'
g=np.load(ref/'shirt.npz')
rig=np.load(ref/'rig.npz')
labels=np.load(Path((ref/'input.txt').read_text().strip())/'topology.npz')['labels'].tolist()
index=labels.index('lowerarm01.L')
pose=rig['pose'][:,index]
ids=np.unique([g['weld'][g['L_'+name][-1]] for name in ('back','front')])
with (study/'tracking.csv').open('w') as f:
    out=csv.writer(f)
    out.writerow(['case','cuff_rms_bend_mm','cuff_rms_raise_mm','cuff_at_630_mm','peak_p95_ratio'])
    for path in [ref,*[study/(mode+'-A-100-sport') for mode in
                     ['WorldBare','World','Upper','Lower','CoreOnly','Core','Repeat']]]:
        if not (path/'motion.json').exists():continue
        x=np.memmap(path/'belt.raw','<f4','r').reshape(721,-1,3)[:,13348:]
        center=x[:,ids].mean(1)
        expected=(pose@np.r_[center[90],1.])[:,:3]
        np.testing.assert_allclose(expected[90],center[90],atol=1e-4)
        distance=10*np.linalg.norm(center-expected,axis=1)
        peak=max(float(r['edge_p95']) for r in csv.DictReader((path/'shirt-motion.csv').open()) if int(r['step'])>90)
        out.writerow([path.name,*np.round([np.sqrt((interval**2).mean()) for interval in [distance[451:631],distance[631:]]],3),
                      round(float(distance[630]),3),round(peak,4)])
