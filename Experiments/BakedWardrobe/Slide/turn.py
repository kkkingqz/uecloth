"""Alternative construction order: bend each raised shape rather than lifting a bent one."""
import sys
from pathlib import Path
import time
import torch
import numpy as np
from shape import edit, describe, Probe
from model import Model, table, rotate


def turn(p,run,out,k):
    torch.set_num_threads(1)
    m = Model(p,run,k)
    probe = Probe(out,m)
    folder = out/f'{k}_turn_38'
    folder.mkdir()
    upright = np.load(out/f'{k}_raise_0/shapes.npy')
    shapes = [m.bent]
    rows = []
    for i in range(1,9):
        tic = time.monotonic()
        lift = 113*i/8
        base,rot = m.patch(m.skin(m.pose(0,lift)))
        x = upright[i]
        for bend in (19,38):
            pose = m.pose(bend,lift)
            skin = m.skin(pose)
            ref,r = m.patch(skin)
            draft = ref+rotate(x-base,rot.transpose(0,2,1)@r)
            x = edit(m,probe,skin,draft,draft)
            base,rot = ref,r
        row = dict(k=k,bend=bend,lift=lift,**describe(m,probe,skin,x,pose),seconds=round(time.monotonic()-tic,3))
        print(*row.values(),flush=True)
        rows.append(row)
        shapes.append(x)
    table(folder/'keys.csv',rows)
    np.save(folder/'shapes.npy',np.array(shapes))

if __name__=='__main__':
    p,run,out,k = sys.argv[1:]
    turn(Path(p),Path(run),Path(out),k)
