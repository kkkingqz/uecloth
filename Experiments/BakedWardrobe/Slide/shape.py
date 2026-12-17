"""Offline mesh editing of individual shapes with torch.optim.LBFGS.
Fit the same UV coordinates to a posed body with smooth adjoining triangles.
All distance, contact and limits checks are from the existing project tools.
"""
import ctypes as ct
import sys
import time
from pathlib import Path

import numpy as np
import torch

from model import Model, norm, rotate, table


class Probe:
    def __init__(self, out, m):
        self.m = m
        lib = ct.CDLL(str(out/'measure.so'))
        self.closest = lib.closest_planes
        self.closest.argtypes = [ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int]+[ct.c_void_p]*3
        self.closest.restype = None
        self.check = lib.tee_frame
        self.check.argtypes = [ct.c_int]*4+[ct.c_void_p]*4
        self.check.restype = None

    def planes(self, skin, probes):
        q = np.ascontiguousarray(probes.detach().numpy(),dtype='d')
        p = np.empty_like(q)
        n = np.empty_like(q)
        tri = self.m.tri
        assert skin.flags.c_contiguous and skin.dtype==np.float64
        self.closest(len(tri),tri.ctypes.data,skin.ctypes.data,len(q),q.ctypes.data,p.ctypes.data,n.ctypes.data)
        return torch.from_numpy(p),torch.from_numpy(n)

    def test(self, skin, *shirts):
        m = self.m
        raw = np.vstack([skin,*shirts,*([shirts[0]]*(4-len(shirts)))]).astype('f')
        result = np.empty((4,4))
        self.check(len(skin),len(m.shirt),len(m.tri),len(m.g.tri),m.tri.ctypes.data,m.g.tri.ctypes.data,
                   raw.ctypes.data,result.ctypes.data)
        return result[:len(shirts)]


def neighbours(tri):
    links = {}
    for i,t in enumerate(tri):
        for a,b in zip(t,np.roll(t,1)):
            links.setdefault(tuple(sorted([a,b])),[]).append(i)
    return np.array([pair for pair in links.values() if len(pair)==2]).T


def edit(m, probe, skin, target, previous):
    g = m.g
    inv = torch.tensor(g.inv)
    t = torch.tensor(g.tri,dtype=torch.long)
    e = torch.tensor(g.edges,dtype=torch.long)
    left,right = map(torch.tensor,neighbours(g.tri))
    ref = torch.tensor(target)
    x = ref.clone().requires_grad_()
    last = torch.tensor(previous)[t]
    normal_ref = torch.nn.functional.normalize(torch.linalg.cross(last[:,1]-last[:,0],last[:,2]-last[:,0]))
    limit = torch.tensor(g.scale**2)
    cap = torch.tensor(g.cap)
    eye = torch.eye(2)
    def samples():
        return torch.cat((x,x[e].mean(1),x[t].mean(1)))
    for weight in (2.,10.,30.):
        p,normal = probe.planes(skin,samples())
        opt = torch.optim.LBFGS([x],max_iter=80,line_search_fn='strong_wolfe')
        def measure():
            opt.zero_grad()
            tr = x[t]
            grad = inv @ (tr[:,1:]-tr[:,:1])
            gram = grad @ grad.transpose(1,2)
            cross = torch.linalg.cross(grad[:,0],grad[:,1])
            n = torch.nn.functional.normalize(cross)
            gap = ((samples()-p)*normal).sum(1)
            loss = .25*((gram-eye)**2).sum()+.35*((n[left]-n[right])**2).sum()
            loss += 4*torch.relu(.6-(cross*normal_ref).sum(1)).square().sum()
            loss += weight*torch.relu(gram.diagonal(dim1=1,dim2=2)/limit-.96).square().sum()
            length2 = (x[e[:,0]]-x[e[:,1]]).square().sum(1)
            loss += weight*torch.relu(length2/cap.square()-.96).square().sum()
            loss += .025*((x-ref)**2).sum()+40*torch.relu(.43-gap).square().sum()
            loss.backward()
            return loss
        opt.step(measure)
    return x.detach().numpy()


def describe(m,probe,skin,x,pose):
    peak, over, edges = m.g.limits(x)
    hits,folds,mm,_ = probe.test(skin,x)[0]
    cuff,side,hem = m.shifts(pose,skin,x)
    return dict(hits=int(hits),folds=int(folds),depth_mm=round(mm,3),ratio=round(peak,5),
                over=over,edges=edges,cuff_mm=round(cuff,2),side_mm=round(side,2),hem_mm=round(hem,2))


def generate(p,run,out,k,bend,mode):
    torch.set_num_threads(1)
    m = Model(p,run,k)
    probe = Probe(out,m)
    folder = out/f'{k}_{mode}_{bend}'
    folder.mkdir()
    x = m.bent if bend else m.shirt
    base,rot = m.patch(m.skin(m.pose(bend,0)))
    shapes=[x]
    rows=[]
    for i in range(1,9):
        tic = time.monotonic()
        pose = m.pose(bend,113*i/8)
        skin = m.skin(pose)
        ref,r = m.patch(skin)
        draft = ref+rotate(x-base,rot.transpose(0,2,1)@r)
        # Graded art direction in the current torso and upper-arm axes.
        axis, up = m.directions(pose)
        u,_,z = m.g.form.T
        side = np.clip(abs(u)/14,0,1)**2
        torso = np.clip((52-z)/14,0,1)*(1-m.arm)
        if mode=='raise':
            draft += (((8+6*side)*torso)[:,None]*up + 2*m.arm[:,None]*axis)/8
        x = edit(m,probe,skin,draft,x)
        base,rot = ref,r
        row = dict(k=k,bend=bend,lift=113*i/8,**describe(m,probe,skin,x,pose),seconds=round(time.monotonic()-tic,3))
        print(*row.values(),flush=True)
        rows.append(row)
        shapes.append(x)
    table(folder/'keys.csv', rows)
    np.save(folder/'shapes.npy',np.array(shapes))

if __name__=='__main__':
    p,run,out,k,bend,mode = sys.argv[1:]
    generate(Path(p),Path(run),Path(out),k,int(bend),mode)
