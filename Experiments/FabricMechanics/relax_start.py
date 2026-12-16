"""One offline contrast. Approximate clearance by fixed tangent planes, then
check actual geometry separately. All lengths are in cm."""
from pathlib import Path

import numpy as np


def edges(tri, uv):
    links = {}
    for k, face in enumerate(tri):
        for j in range(3):
            key = tuple(sorted([face[j],face[j-1]]))
            length = np.linalg.norm(uv[k,j]-uv[k,j-1])
            links.setdefault(key,[]).append((k,length))
    assert all(len(rows) in (1,2) for rows in links.values())
    pairs = [[i for i,_ in rows] for rows in links.values() if len(rows)==2]
    lengths = [np.mean([d for _,d in rows]) for rows in links.values()]
    return np.array(list(links)), np.array(lengths), np.array(pairs)


def relax(folder: Path):
    import torch
    torch.set_num_threads(1)
    data = np.load(folder/'rest.npz')
    planes = np.load(folder/'planes.npz')
    tri = data['tri'].astype(int)
    edge, rest, pair = edges(tri,data['uv'])
    rest = torch.tensor(rest)
    base = torch.tensor(np.load(folder/'starts.npz')['broad'])
    free = torch.tensor(~data['pin'])[:,None]
    points = torch.tensor(planes['points'])
    normals = torch.tensor(planes['normals'])
    delta = torch.zeros_like(base,requires_grad=True)
    solver = torch.optim.LBFGS([delta],max_iter=240,line_search_fn='strong_wolfe')

    def objective():
        solver.zero_grad()
        x = base+free*delta
        t = x[tri]
        e = x[edge[:,1]]-x[edge[:,0]]
        length = (torch.linalg.vector_norm(e,dim=1)-rest).square().sum()
        n = torch.linalg.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        n = torch.nn.functional.normalize(n)
        turn = 1-(n[pair[:,0]]*n[pair[:,1]]).sum(dim=1)
        bend = torch.relu(turn-.5).square().sum()
        gap = ((torch.cat([x,t.mean(dim=1)])-points)*normals).sum(dim=1)
        contact = torch.relu(.44-gap).square().sum()
        loss = length+.08*bend+contact+.001*delta.square().sum()
        loss.backward()
        return loss

    initial = solver.step(objective)
    print('offline loss',initial.item(),objective().item())
    return (base+free*delta).detach().numpy()
