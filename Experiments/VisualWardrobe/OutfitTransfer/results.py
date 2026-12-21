"""Summarize per-step outcomes. No averaging across garments or different stages."""
import sys,json
from pathlib import Path
import numpy as np
from costs import read,save,values
from drive import Equipped
from package_io import Package,SETS
from FrameCost.quality import zones
from DressedMotion.audit import peak


ROUTE=[('lift',36,90),('bend',90,144),('back',144,198),('down',198,252),('rise',252,270),
            ('turn',270,300),('stop',300,390)]


def stage_stats(profile,uid,stage,trace,intervals=ROUTE):
    rows=[r for r in trace if r['stage']==stage and int(r['tick'])>=36]
    assert [int(r['tick']) for r in rows]==list(range(36,intervals[-1][2]))
    def col(k):
        return values(rows,k)
    body=col('body_outer')+col('body_top')
    fold=col('outer_self')+col('top_self')
    layers=col('outer_top')
    problems=(body+fold+layers>0)|(col('limit')>1.)
    all_bad=problems|(col('added')>0)|(col('reserve')>0)|(col('reversed_outer')>0)
    times=col('tick')
    at=lambda k:int(times[np.argmax(col(k))])
    def count(a):
        return int(np.count_nonzero(a))
    return dict(body=profile,uid=uid,stage=stage,n=len(rows),outer=count(col('body_outer')),
        top=count(col('body_top')),body_frames=count(body),body_peak=int(body.max()),
        self_frames=count(fold),self_peak=int(fold.max()),self_tick=at('outer_self') if fold.any() else '',
        layer_frames=count(layers),layer_peak=int(layers.max()),reversed=count(col('reversed_outer')),
        over=count(col('limit')>1),held_over=count(col('held')>1),peak=col('limit').max(),held=col('held').max(),
        inherited=count(col('free_skin')),added=count(col('added')),added_peak=int(col('added').max()),
        core=count(col('reserve')),core_peak=int(col('reserve').max()),
        clean=count(~problems),all_clear=count(~all_bad),
        pin_mm=col('display_pin_mm').max() if stage=='display' else '',
        display_mm=col('solver_display_mm').max() if stage=='display' else '',
        display_tick=at('solver_display_mm') if stage=='display' else '',
        **{r:count(problems&(times>=i)&(times<j)) for r,i,j in intervals})


def edges(package,out,uid,groups=None):
    folder=out/(uid+'_fast0')
    m=Equipped(package,uid,uid[-3:])
    if groups is None:
        groups=zones(m.g,uid[-3:])
    if uid.endswith('W44'):
        groups['belt']=np.flatnonzero(m.pin)
    t=np.load(out/'joined.npy')
    x=np.load(folder/'skin.npy',mmap_mode='r')
    y=np.load(folder/'shown.npy',mmap_mode='r')
    ids=np.unique(np.concatenate(list(groups.values())))
    bind,cloth,offset=m.bind[ids],m.cloth[ids],m.offset_mm[ids]
    hist=[]
    for i in range(35,len(t)):
        rot=(cloth@t[i,:,:,:3].astype(float).reshape(104,9)).reshape(len(ids),3,3)
        up=rot[:,:,2]
        up=up/np.maximum(1.e-12,np.linalg.norm(up,axis=1,keepdims=True))
        # Project residual onto the normalized local axis. Preserve the original
        # blended matrix when transporting offsets.
        moved=bind@x[i].astype(float)*1000+np.einsum('nij,nj->ni',rot,offset)
        delta=(y[i,ids].astype(float)*1000-moved)
        along=(up*delta).sum(1)
        hist.append(dict(tick=i,**{k:along[np.searchsorted(ids,v)].mean() for k,v in groups.items()}))
    rec=[]
    for name in groups:
        track=values(hist,name)
        track-=track[0]
        rec.append(dict(body=package.body,uid=uid,edge=name,
             **{k:track[i-35] for k,i in [('lift',89),('bend',143),('down',251),('rise',269),('turn',299)]},
             low=track.min(),high=track.max(),stop=track[-10:].mean(),span10=np.ptp(track[-10:])))
    save(folder/'edge_track.csv',hist)
    return rec


def returns(out,body,name,uid):
    def data(case,k):
        return np.load(out/case/(k+'.npy'),mmap_mode='r')[:36]
    row=dict(body=body,uid=uid,entry=name)
    for k in ('skin','guide','mixed','shown'):
        x=data(uid+'_fast0',k)
        y=data(name,k)
        assert np.array_equal(x[0],y[0])
        d=(x-y)*1000
        row[k+'_mm']=peak(d.reshape(-1,3))
        row[k+'_last_mm']=peak(d[-1])
    row['lookup_ms']=float(read(out/name/'timing.csv')[0]['equip_ms'])
    stand=[r for r in read(out/name/'geometry.csv') if r['stage']=='display']
    assert len(stand)==36
    row['settle_issues']=sum(any(int(r[k]) for k in
        ('body_outer','body_top','outer_self','top_self','outer_top','added','reserve','reversed_outer')) or
        float(r['limit'])>1 for r in stand)
    return row


def run(root,bodies):
    summary,markers,back,controls=[],[],[],[]
    for body in bodies:
        folder=root/body
        package=Package(folder/'fit/package')
        out=folder/'live'
        assert json.loads((out/'reads.json').read_text())
        log=(out/'main/run.log').read_text(errors='ignore')
        assert 'V07_COMPLETE 11' in log and 'hardware=1 timestamps=1 solver=CPU' in log
        for line in (out/'main/plan.txt').read_text().splitlines():
            name,uid,key,*_=line.split()
            if key=='stand':
                back.append(returns(out,body,name,uid))
                continue
            trace=read(out/name/'geometry.csv')
            assert len(trace)==390*4
            for stage in ('guide','solver','mix','display'):
                summary.append(stage_stats(body,uid,stage,trace))
            markers.extend(edges(package,out,uid))
        controls.extend(read(folder/'control.csv'))
        print('summarized',body,flush=True)
    for name,data in [('quality',summary),('hem',markers),('return',back),('full',controls)]:
        save(root/(name+'.csv'),data)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2:] or 'BST')
