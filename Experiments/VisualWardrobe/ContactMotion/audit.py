"""Pose audit. Retain the worst in-zone spring frame per clip and fixed controls."""
from concurrent.futures import ProcessPoolExecutor
import sys
from pathlib import Path
import numpy as np
from layers import Data,Pose,DEPTH,measure_states,save


def probes(clip,data,shots):
    # Find the maximum RMS on a fixed loaded patch, without consulting the
    # geometry of the mixed candidates. IDs outside the UE driver have zero motion.
    zones={'stand':['belt','overlap','cuff'],'fast':['belt','front','overlap','cuff'],
           'arms_up':['cuff','front'],'turn':['belt','front'],
           'bend':['overlap','front'],'reach':['cuff','front']}[clip]
    if clip=='stand':
        for zone in zones:
            for limit in (0,4,8):
                yield zone,30,False,'return',0.,1.,-float(limit)
        return
    for zone in zones:
        area,_,_=data.track.at(zone,0.)
        select=area.load[data.ids]>.25
        assert select.any()
        idx=np.flatnonzero(select)
        power=[]
        for s in shots:
            delta=s['layers'][1,idx]-s['layers'][0,idx]
            power.append(np.sum(delta.astype(float)**2))
        peak=int(np.argmax(power))
        for strong in (False,True):
            yield zone,peak,strong,'peak',0.,1.,0.
            yield zone,peak,strong,'return',0.,1.,-4.
        if clip=='fast':
            yield zone,peak,False,'stick',4.,1.,4.
            yield zone,peak,False,'slide',24.,1.,4.
            yield zone,peak,False,'release',0.,.5,-2.
            yield zone,peak,True,'return8',0.,1.,-8.
        if clip=='reach':
            yield zone,len(shots)-1,False,'stop',0.,1.,-4.
            yield zone,len(shots)-1,False,'off',0.,0.,0.


def run(body,args):
    data=Data(body,*args)
    rows=[]; errors=[]
    for clip in ('stand','fast','arms_up','turn','bend','reach'):
        shots=data.read(clip)
        last=-1
        for zone,i,strong,phase,target,load,drag in probes(clip,data,shots):
            key=dict(body=body,clip=clip,frame=i,zone=zone,preset='strong' if strong else 'base',
                     phase=phase,target_mm=target,load=load,drag_mm=drag)
            if last!=i:
                pose=Pose(data,shots[i])
                last=i
            try:
                states=measure_states(pose,zone,target,load,drag,strong)
            except (ValueError,AssertionError) as exc:
                import traceback
                traceback.print_exc()
                errors.append(dict(**key,error=repr(exc)))
                continue
            rows.extend(dict(**key,**r) for r in states)
        print(body,clip,len(rows),len(errors),flush=True)
    return rows,errors


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    with ProcessPoolExecutor(max_workers=3) as pool:
        groups=list(pool.map(run,'SBT',[args]*3))
    rows=[r for g,_ in groups for r in g]
    errors=[r for _,h in groups for r in h]
    if errors:
        save(dest/'errors.csv',errors)
    save(dest/'surface.csv',rows)
    assert not errors and len(rows)==3*(9+12*4+4*4+4)*12
