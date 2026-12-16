"""Endpoint areas and signed volume loss. No displaced-volume correction."""
from pathlib import Path
import sys,csv
import numpy as np
from analyze import load,skin,trace,norm
from validate import rows
main,depth,out=map(Path,sys.argv[1:4])

def volume(v,t):
    a,b,c=v[t].astype(float).transpose(1,0,2)
    return (a*np.cross(b,c)).sum()/6

def measure(d):
    selected={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    loaded=None
    for key,m,label in rows(d):
        if loaded!=key:
            g=load(d,key,selected[key])
            t=g['faces']
            t=t[(g['caps'][0][t]>0).any(1)]
            a,b,c=g['body'][t].astype(float).transpose(1,0,2)
            area=norm(np.cross(b-a,c-a))*.5
            original=volume(g['body'],t)
            loaded=key
        x,z=trace(d,key,m,label)
        assert len(x)==331
        end=z[-1] if m!='0' else np.zeros(len(g['body']))
        cap=g['caps'][int(m in ('2','3'))]
        removed=original-volume(skin(g,z[-1]),t)
        surface=area[(end[t].mean(1)>.3)].sum()
        sat=((end==cap)&(cap>0)).sum()
        yield dict(label=label,case=selected[key]['case'],start=selected[key]['mode'],mode=m,rep=label[-1],
                   volume_ml=round(removed,5),above_3mm_cm2=round(surface,5),at_cap=int(sat))
with (out/'volume.csv').open('w') as f:
    writer=None
    for d in [main,depth]:
        for r in measure(d):
            if not writer:
                writer=csv.DictWriter(f,list(r),lineterminator='\n')
                writer.writeheader()
            writer.writerow(r)
