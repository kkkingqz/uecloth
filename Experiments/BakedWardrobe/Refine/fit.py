"""Compare the clearance tradeoff and a smoothed, bounded rest compression."""
from pathlib import Path
import sys
import numpy as np
import torch
from model import Model, norm, table
from common import skinner
from shape import Probe, describe
from probe import refine

def smooth(m,deep):
    v=m.rest
    # Smooth the extra vector, not the vertices, and stay within the local increment.
    d=deep-v
    cap=norm(d)
    a,b=np.concatenate([m.tri[:,[i,i-1]] for i in range(3)]).T
    n=np.maximum(1,np.bincount(a,minlength=len(v)))[:,None]
    for _ in range(6):
        mean=np.stack([np.bincount(a,weights=q[b],minlength=len(v)) for q in d.T],1)/n
        d=.5*(d+mean)
    return v+d*np.minimum(1,cap/np.maximum(norm(d),1.e-12))[:,None]

def study(p,a,o,z,k):
    torch.set_num_threads(1)
    m=Model(p,a,k)
    probe=Probe(z,m)
    soft=smooth(m,np.load(z/f'{k}_deep.npy'))
    np.save(z/f'{k}_smooth.npy',soft)
    rows=[]
    for label,rest in [('fixed',m.rest),('smooth',soft)]:
        move=skinner(m.top,rest)
        for i in (8,6):
            pose=m.pose(0,113*i/8)
            skin=move(pose)
            x=np.load(o/f'{k}_raise_0/shapes.npy')[i]
            for variant in ('same','sides'):
                guide=x.copy()
                if variant=='sides':
                    u,y,h=m.g.form.T
                    center=np.clip(1-abs(u)/15,0,1)
                    guide[:,2]+=(1-5*center)*np.clip((48-h)/12,0,1)*np.clip((h-16)/12,0,1)
                for j,r in enumerate(refine(m,probe,skin,guide,.24,[(120,.97,160),(350,.985,150)])):
                    data=dict(body=k,skin=label,key=i,variant=variant,step=j,**describe(m,probe,skin,r,pose),
                              shift95=round(np.percentile(norm(r-x),95)*10,3))
                    rows.append(data)
                    print(*data.values(),flush=True)
    table(z/f'{k}_target.csv',rows)

if __name__=='__main__':
    study(*map(Path,sys.argv[1:5]),sys.argv[5])
