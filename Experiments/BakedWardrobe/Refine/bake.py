"""Offline follow-up edits to P1.1. Store no per-frame vertex positions for playback."""
from pathlib import Path
import sys,time
import numpy as np
import torch
from model import Model, norm, rotate, table
from common import skinner, tracks
from shape import Probe, describe
from probe import refine
from fixture import FRAMES


def body(p,a,z,k,label):
    m=Model(p,a,k)
    if label=='smooth':
        m.rest=np.load(z/f'{k}_smooth.npy')
        m.skin=skinner(m.top,m.rest)
        m.center=(m.weights*m.rest[m.ids]).sum(1)
        m.left=((m.rest[m.ids]-m.center[:,None])*m.weights).transpose(0,2,1)
    return m


def prepare(p,a,o,z,k,label):
    torch.set_num_threads(1)
    m=body(p,a,z,k,label)
    probe=Probe(z,m)
    folder=z/label/k
    folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    offsets=np.zeros((len(m.shirt),2,9,3))

    def bake(pose,source,r,i,group):
        tic=time.monotonic()
        skin=m.skin(pose)
        base,rot=m.patch(skin)
        shirt=source
        if m.g.limits(source)[0]>1 or probe.test(skin,source)[0,0]>0:
            local=label=='local'
            schedule=[(90,.975,90),(300,.981,90)] if local else [(90,.963,110),(120,.965,110)]
            gap=.19 if local else .33
            if label=='weave':
                gap=.37
                schedule=[(65,.962,110),(80,.967,110)]
            for shirt in refine(m,probe,skin,source,gap,schedule,local,label=='weave'):
                pass
        offsets[:,r,i]=rotate(shirt-base,rot.transpose(0,2,1))
        data=dict(body=k,variant=label,group=group,row=r,column=i,**describe(m,probe,skin,shirt,pose),
                  delta95=round(np.percentile(norm(shirt-source),95)*10,3),seconds=round(time.monotonic()-tic,3))
        rows.append(data)
        print(*data.values(),flush=True)

    if label in ('fixed','smooth','weave'):
        for row,(bend,name) in enumerate(((0,'raise'),(38,'turn'))):
            old=np.load(o/f'{k}_{name}_{bend}/shapes.npy')
            for i,source in enumerate(old):
                bake(m.pose(bend,113*i/8),source,row,i,'lift')
        offsets[:,0,0]=0
    else:
        # Signed swing and the other two motions use separate halves of each row.
        clips={clip:poses for clip,poses,_ in tracks(m.folder,1)}
        for name,times in FRAMES.items():
            for j,frame in enumerate(times):
                pose=clips[name][frame]
                base,_=m.patch(m.skin(pose))
                col=4+(-1 if (name=='walk' and j<4) or name=='elbow' else 1)*(1+j%4)
                bake(pose,base,int(name!='walk'),col,name)
    table(folder/'keys.csv',rows)
    np.save(folder/'offsets.npy',offsets)


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:5]),*sys.argv[5:])
