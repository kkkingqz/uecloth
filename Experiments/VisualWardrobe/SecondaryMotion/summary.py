"""Collect comparisons. Estimate a single amplitude from the first S squat without re-running physics."""
from pathlib import Path
import sys
import csv
import numpy as np
from measure import NAMES, intervals, save


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def energy(data,zone,method,span):
    j=list(data['zones']).index(zone)
    k=NAMES.index(method)
    i=slice(span[0],span[1]+1)
    # A = mean |SF7-static|^2, B = mean |predicted-static|^2
    a=data['activity2'][i,0,j].mean()
    b=data['activity2'][i,k,j].mean()
    c=data['error2'][i,k,j].mean()
    return a,b,(a+b-c)/2


def gain(results):
    profiles={b:dict(np.load(results/b/'motion/motion_stats.npz')) for b in 'BST'}
    rows=[]
    for method in NAMES[3:]:
        _,b,dot=energy(profiles['S'],'chest',method,(121,156))
        g=max(0,dot/b)
        for body,stats in profiles.items():
            for phase in ('squat','turn','stop'):
                for zone in ('all','chest','abdomen','glute','thigh'):
                    span=intervals(body,'motion')[phase]
                    a,b,dot=energy(stats,zone,method,span)
                    def error(scale):
                        return np.sqrt(max(0,a+scale**2*b-2*scale*dot))
                    best=max(0,dot/b) if b else 0
                    rows.append(dict(body=body,method=method,phase=phase,zone=zone,
                                     static_mm=error(0),unit_mm=error(1),gain=g,scaled_mm=error(g),
                                     oracle_gain=best,oracle_mm=error(best)))
    save(results/'gain.csv',rows)


def combine(results):
    rows=[r for body in 'BST' for clip in ('motion','roll')
          for r in read(results/body/clip/'geometry.csv')]
    assert len(rows)==54*len(NAMES)
    save(results/'geometry.csv',rows)
    brief=[]
    metrics=read(results/'metrics.csv')
    for name in NAMES:
        chosen=[r for r in rows if r['method']==name]
        entry=dict(method=name)
        for phase in ('squat','turn','stop','arms','kneel','right'):
            for zone in ('all','chest'):
                selected=[r for r in metrics if r['method']==name and r['zone']==zone and r['phase']==phase]
                assert len(selected)==(2 if phase=='arms' else 3)
                for k in ['error_mm','centered_mm']:
                    entry[phase+'_'+zone+'_'+k]=np.sqrt(np.mean([float(r[k])**2 for r in selected]))
        for clip in ('motion','roll'):
            sample=[r for r in chosen if r['clip']==clip]
            losses=[float(r[k]) for r in sample for k in ('front_pct','side_pct')]
            entry.update({clip+'_mean_pct':np.mean(losses),clip+'_max_pct':max(losses)})
            for k in ('new_self','new_hip','new_arm','core_pairs'):
                entry[clip+'_'+k+'_frames']=sum(int(r[k])>0 for r in sample)
                entry[clip+'_'+k+'_max']=max(int(r[k]) for r in sample)
        brief.append(entry)
    save(results/'summary.csv',brief)


if __name__=='__main__':
    path=Path(sys.argv[1])
    gain(path)
    combine(path)
