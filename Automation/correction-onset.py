"""Inspect a newly pierced cloth face when all new skin intersections share a vertex."""
import csv,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
out=[]
for path in sorted(root.glob('Rate*/*.path')):
    base=Path(path.read_text().strip())
    for name in (base/'inputs.txt').read_text().splitlines():
        p=base/name.split()[0]
        def contacts(tag):
            by_time={}
            with (p/(tag+'-hits.csv')).open() as stream:
                for line in stream:
                    t,i,j=map(int,line.split(','))
                    if i<26692<=j:by_time.setdefault(t,[]).append((i,j-26692))
            return by_time
        entry=contacts('inner-in')
        for t,pairs in contacts('inner-out').items():
            if t in entry:continue
            skin=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
            cloth=np.load(p/'shirt.npz')['faces']
            for face in sorted({j for _,j in pairs}):
                faces=[i for i,j in pairs if j==face]
                shared=set.intersection(*(set(skin[i]) for i in faces))
                if len(shared)!=1:continue
                point=shared.pop()
                row=dict(case=p.name,frame=t//4+1,phase=t%4+1,skin_vertex=point,cloth_face=face,pairs=len(faces))
                for tag in ('in','out'):
                    x=np.memmap(p/f'inner-{tag}.raw','<f4','r').reshape(-1,18608,3)[t].astype(float)
                    a,b,c=x[13348+cloth[face]]
                    normal=np.cross(b-a,c-a)
                    normal/=np.linalg.norm(normal)
                    u,v=np.linalg.lstsq(np.stack([b-a,c-a],axis=1),x[point]-a,rcond=None)[0]
                    row[tag+'_inside']=int(min(u,v,1-u-v)>=0)
                    row[tag+'_signed_mm']=round(10*float((x[point]-a)@normal),7)
                out.append(row)
with (root/'onset.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=['case','frame','phase','skin_vertex','cloth_face','pairs','in_inside','in_signed_mm','out_inside','out_signed_mm'],lineterminator='\n')
    w.writeheader()
    w.writerows(out)
