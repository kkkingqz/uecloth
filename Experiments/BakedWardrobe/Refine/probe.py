"""Short offline check of the same UV caps at two target clearances."""
from pathlib import Path
import sys
import time
import torch
import numpy as np
from model import Model, norm, table
from shape import Probe, describe, neighbours


def refine(m, probe, skin, start, gap, schedule, local=False, weave=False):
    g=m.g
    t=torch.tensor(g.tri, dtype=torch.long)
    e=torch.tensor(g.edges, dtype=torch.long)
    inv=torch.tensor(g.inv)
    left,right=map(torch.tensor,neighbours(g.tri))
    ref=torch.tensor(start)
    x=ref.clone().requires_grad_()
    orig=ref[t]
    n0=torch.nn.functional.normalize(torch.linalg.cross(orig[:,1]-orig[:,0],orig[:,2]-orig[:,0]))
    limit=torch.tensor(g.scale**2)
    cap=torch.tensor(g.cap**2)
    def samples():
        return torch.cat((x,x[e].mean(1),x[t].mean(1)))
    for weight, reserve, iterations in schedule:
        p,normal=probe.planes(skin,samples())
        opt=torch.optim.LBFGS([x],max_iter=iterations,line_search_fn='strong_wolfe')
        def measure():
            opt.zero_grad()
            tr=x[t]
            grad=inv @ (tr[:,1:]-tr[:,:1])
            cross=torch.linalg.cross(grad[:,0],grad[:,1])
            n=torch.nn.functional.normalize(cross)
            dist=((samples()-p)*normal).sum(1)
            loss=.35*((n-n0)**2 if local else (n[left]-n[right])**2).sum()
            loss+=4*torch.relu(.6-(cross*n0).sum(1)).square().sum()
            loss+=weight*torch.relu(grad.square().sum(2)/limit-reserve**2).square().sum()
            length2=(x[e[:,0]]-x[e[:,1]]).square().sum(1)
            loss+=weight*torch.relu(length2/cap-reserve**2).square().sum()
            loss+=(1. if local else .025)*((x-ref)**2).sum()+40*torch.relu(gap-dist).square().sum()
            if weave:
                # Preserve pattern angles. Discourage collapse without changing rest UV.
                angle=(grad[:,0]*grad[:,1]).sum(1)/torch.linalg.vector_norm(grad,dim=2).prod(1).clamp_min(.01)
                loss+=1.5*angle.square().sum()
                loss+=3*torch.relu(.80-torch.linalg.vector_norm(cross,dim=1)).square().sum()
            loss.backward()
            return loss
        opt.step(measure)
        yield x.detach().numpy().copy()


def trial(p,a,o,z,k):
    torch.set_num_threads(1)
    m=Model(p,a,k)
    probe=Probe(z,m)
    rows=[]
    for i in (6,8):
        pose=m.pose(0,113*i/8)
        skin=m.skin(pose)
        start=np.load(o/f'{k}_raise_0/shapes.npy')[i]
        for gap in (.43,.23):
            tic=time.monotonic()
            for step,shape in enumerate(refine(m,probe,skin,start,gap,[(220,.968,120),(1500,.977,150),(5000,.985,150)])):
                rows.append(dict(body=k,key=i,gap=gap,step=step,**describe(m,probe,skin,shape,pose),
                                 shift95=round(np.percentile(norm(shape-start),95)*10,3),seconds=round(time.monotonic()-tic,2)))
                print(*rows[-1].values(),flush=True)
    table(z/f'{k}_probe.csv',rows)


if __name__=='__main__':
    trial(*map(Path,sys.argv[1:5]),sys.argv[5])
