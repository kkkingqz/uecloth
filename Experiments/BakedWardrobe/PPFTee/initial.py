"""P1.3. Keep P1's common rest key and UV. Adjust initial positions only."""
from pathlib import Path
import sys
import numpy as np
import torch
from model import Model, table, norm
from shape import Probe, describe
from common import tracks


def inverse(rest,tri):
    e=rest[tri[:,1:]]-rest[tri[:,:1]]
    return np.linalg.inv(np.linalg.cholesky(e@e.transpose(0,2,1)))


def sigma(x,g,inv):
    return np.linalg.svd(inv@(x[g.tri[:,1:]]-x[g.tri[:,:1]]),compute_uv=False)[:,0]


def adjust(m,probe,key,x):
    g=m.g
    t=torch.tensor(g.tri,dtype=torch.long)
    e=torch.tensor(g.edges,dtype=torch.long)
    uv=torch.tensor(g.inv)
    lim=torch.tensor(g.scale**2)
    cap=torch.tensor(g.cap**2)
    ref=torch.tensor(x)
    inv=torch.tensor(key)
    s=ref.clone().requires_grad_()
    def samples():
        return torch.cat([s,s[t].mean(1),s[e].mean(1)])
    for w in (30,140,550):
        pos,n=probe.planes(m.rest,samples())
        opt=torch.optim.LBFGS([s],max_iter=115,line_search_fn='strong_wolfe')
        def cost():
            opt.zero_grad()
            tri=s[t]
            d=tri[:,1:]-tri[:,:1]
            q=inv@d
            A,B=q.square().sum(2).unbind(1)
            C=(q[:,0]*q[:,1]).sum(1)
            biggest=(A+B+torch.sqrt((A-B)**2+4*C**2+1e-15))/2
            loss=w*torch.relu(biggest/1.275**2-1).square().sum()
            length=(s[e[:,0]]-s[e[:,1]]).square().sum(1)
            loss+=w*torch.relu(length/cap-.976).square().sum()
            loss+=w*torch.relu((uv@d).square().sum(2)/lim-.976).square().sum()
            loss+=80*torch.relu(.23-((samples()-pos)*n).sum(1)).square().sum()
            loss+=(s-ref).square().sum()
            loss.backward()
            return loss
        opt.step(cost)
        yield s.detach().numpy().copy()


def prepare(p,a,v,k):
    torch.set_num_threads(1)
    m=Model(p,a,k)
    probe=Probe(v,m)
    rest=np.load(a/'soft/shared_rest_m.npy').astype(float)*100
    key=inverse(rest,m.g.tri)
    folder=v/k
    folder.mkdir()
    pose=m.pose(0,0)
    rows=[]
    def inspect(label,x):
        row=dict(body=k,start=label,**describe(m,probe,m.rest,x,pose),
                 principal=round(sigma(x,m.g,key).max(),7),
                 delta95=round(np.percentile(norm(x-m.shirt),95)*10,4),
                 delta_max=round(norm(x-m.shirt).max()*10,4))
        rows.append(row)
        print(*row.values(),flush=True)
    seed=np.load(a/'soft'/k/'compressed.npz')['start']
    inspect('pre_blender',seed)
    inspect('P1',m.shirt)
    for i,fitted in enumerate(adjust(m,probe,key,m.shirt)):
        inspect('fit'+str(i),fitted)
    table(folder/'start.csv',rows)
    motion=np.load(m.folder/'arms_up.npz')['transform_cm']
    path=np.stack([m.skin(pose) for pose in motion])
    np.testing.assert_allclose(path[0],m.rest,atol=1.e-6)
    np.savez(folder/'input.npz',start=fitted*.01,original=m.shirt*.01,rest=rest*.01,tri=m.g.tri,
             body=path*.01,faces=m.tri)
    assert not any(rows[-1][s] for s in ['over','edges','hits','folds']) and rows[-1]['principal']<1.30

if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:4]),sys.argv[4])
