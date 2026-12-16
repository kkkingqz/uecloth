"""Relative travel of a central rear hem patch on a moving avatar, cm -> mm."""
from pathlib import Path
import argparse
import numpy as np


def travel(room, motion, name):
    with (room/(name+".bin")).open("rb") as f:
        n,b,m,k = map(int,np.fromfile(f,"<i4",4))
        v = np.fromfile(f,"<f4",3*n).reshape(n,3)
        f.seek(12*(b+m),1)
        tri = np.fromfile(f,"<i4",3*k).reshape(k,3)
    with (room/(name+".start")).open("rb") as f:
        p = int(np.fromfile(f,"<i4",1)[0])
        f.seek(p*(4+12*1261),1)
        cloth = np.fromfile(f,"<f4",3*n).reshape(n,3)
        f.seek(4*b,1)
        skin = np.fromfile(f,"<f4",3*b).reshape(b,3)
    seq = np.memmap(motion/(name+".lean"),"<f4","r").reshape(26,n+b,3)
    edges = np.concatenate([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
    e,c = np.unique(np.sort(edges,1),axis=0,return_counts=True)
    rim = np.unique(e[c==1])
    rear = rim[(abs(v[rim,0])<5)&(v[rim,1]>0)&(v[rim,2]<v[:,2].min()+3)]
    assert len(rear)>=3
    # Follow a fixed patch of skin for each hem vertex. Use the current
    # up-axis along the back, subtracting the projected clearance at rest.
    def follow(point):
        d = ((skin-point)**2).sum(1)
        ids = d.argsort()[:6]
        w = 1/(.01+d[ids])
        path = np.vstack([skin[None,ids],seq[:,ids+n]])
        return np.average(path,axis=1,weights=w)
    shifts = []
    for i in rear:
        anchor = follow(cloth[i])
        axis = follow(cloth[i]+[0,0,3])-follow(cloth[i]-[0,0,3])
        axis /= np.linalg.norm(axis,axis=1,keepdims=True)
        z = ((np.vstack([cloth[i],seq[:,i]])-anchor)*axis).sum(1)
        shifts.append((z[1:]-z[0])*10)
    return np.mean(shifts,axis=0),len(rear)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("motion",type=Path)
    args = p.parse_args()
    print("garment,frame,count,rear_mm")
    for key in ("tank","tee","crop"):
        z,count = travel(args.root/"Room",args.motion,"basic_"+key+"_A")
        for i,value in enumerate(z):
            print(key,6*(i+1),count,round(value,3),sep=",")
