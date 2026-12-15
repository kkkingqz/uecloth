"""Locate persistent garment intersections by panel and distance from the wrist end."""
import sys,runpy
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
rows=[]
for mode in ('AcceptedExtra','ContactExtra','Firm','Repeat'):
    for p in sorted(Path((root/(mode+'.path')).read_text().strip()).glob('Hold-*')):
        if not (p/'belt.raw').exists() or not (p/'hits.csv').exists():continue
        hits=np.loadtxt(p/'hits.csv',delimiter=',',dtype=int).reshape(-1,3)
        assert hits[-1,0]==390
        g=np.load(p/'shirt.npz')
        parts=g['part']
        pieces=g['pieces']
        end=np.zeros(len(parts),bool)
        for ix,key in enumerate(pieces):
            if ix%3==0:continue
            chart=g[key]
            u=g['flat'][chart].mean(1)
            # Use the last fifth of the sleeve, measured along its sewing grid.
            finish=chart[-9:] if abs(u[-1,0])>abs(u[0,0]) else chart[:9]
            end|=(parts==ix)&np.isin(g['tri'],finish).all(1)
        for key,cond in [('cross',(hits[:,1]<26692)&(hits[:,2]>=26692)),('fold',hits[:,1]>=26692)]:
            times,i,j=hits[cond].T
            panel=j-26692
            which=parts[panel]
            cuff=end[panel]
            if key=='fold':cuff|=end[i-26692]
            rows.append(dict(mode=mode,width=p.name.split('-')[2],type=key,pairs=len(j),
                    frames=len(np.unique(times)),first=times.min() if len(j) else '',peak_frame_pairs=np.bincount(times,minlength=391).max(),
                    either_distal=cuff.sum(),last_s_pairs=(times>330).sum(),last_frame_pairs=(times==390).sum(),
                    **{name:int((which==k).sum()) for k,name in enumerate(pieces)}))
table(root/'zones.csv',rows)
