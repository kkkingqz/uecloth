"""Frozen worst substep. Reapply only the principal UV projection in float64."""
import csv
import math
from pathlib import Path
import sys

import numpy as np

from measure import read
from samples import strain
from replay import project_sweep


def replay(file):
    cfg,x,tri,uv,*_ = read(file,0)
    n,sub = cfg['columns'],cfg['sub']
    x = x.astype(float)
    rail = cfg['layout']['fixture']=='slide'
    seq = np.fromfile(str(file)+'.0.stages','<f4').reshape(-1,len(x),3).astype(float)
    eps = strain(seq,tri,uv)[0]
    index,face = np.unravel_index(eps.argmax(),eps.shape)
    worst = seq[index]
    inverse = np.fromfile(str(file)+'.0.raw','<f4',len(x),offset=4).astype(float)
    coeff = np.linalg.inv(uv[:,1:]-uv[:,:1]).reshape(-1,4)
    rules = [(*abc,*w) for abc,w in zip(tri.tolist(),coeff.tolist())]
    for mode in (['fixed','sliding'] if rail else ['free']):
        inv = inverse.copy()
        if mode=='fixed':
            inv[-n:] = 0
        inv = inv.tolist()
        points = worst.tolist()
        for passes in range(193):
            if passes in (0,3,12,48,192):
                z = np.array(points)
                peak = 100*(strain(z,tri,uv)[0].max()-1)
                move = np.linalg.norm(z-worst,axis=1).max()*10
                shift = lower = affine = ''
                if rail:
                    shift = (z[-n:,0]-x[-n:,0]).mean()*10
                    t = abs(shift)/120
                    lower = 100*(math.hypot(1+t,1)/math.sqrt(2)-1)
                    affine = 100*(math.hypot(1,t/2)+t/2-1)
                    assert peak+1e-4>=lower
                yield dict(case=file.stem,frame=index//sub+1,substep=index%sub+1,
                           peak_face=face,mode=mode,passes=passes,peak_pct=peak,max_move_mm=move,
                           rail_mm=shift,diagonal_lower_pct=lower,affine_pct=affine)
            if passes==192:
                break
            project_sweep(points,inv,reversed(rules) if passes%2 else rules,1+cfg['cap'])
            if mode=='sliding':
                shift = np.average(np.array(points[-n:])[:,0]-x[-n:,0],weights=1/inverse[-n:])
                points[-n:] = (x[-n:]+[shift,0,0]).tolist()


def summarize(root):
    rows = []
    for pattern in ['pull_+90_16mN_15mm_s04_+0.00_normal_cap10',
                    'pull_+90_16mN_15mm_s04_+0.00_normal_cap10_fast',
                    'slide_+00_16mN_15mm_s04_+0.00_normal_cap10',
                    'slide_-45_04mN_15mm_s04_+0.05_normal_cap10']:
        for law in ['hard','barrier']:
            rows.extend(replay(root/f'{pattern}_{law}.sample'))
    with (root/'limit-replay.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
