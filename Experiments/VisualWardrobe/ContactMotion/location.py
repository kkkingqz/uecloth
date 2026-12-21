"""On S, distinguish a changed pair at a known contact from a new location."""
import ctypes as ct
from pathlib import Path
import sys
import copy
import numpy as np
from layers import Data, Pose, lab, advance, cap, gentle, state, refit, dot, save
from trace import schedule
sys.path.insert(0,str(lab/'TissueMotion'))
from check_contacts import groups


def main(directory,library,*args):
    data=Data('S',*args)
    f=data.f
    zones=groups(np.load(args[2]/'S/rig.npz'),f)
    scan=ct.CDLL(str(library)).touches
    scan.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p]
    scan.restype=ct.c_int
    def contacts(y):
        out=np.empty((8192,2),'i')
        assert y.flags.c_contiguous and y.dtype==float
        n=scan(len(f),f.ctypes.data,y.ctypes.data,len(out),out.ctypes.data)
        assert n<=len(out)
        return set(map(tuple,out[:n]))

    shots=data.read('fast')
    pos=held=0.
    rows=[]
    for i,s in enumerate(shots):
        target,load=schedule(i,len(shots))
        held=advance(pos,held,target,load,4.)
        pos=target
        if i not in (16,17,18,64,68,103):
            continue
        pose=Pose(data,s)
        x=pose.x
        p=pose.patch('overlap',target-held)
        ids=p.ids
        for name,raw in [('wide',pose.base),('mild',gentle(pose.base))]:
            d=cap(raw,pose.gap)
            before=contacts(x+d)
            old=set(v for pair in before for v in pair)
            near=np.zeros(len(x),bool)
            near[f[list(old)]]=True
            nearby=near[f].any(1)
            for kind in ('attenuation','carry','pressure','all'):
                dyn=state(d,p,load,'broad')
                y=x+dyn
                drag=held if kind in ('all','carry') else 0.
                axial=(drag*p.carry)[:,None]*p.travel
                if kind in ('pressure','all'):
                    a=copy.copy(p)
                    a.limit=np.minimum(p.limit,np.maximum(0,p.limit+dot(dyn[ids]+axial,p.axis)))
                    delta=refit(a,y,data.ins,15*load,drag)[0]
                else:
                    delta=axial
                y[ids]+=delta
                after=contacts(y)
                new=after-before
                hip=sum({zones[a],zones[b]}=={1,2} for a,b in new)
                old_patch=sum(nearby[a] and nearby[b] for a,b in new)
                rows.append(dict(body='S',frame=i,mode=name,component=kind,reference=len(before),
                                 current=len(after),new=len(new),lost=len(before-after),
                                 hip=hip,other=len(new)-hip,both_near_previous=old_patch))
    save(directory/'location.csv',rows)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
