"""Local inward motion relative to an unloaded trial at the same pose."""
from pathlib import Path
import csv
import sys
import numpy as np

study=Path(sys.argv[1])
with (study/'zones.csv').open('w') as stream:
    writer=csv.writer(stream)
    writer.writerow(['case','frame','region','n','mean_inward_mm','p95_inward_mm','peak_inward_mm','p95_tangent_mm'])
    for directory in sorted(study.iterdir()):
        if not directory.is_dir() or not (directory/'core.raw').exists() or not (directory/'SHA256SUMS').exists():continue
        with (directory/'whole.bin').open('rb') as src:
            n,m=np.fromfile(src,'<i4',2)
            vertices=np.fromfile(src,'<f4',4*n).reshape(n,4)
            tri=np.fromfile(src,'<i4',3*m).reshape(m,3)
        if n!=13348:continue
        labels=[s.split()[0] for s in (directory/'regions.txt').read_text().splitlines()]
        region=np.fromfile(directory/'regions.bin','<f4',offset=8).reshape(n,len(labels)).argmax(1)
        def read(file):
            return np.memmap(directory/file,dtype='<f4',mode='r').reshape(721,-1,3)[:,:n]
        ctrl,loaded=read('control.raw'),read('belt.raw')
        for frame in [90,540,675,720]:
            x=ctrl[frame].astype(float)
            delta=10*(x-loaded[frame])
            a,b,c=x[tri].transpose(1,0,2)
            normal=np.zeros_like(x)
            area=np.cross(b-a,c-a)
            for ids in tri.T: np.add.at(normal,ids,area)
            normal/=np.maximum(1e-12,np.linalg.norm(normal,axis=1,keepdims=True))
            inward=(normal*delta).sum(1)
            along=np.linalg.norm(delta-inward[:,None]*normal,axis=1)
            for k,key in enumerate(labels):
                idx=(region==k)&(vertices[:,3]>0)
                if not idx.any():continue
                d=inward[idx]
                writer.writerow([directory.name,frame,key,len(d),*np.round([d.mean(),np.percentile(d,95),d.max(),np.percentile(along[idx],95)],4)])
