"""Measure displacement at the centre of each patch and triangle crossings per frame."""
from pathlib import Path
import sys, csv, subprocess
import numpy as np

root=Path(sys.argv[1]).resolve()
subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=root,check=True)
subprocess.run(['g++','-std=c++17','-O3','-fopenmp',str(Path(__file__).with_name('sleeve-intersections.cpp')),
                '-o',str(root/'intersections')],check=True)
with (root/'pairs.csv').open('w') as f:
    subprocess.run(['./intersections','--zones',*(p.name for p in sorted(root.glob('region*-drive*.f32')))],
                   stdout=f,cwd=root,check=True)
hits={}
for name,*values in csv.reader((root/'pairs.csv').open()):
    hits.setdefault(name,[]).append(list(map(int,values)))
zones=['arm','forearm','thigh','waist','abdomen']
def length(r):
    return np.linalg.norm(r-np.roll(r,1,axis=-2),axis=-1).sum(axis=-1)
def radius(r):
    return np.linalg.norm(r[...,:2],axis=-1)
rows=[]
for index,zone in enumerate(zones):
    for drive in [0,55,74,90]:
        name=f'region{index}-drive{drive}.f32'
        pos=np.fromfile(root/name,'<f4').astype(float).reshape(421,18,-1,3)*10
        assert np.isfinite(pos).all()
        assert np.max(np.abs(pos[:,[0,12]]-pos[0,[0,12]]))<.001
        events=np.array(hits[name])
        assert events.shape==(421,3)
        delta=radius(pos[0,:13])-radius(pos[:,:13])
        depth=delta[:,6].mean(1)
        drift=pos[:,13:,:,2].mean((1,2))
        total=length(pos[0,6])
        row=dict(zone=zone,drive=drive,skin_mm=total,contact_frames=sum(events[:,0]>0),
                 cuff_self=sum(events[:,1]>0),skin_self=sum(events[:,2]>0),
                 first_mm=depth[60],medium_mm=depth[150],tight_mm=depth[240],peak_mm=delta[240,6].max(),
                 loose_mm=depth[330],return_mm=depth[420],drift_mm=abs(drift).max(),
                 fitted_mm=length(pos[240,15]),change_mm=depth[420]-depth[60])
        rows.append(row)
        print(zone,drive,*[round(float(row[k]),2) for k in list(row)[3:]])
with (root/'summary.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=rows[0])
    w.writeheader()
    w.writerows(rows)
