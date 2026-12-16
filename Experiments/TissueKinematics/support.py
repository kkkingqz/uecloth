"""Change only the distal upper-arm transfer weights of the existing record."""
from pathlib import Path
import numpy as np
import sys,shutil,csv
from prepare import smooth,ids,unit,sha

src,d=map(Path,sys.argv[1:])
for key in ('trajectory.csv','figures.txt','markers.csv','settings.json'):
    shutil.copy(src/key,d)
rows=list(csv.DictReader((d/'markers.csv').open()))
for name in ids:
    s=dict(np.load(src/(name+'.npz')))
    labels=list(s['labels'])
    points=s['rest'][s['active']]
    for side,j in [('L',3),('R',4)]:
        a,b=[s['heads'][labels.index(bone+'01.'+side)].astype(float) for bone in ('upperarm','lowerarm')]
        u=unit(b-a)
        length=np.linalg.norm(b-a)
        along=(points-a)@u
        sel=(abs(along/length-.5)<.1)&(s['mask'][:,j]>.5)
        diameter=2*np.median(np.linalg.norm(points[sel]-a-along[sel,None]*u,axis=1))
        assert 0<diameter<length*.5
        scale=smooth((length-along-diameter)/(.5*length-diameter))
        s['mask'][:,j]*=scale
        row=next(r for r in rows if r['figure']==name and r['zone']=='arm.'+side)
        row['weight']=s['mask'][np.searchsorted(s['active'],int(row['vertex'])),j]
        print(name,side,'diameter',round(diameter,3),'length',round(length,3),'marker',row['weight'])
    np.savez(d/(name+'.npz'),**s)
    n=len(s['rest'])
    start=20+24*n+72*n+12*len(s['faces'])+4*len(s['active'])
    raw=bytearray((src/(name+'.input')).read_bytes())
    assert bytes(raw[start:start+s['mask'].nbytes])==np.load(src/(name+'.npz'))['mask'].tobytes()
    raw[start:start+s['mask'].nbytes]=s['mask'].tobytes()
    (d/(name+'.input')).write_bytes(raw)
with (d/'markers.csv').open('w') as f:
    w=csv.DictWriter(f,rows[0],lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
