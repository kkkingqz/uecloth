"""Every frame of dynamic contact on the fast squat, including load, slip and release."""
from concurrent.futures import ProcessPoolExecutor
import copy
from pathlib import Path
import sys
import numpy as np
from layers import Data, Pose, advance, cap, gentle, state, refit, save, length, rms, dot, volume, normal
from trace import schedule


def run(body,args):
    data=Data(body,*args)
    shots=data.read('fast')
    rows=[]
    pos=held=0.
    old={}
    for i,shot in enumerate(shots):
        pose=Pose(data,shot)
        x=pose.x
        d=pose.base
        target,load=schedule(i,len(shots))
        held=advance(pos,held,target,load,4.)
        pos=target
        p=pose.patch('overlap',target-held)
        idx=p.ids
        reference=[x,x+d,x+cap(d,pose.gap),x+cap(gentle(d),pose.gap)]
        states=list(reference)
        group=[]
        for kind,j in (('wide',2),('mild',3)):
            unpressed=reference[j]
            dyn=state(unpressed-x,p,load,'broad')
            base=x+dyn
            active=copy.copy(p)
            carry=(held*p.carry)[:,None]*p.travel
            active.limit=np.minimum(p.limit,np.maximum(0,p.limit+dot(dyn[idx]+carry,p.axis)))
            pressure,q,g=refit(active,base,data.ins,15*load,held)
            y=base.copy()
            y[idx]+=pressure
            states.append(y)
            effect=y-unpressed
            diff=effect-old.get(kind,effect)
            old[kind]=effect
            tri=y[p.index]
            ratio=length(tri-np.roll(tri,1,axis=1))/length(p.original-np.roll(p.original,1,axis=1))
            near=idx[(~p.active)&(p.carry>.35)]
            center=idx[p.core]
            projected=dot((y-x)[idx],p.axis)
            row=dict(body=body,mode=kind,frame=i,target_mm=target,load=load,held_mm=held,material_mm=target-held,
                     carry_mm=np.median(dot(pressure,p.travel)[p.core]),accepted_mm=q,return_mm=g,
                     reference_core_mm=rms((unpressed-x)[center]),core_mm=rms(dyn[center]),
                     reference_near_mm=rms((unpressed-x)[near]),near_mm=rms(dyn[near]),
                     effect_mm=length(effect).max(),effect_step_mm=length(diff).max(),
                     reserve_gap_mm=data.ins.distance(y[idx]).min(),edge_max=ratio.max(),
                     rotated90=int((dot(normal(tri),normal(p.original))<=0).sum()),
                     over_room_mm=(-projected-p.limit)[p.active].max(initial=0),
                     pressure_cc=volume(tri)-volume(base[p.index]),
                     reference_cc=volume(tri)-volume(unpressed[p.index]))
            group.append(row)
            if not load:
                assert abs(held)<1.e-9 and row['effect_mm']<1.e-8
        counts=data.counts(states)
        for row,j in zip(group,[2,3],strict=True):
            k='bounded' if j==2 else 'mild'
            count=counts[j+2]
            row.update(reference_self=counts[j]['self'],reference_reserve=counts[j]['reserve'],
                       skin_self=count['self'],reserve=count['reserve'],new_self=count['self_vs_'+k],
                       new_reserve=count['reserve_vs_'+k],added_vs_gravity=count['self_vs_gravity'])
            rows.append(row)
        if i%20==0: print(body,i,flush=True)
    assert advance(pos,held,0.,0.,4.)==0
    return rows


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    with ProcessPoolExecutor(max_workers=2) as pool:
        rows=[item for group in pool.map(run,'SBT',[args]*3) for item in group]
    assert len(rows)==2*(142+62+62)
    save(dest,rows)
