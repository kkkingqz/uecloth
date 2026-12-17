"""Verify opening winding for the new keys and UE's interpolated lift and combination."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model import Model,table
from common import tracks
from start import wrapped

def check(p,a,o,k):
    m=Model(p,a,k)
    rows=[]
    for order,bend in [('raise',0),('raise',38),('turn',38),('unforced',0)]:
        for i,x in enumerate(np.load(o/f'{k}_{order}_{bend}/shapes.npy')):
            ok=wrapped(m.g,x,m.joints(m.pose(bend,113*i/8)))
            rows.append(dict(body=k,order=order,source=f'key{bend}',frame=i,wrapped=int(ok)))
    for order in ('raise','turn'):
        raw=np.memmap(o/order/k/'readback.bin','<f4','r').reshape(1207,-1,3)
        j=0
        for name,poses,_ in tracks(m.folder,1):
            if name in ('arms_up','bend_arms'):
                for i,pose in enumerate(poses):
                    x=raw[j+i,-len(m.shirt):]
                    ok=wrapped(m.g,x,m.joints(pose))
                    rows.append(dict(body=k,order=order,source=name,frame=i,wrapped=int(ok)))
            j+=len(poses)
    table(o/f'{k}_openings.csv',rows)
    print(k,len(rows),sum(1-r['wrapped'] for r in rows),flush=True)

if __name__=='__main__':
    p,a,o=map(Path,sys.argv[sys.argv.index('--')+1:])
    for k in 'BST':
        check(p,a,o,k)
