"""Sensitivity to the imposed patch and a repeat, S chest only."""
import sys
from pathlib import Path
import numpy as np
from common import source, Patch, length
from series import Inspector, save
from geometry import flux, normal, dot


def main(root,library):
    x,f,*_=source(root,'S')
    p=Patch.load(root/'vellum/S/chest.L.npz')
    with np.load(root/'vellum/S/Reserve.npz') as shell:
        inspector=Inspector(library,shell)
    near=np.isin(f,p.ids).any(axis=1)
    base=x[f]
    n=normal(base)
    rows=[]
    for mode in ('vellum','repeat','center'):
        folder=root/mode/'S/chest.L'
        press=np.load(folder/'press.npy')
        with np.load(folder/'trajectory.npz') as z:
            traj=z['x']
            ids=z['ids']
        if mode=='vellum':
            control=traj
        d=np.zeros_like(x)
        d[ids]=(traj[48,:len(ids)].astype(float)-traj[0,:len(ids)])*1000
        swept=flux(base,d[f])
        outward=swept.clip(min=0)
        counts=inspector.pairs(x,f,[x+d])[0]
        rows.append(dict(mode=mode,locked=np.count_nonzero(press),peak_mm=d[p.ids,1].max(),
            bulge_mm=-d[p.ids,1].min(),inward_cc=-swept.clip(max=0).sum(),balance_cc=swept.sum(),
            local_pct=100*outward[near].sum()/outward.sum(),new_self=counts[2],reserve_pairs=counts[3],
            rotated90=(dot(n,normal((x+d)[f]))<=0).sum(),
            max_from_original_mm=length(traj-control).max()*1000))
    save(root/'probe.csv',rows)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
