"""Evaluate angular distortion, projected area and finite differences on old UE readbacks."""
import hashlib
from pathlib import Path
import subprocess
import sys
import numpy as np
from model import Model, norm, table
from common import tracks


def compare(p,a,o,z,k):
    m=Model(p,a,k)
    rows=[]
    src=o/'turn'/k
    sha=hashlib.sha256()
    with subprocess.Popen(['zstd','-dc',src/'readback.bin.zst'],stdout=subprocess.PIPE) as proc:
        for name,motion,_ in tracks(m.folder,1):
            count=len(motion)
            buf=proc.stdout.read(count*(len(m.rest)+4*len(m.shirt))*12)
            sha.update(buf)
            old=np.frombuffer(buf,'<f4').reshape(count,-1,3)[:,-len(m.shirt):]
            mode=name in ('turn','elbow','walk')
            variants=['prior','compact','local','extra'] if mode else ['prior','mix','fixed','smooth','weave','filtered']
            for variant in variants:
                if variant=='prior':
                    cloth=old.astype(float)
                else:
                    raw=np.memmap(z/variant/k/'readback.bin','<f4','r').reshape(-1,len(m.rest)+4*len(m.shirt),3)
                    start={'stand':0,'bend':61,'arms_up':242,'bend_arms':423,'walk':0,'turn':241,'elbow':422}[name]
                    cloth=raw[start:start+count,-len(m.shirt):].astype(float)
                angles=[]
                areas=[]
                for frame in np.unique(cloth.reshape(count,-1),axis=0):
                    tr=frame.reshape(-1,3)[m.g.tri]
                    d=m.g.inv @ (tr[:,1:]-tr[:,:1])
                    s=(d[:,0]*d[:,1]).sum(1)/np.maximum(norm(d).prod(1),1.e-12)
                    angles.append(np.percentile(np.rad2deg(np.arcsin(abs(s).clip(0,1))),95))
                    areas.append(np.percentile(norm(np.cross(d[:,0],d[:,1])),1))
                accel=10*norm(np.diff(cloth,n=2,axis=0))
                rows.append(dict(body=k,variant=variant,clip=name,max_shear95=round(max(angles),4),
                                 min_area01=round(min(areas),5),diff2_p999_mm=round(np.percentile(accel,99.9),5),
                                 diff2_peak_mm=round(accel.max(),5)))
        assert not proc.stdout.read() and proc.wait()==0
    assert sha.hexdigest()==(src/'readback.sha256').read_text().split()[0]
    table(z/f'{k}_compare.csv',rows)

if __name__=='__main__':
    compare(*map(Path,sys.argv[1:5]),sys.argv[5])
