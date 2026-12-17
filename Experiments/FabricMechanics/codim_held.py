"""Relax the inside of feasible prescribed panels with both edges held."""
from pathlib import Path
import sys
import numpy as np

from codim_suite import Panel, scenes, affine, LAWS, metrics, admissible, write_csv, ex


def held(panel,cut,law,folder):
    m,a = panel.scene
    mm = 24.18 if cut=='straight' else 12.35
    x = affine(a,mm)
    z = (x[0,2]-x[:,2])/.12
    E,grad,_ = panel.pose(law,x)
    if not np.isfinite(E):
        return None
    start = x.copy()
    x[:,1] += 5e-5*np.sin(np.pi*z)
    flags = panel.args[-1].copy()
    flags[flags==2] = 3
    x[flags!=0] = start[flags!=0]
    ex.require(np.isfinite(panel.pose(law,x)[0]),'infeasible seed')
    # The derivative along the affine family is not a static rail reaction.
    row = dict(cut=cut,law=law,mm=mm,affine_mN=1e3*z@grad[:,0])
    n = 400
    trace = np.zeros((n,5))
    path = np.zeros((n+1,*x.shape))
    path[0] = x
    bad = panel.lib.run_panel(*panel.args[:-1],flags,*LAWS[law],n,.025,
                              np.zeros(n),path,trace)
    ex.require(not bad, f'{cut} {law} step {bad} {panel.lib.last_error()}')
    np.testing.assert_array_equal(path[:,flags!=0]-start[flags!=0],0.)
    p,u,v,eu,ev,s = metrics(a,path)
    ex.require(admissible(law,p,eu,ev,s).all(), 'limit violation during relaxation')
    last,g,_ = panel.pose(law,path[-1])
    free = np.linalg.norm(g[flags==0],axis=1).max()
    reaction = 1e3*g[a['rail'],0].sum()
    row.update(held_mN=reaction,free_residual_N=free,
               imbalance_mN=reaction+1e3*g[a['pins'],0].sum(),
               start_energy_J=E,final_energy_J=last,
               principal_pct=p[-1].max()*100,abs_E11=eu[-1].max(),
               abs_E22=ev[-1].max(),abs_E12=s[-1].max(),
               normal_mm=1e3*abs(path[-1,:,1]-start[:,1]).max(),
               max_iters=int(trace[:,0].max()),rejections=int(trace[:,3].sum()))
    folder.mkdir(parents=True)
    np.savez_compressed(folder/'data.npz',position_m=path,trace=trace,time_s=np.arange(n+1)*.025)
    print(row,flush=True)
    return row


def main(suite,out):
    rows=[]
    for cut,scene in scenes(suite):
        panel = Panel(out/'panel.so',scene)
        for law in LAWS:
            folder = out/'held'/f'{law}_held__{scene[0]["name"]}'
            row = held(panel,cut,law,folder)
            if row:
                rows.append(row)
    write_csv(out/'held.csv',rows)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
