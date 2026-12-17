"""Two more extreme shapes to combine a positive torso turn with signed arm swing."""
import sys
from pathlib import Path
import numpy as np
import torch
from model import Model, rotate, norm, table
from common import tracks
from fixture import combined
from probe import refine
from shape import describe, Probe, edit


def joint(p,a,z,k,label='joint'):
    torch.set_num_threads(1)
    m=Model(p,a,k)
    probe=Probe(z,m)
    folder=z/label/k
    folder.mkdir(parents=True,exist_ok=True)
    clips={name:v for name,v,_ in tracks(m.folder,1)}
    walk=clips['walk']
    end=np.repeat(clips['turn'][90:91],181,axis=0)
    poses,_=combined(walk,end)
    delta=np.load(z/'compact'/k/'offsets.npy')
    delta[:,1,4]=delta[:,1,8]
    rows=[]
    peak=delta[:,1,4].copy()
    anchor=m.patch(m.skin(end[0]))
    clean=anchor[0]+rotate(peak,anchor[1])
    keys=[(45,0),(75,8)]
    if label=='center':
        keys.append((90,4))
    for frame,col in keys:
        pose=poses[frame]
        skin=m.skin(pose)
        base,r=m.patch(skin)
        start=base+rotate(peak+delta[:,0,col],r)
        draft=start
        if label=='center' and probe.test(skin,start)[0,1]:
            draft=edit(m,probe,skin,start,clean+(pose[0,:,3]-end[0,0,:,3]))
        for x in refine(m,probe,skin,draft,.19,[(90,.975,90),(300,.981,90)],True):
            pass
        delta[:,1,col]=rotate(x-base,r.transpose(0,2,1))
        row=dict(body=k,col=col,**describe(m,probe,skin,x,pose),shift_max=round(norm(x-start).max()*10,4))
        print(*row.values(),flush=True)
        rows.append(row)
    for side in (1,-1):
        for i in (1,2,3):
            delta[:,1,4+side*i]=(1-i/4)*delta[:,1,4]+(i/4)*delta[:,1,4+side*4]
    table(folder/'corners.csv',rows)
    np.save(folder/'offsets.npy',delta)

if __name__=='__main__':
    joint(*map(Path,sys.argv[1:4]),*sys.argv[4:])
