"""Embed the fixed P0 metric in one 3D rest key. No avatar is used in this fit."""
from pathlib import Path
import sys
import numpy as np
import torch

p, out = map(Path, sys.argv[1:])
g = np.load(p/'patterns/G1.npz')
tri = g['faces'].astype(int)
uv = g['rest_uv_cm'].astype(float)
form = torch.from_numpy(g['form_cm'].astype(float))
inv = torch.tensor(np.linalg.inv(uv[:, 1:]))
# Approximate mutually incompatible per-face rest coordinates in a welded mesh.
# Start on the original form and regularize the variation of the displacement.
x = form.clone().requires_grad_()
opt = torch.optim.LBFGS([x], max_iter=340, line_search_fn='strong_wolfe')
def objective():
    opt.zero_grad()
    edge = x[tri[:, 1:]]-x[tri[:, :1]]
    grad = inv @ edge
    change = edge-(form[tri[:, 1:]]-form[tri[:, :1]])
    loss = ((grad @ grad.transpose(1, 2)-torch.eye(2))**2).sum()+.003*(change**2).sum()
    loss.backward()
    return loss
opt.step(objective)
np.save(out/'shared_rest_m.npy', (x.detach().numpy()*.01).astype('f'))
for name, v in [('form', form.numpy()), ('key', np.load(out/'shared_rest_m.npy').astype(float)*100)]:
    edges = lambda z: np.linalg.norm(z-np.roll(z, 1, 1), axis=2)
    print(name, 'absolute relative edge error, median / p95 / max (%)',
          np.percentile(abs(edges(v[tri])/edges(uv)-1)*100, [50,95,100]))
