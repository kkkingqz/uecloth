"""Full-rate temporal isolation of spring, carry and slip, before pressure refit."""
import sys
from pathlib import Path
import numpy as np
from layers import broad, gentle, Data, advance, soften, smooth, length, dot, unit, save, rms

# Fixed comparison area for each of the ordinary V02.5 clips.
PAIRS={'stand':'belt','arms_up':'cuff','fast':'overlap','bend':'belt','turn':'front','reach':'front'}


def schedule(i,n):
    # The same displacement ramp in material millimetres on every clip.
    # Reach 40, hold, return, hold at zero, release over the last 12 steps.
    t=i/(n-1)
    target=min(40.,max(0.,(t-.10)*160.),max(0.,(.70-t)*160.))
    load=min(1.,i/5,(n-1-i)/12)
    return target,load


def rotation(data,shot,ids):
    return (data.w[ids]@shot['m'][:,:,:3].reshape(104,9)).reshape(-1,3,3)


def continuous(data,clip,zone,shots):
    # Compare attenuation in the same masks for the entire clip.
    a,_,c=data.track.at(zone,0.)
    ids=np.flatnonzero((a.load>0)|(c>0))
    ref=a.direction[ids]
    w=a.load[ids]
    carry=c[ids]
    masks={'core':a.core[ids]>.8,'edge':(w>0)&(a.core[ids]<=.8),
           'near':(w==0)&(carry>.35),'outer':(w==0)&(carry<=.35)}
    assert all(v.any() for v in masks.values())
    pos=np.zeros((len(data.rest),3))
    rows=[]
    moving=[]
    summary=[]
    previous=held=0.
    prior=None
    for i,s in enumerate(shots):
        dyn=s['layers'][1].astype(float)*10-s['layers'][0].astype(float)*10
        pos[data.ids]=dyn
        d=pos[ids]
        axis=unit(np.einsum('nij,nj->ni',rotation(data,s,ids),ref))
        soft=soften(d,axis,w,carry,1.)
        broad_d=broad(d,carry,1.)
        mild=broad(gentle(d),carry,1.)
        for name,mask in masks.items():
            rows.append(dict(body=data.body,clip=clip,zone=zone,frame=i,region=name,
                             free_mm=rms(d[mask]),soft_mm=rms(soft[mask]),wide_mm=rms(broad_d[mask]),
                             gentle_mm=rms(gentle(d[mask])),mild_mm=rms(mild[mask]),
                             lock_mm=rms(d[mask]*(w[mask]==0)[:,None])))
        target,load=schedule(i,len(shots))
        held=advance(previous,held,target,load,4.)
        previous=target
        area,travel,b=data.track.at(zone,target-held)
        keep=np.flatnonzero((area.load>0)|(b>0))
        r=rotation(data,s,keep)
        normal=unit(np.einsum('nij,nj->ni',r,area.direction[keep]))
        direction=unit(r@travel)
        delta=pos[keep]
        # Compare the change introduced by the mask only. Both variants get
        # identical prescribed axial travel. No absolute camera speed here.
        corrections=np.zeros((4,len(pos),3))
        corrections[0,keep]=-delta*(load*(area.load[keep]>0))[:,None]
        corrections[1,keep]=soften(delta,normal,area.load[keep],b[keep],load)-delta
        corrections[2,keep]=broad(delta,b[keep],load)-delta
        corrections[3,keep]=broad(gentle(delta),b[keep],load)-gentle(delta)
        step=np.zeros(4) if prior is None else length(corrections-prior).max(axis=1)
        prior=corrections
        moving.append(dict(body=data.body,clip=clip,zone=zone,frame=i,target_mm=target,load=load,
                           drag_mm=held,material_mm=target-held,carry_peak_mm=length(held*b[keep,None]*direction).max(),
                           hard_step_mm=step[0],soft_step_mm=step[1],wide_step_mm=step[2],
                           mild_step_mm=step[3],tail_mm=length(corrections).max()))
    assert held==target==moving[-1]['tail_mm']==0
    for name in masks:
        g=[r for r in rows if r['region']==name]
        item=dict(body=data.body,clip=clip,zone=zone,region=name,frames=len(shots),points=masks[name].sum())
        for key in ('free','lock','soft','wide','gentle','mild'):
            v=np.array([r[key+'_mm'] for r in g])
            item[key+'_rms_mm']=np.sqrt((v*v).mean())
            item[key+'_peak_mm']=v.max()
        summary.append(item)
    return rows,moving,summary


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    traces=[]; movement=[]; totals=[]
    for b in 'SBT':
        data=Data(b,*args)
        for clip,zone in PAIRS.items():
            rows,move,summary=continuous(data,clip,zone,data.read(clip))
            traces+=rows
            movement+=move
            totals+=summary
            print(b,clip,len(move),flush=True)
    save(dest/'response.csv',traces)
    save(dest/'travel.csv',movement)
    save(dest/'bands.csv',totals)
