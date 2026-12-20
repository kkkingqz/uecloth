"""Sample full surfaces around changes in support, direction, speed and discontinuity."""
import ctypes as ct
from pathlib import Path
import sys

import numpy as np
from feed import Layers
from motion import correction, skin_matrix, column
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import save
from check_contacts import groups
from stream import slices


def scan(out,rigs):
    lib=ct.CDLL(str(out/'contacts.so'))
    ptr=ct.c_void_p
    f=lib.inspect
    f.argtypes=[ct.c_int]*3+[ptr,ptr,ct.c_int,ct.c_int,ptr,ptr,ptr,ptr,ptr]
    f.restype=None
    rows=[]
    for b in 'SBT':
        rig=dict(np.load(rigs/b/'rig.npz'))
        guard=dict(np.load(rigs/b/'Reserve.npz'))
        reader=Layers(out/'parts',b,out/'parts-run')
        shell=skin_matrix(dict(vertices_cm=guard['v']/10,indices=guard['indices'],
                               weights=guard['weights'],labels=rig['labels']))
        fix=correction(guard['v'],rig)
        faces=np.ascontiguousarray(rig['faces'],'i')
        inner=np.ascontiguousarray(guard['f'],'i')
        group=groups(rig,faces)
        chosen=[(name,i) for name,s,_ in slices(out) for i in [(s.start+s.stop)//2,s.stop-1]]
        for k in range(0,len(chosen),6):
            group6=chosen[k:k+6]
            shot=reader.data[[i for name,i in group6]]
            base=np.ascontiguousarray(shot['base'],float)*10
            core=np.ascontiguousarray([fix(shell@column(t)*10,t) for t in shot['m'].astype(float)])
            for j,name in enumerate(['gravity','spring']):
                surface=base.copy()
                surface[:,reader.ids]+=shot['layers'][:,j].astype(float)*10
                totals=np.zeros((len(shot),9),'i')
                assert all(x.flags.c_contiguous for x in (faces,base,inner,core,surface,group,totals))
                f(len(shot),base.shape[1],len(faces),faces.ctypes.data,base.ctypes.data,core.shape[1],len(inner),
                  inner.ctypes.data,core.ctypes.data,surface.ctypes.data,group.ctypes.data,totals.ctypes.data)
                for (key,i),r in zip(group6,totals,strict=True):
                    rows.append(dict(body=b,mode=name,key=key,step=i,base_self=r[0],self=r[1],
                        base_core=r[2],core=r[3],new_self=r[6],new_hip=r[7],new_arm=r[8]))
        print(b,len(rows),flush=True)
    save(out/'metrics/contacts.csv',rows)


if __name__=='__main__':
    scan(*map(Path,sys.argv[1:]))
