"""Use the existing double precision intersection check on both saved poses."""
import argparse
import csv
import ctypes as ct
from pathlib import Path
import sys
import numpy as np


def samples(room,checkpoint,observe,motion):
    with (room/(checkpoint.stem+".bin")).open("rb") as f:
        n,b,m,k = map(int,np.fromfile(f,"<i4",4))
        ref = np.fromfile(f,"<f4",3*n).reshape(-1,3)
        avatar = np.fromfile(f,"<f4",3*b).reshape(-1,3)
        skin = np.fromfile(f,"<i4",3*m).reshape(-1,3)
        cloth = np.fromfile(f,"<i4",3*k).reshape(-1,3)
        uv = np.fromfile(f,"<f4",6*k).reshape(-1,3,2).astype(float)
        assert not f.read(1)
    with checkpoint.open("rb") as f:
        pins = int(np.fromfile(f,"<i4",1)[0])
        f.seek((4+12*1261)*pins,1)
        x = np.fromfile(f,"<f4",3*n).reshape(-1,3)
        depth = np.fromfile(f,"<f4",b)
        body = np.fromfile(f,"<f4",3*b).reshape(-1,3)
        assert not f.read(1)
    skin = np.ascontiguousarray(skin[:,[0,2,1]])
    area = .5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    def frames():
        if motion is None:
            yield "start",0,ref,avatar
            yield "rest",0,x,body
            return
        for name,count in (("walk",40),("lean",26)):
            path = motion/(checkpoint.stem+"."+name)
            if not path.exists():
                continue
            seq = np.memmap(path,"<f4","r").reshape(count,n+b,3)
            for i,frame in enumerate(seq):
                yield name,6*(i+1),frame[:n],frame[n:]
    for phase,step,y,human in frames():
        human = np.ascontiguousarray(human,float)
        data = np.empty(9,float)
        observe(n,b,k,m,1,3*n,y.ctypes.data,cloth.ctypes.data,skin.ctypes.data,
                human.ctypes.data,None,area.ctypes.data,data.ctypes.data)
        grad = np.linalg.inv(uv[:,1:]-uv[:,:1]) @ (y[cloth[:,1:]]-y[cloth[:,:1]])
        stretch = (np.linalg.svd(grad,compute_uv=False)[:,0]-1)*100
        assert np.isfinite(data).all() and np.isfinite(stretch).all()
        yield dict(item=checkpoint.stem,phase=phase,frame=step,contact=int(data[0]),self_pairs=int(data[3]),
                   penetration_mm=round(data[2],3),p95_pct=round(np.percentile(stretch,95),2),
                   max_pct=round(stretch.max(),2),compression_mm=round(float(depth.max()*10),2) if phase=="rest" else "",
                   worst_face=int(data[7]))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("--checkpoints",type=Path)
    p.add_argument("--motion",type=Path)
    args = p.parse_args()
    observe = ct.CDLL(str(args.root/"contacts.so")).observe
    observe.argtypes = [ct.c_int]*6+[ct.c_void_p]*7
    observe.restype = None
    writer = None
    room = args.root/"Room"
    for checkpoint in sorted((args.checkpoints or room).glob("basic_*.start")):
        for row in samples(room,checkpoint,observe,args.motion):
            if writer is None:
                writer = csv.DictWriter(sys.stdout,fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
    assert writer
