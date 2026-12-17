"""Disentangle P0's locked step and arm phase. Measure the uncorrected patch."""
from pathlib import Path
import sys
import numpy as np
from model import Model, table
from common import tracks
from fixture import combined


def isolate(p,a,z,k):
    m=Model(p,a,k)
    g=m.g
    clips={name:v for name,v,_ in tracks(m.folder,1)}
    lower=np.array([name.startswith(('upperleg','lowerleg','foot','toe')) for name in m.labels])
    center=g.form[g.tri].mean(axis=1)
    rows=[]
    for mode in ('walk','arms_only','legs_only'):
        poses=clips['walk'].copy()
        if mode!='walk':
            mask=lower if mode=='arms_only' else ~lower
            poses[:,mask]=poses[:,:1]
        for label,seq in [('straight',poses),('turn',combined(poses,clips['turn'])[0])]:
            peaks=[]
            for pose in seq:
                shirt=m.patch(m.skin(pose))[0]
                r=(g.stretch(shirt)/g.scale).max(1)
                peaks.append([m.g.limits(shirt)[0],r[center[:,2]<20].max(),r[center[:,2]>=20].max()])
            q=np.array(peaks)
            row=dict(body=k,mode=mode,posture=label,frames=len(q),over=int((q[:,0]>1).sum()),
                     ratio=round(q[:,0].max(),6),hem=round(q[:,1].max(),6),above=round(q[:,2].max(),6))
            rows.append(row)
            print(*row.values(),flush=True)
    table(z/f'{k}_isolate.csv',rows)

if __name__=='__main__':
    isolate(*map(Path,sys.argv[1:4]),sys.argv[4])
