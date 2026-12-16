"""Localize peak change. Include every unique edge touching each zone, both signs."""
from pathlib import Path
import sys
import numpy as np
from prepare import ids,zones,modes
from geometry import read
from measure import norm,table

rows=[]
first,second,out=map(Path,sys.argv[1:])
for k in ids:
    for support,d in enumerate((first,second)):
        s=np.load(d/(k+'.npz'))
        pose=read(d,k,'pose')
        field=read(d,k,'full')
        g=np.load(d/(k+'_geometry.npy'))[:,modes.index('full'),5]
        mask=np.zeros((len(s['rest']),7))
        mask[s['active']]=s['mask']
        faces=s['faces']
        edges=np.unique(np.sort(np.stack((faces,np.roll(faces,-1,axis=1)),axis=2).reshape(-1,2)),axis=0)
        i,j=edges.T
        peak=0
        for zone,name in enumerate(zones):
            sel=(mask[i,zone]+mask[j,zone])>0
            a,b=i[sel],j[sel]
            v=np.zeros((len(s['rest']),3),'f')
            def strain(f):
                v[s['active']]=field[f]
                x=pose[f]
                ref=norm(x[a].astype(float)-x[b])
                return (norm((x[a]+v[a]).astype(float)-(x[b]+v[b]))/ref-1)*100,ref
            # All zones at the same peak plus the upper arm during flexion.
            for phase,frames in [('maximum',[g.argmax()])]+([('flex',range(300,577))] if name=='arm.L' else []):
                f=max(frames,key=lambda f:abs(strain(f)[0]).max())
                q,ref=strain(f)
                h=abs(q).argmax()
                peak=max(peak,abs(q[h]))
                rows.append(dict(figure=k,support=support,zone=name,phase=phase,frame=int(f),
                         edges=len(q),abs_p95_pct=np.percentile(abs(q),95),min_pct=q.min(),max_pct=q.max(),
                         edge_a=int(a[h]),edge_b=int(b[h]),length_mm=ref[h]*10,change_mm=ref[h]*q[h]/10))
        assert abs(peak-g.max()*100)<1e-6
table(out,rows)
