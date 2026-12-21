"""Compare the moving guide, solver, blend and final display, including the material hems."""
from pathlib import Path
import sys
import numpy as np
from costs import read,save,values
from DressedMotion.audit import peak,KEYS
from drive import Equipped
from package_io import Package
from catalog import item,patterns


def zones(g,code):
    pat,info=item(patterns,code)
    for k in ('f','labels','face_uv','uv'):
        np.testing.assert_array_equal(g[k],pat[k])
    return {k:g['labels'][info['contours'][k+'.hem']] for k in ('front','back')}


def check(p,root,folder,uid,name):
    ref=root/'reference'/(uid+'_full0')
    here=folder/name
    m=Equipped(p,uid,uid[-3:])
    g=m.g
    hem=zones(g,uid[-3:])
    n=len(m.guide)
    def arr(d,k):
        return np.load(d/(k+'.npy'),mmap_mode='r')
    def raw(d):
        return np.memmap(d.parent/'main'/(d.name+'.solver'),'f','r',shape=arr(d,'shown').shape)
    refraw=raw(ref)
    x,y,z=map(lambda k:arr(here,k),['skin','guide','shown'])
    x0,y0,z0=map(lambda k:arr(ref,k),['skin','guide','shown'])
    solver=raw(here)
    matrices=arr(folder,'joined')
    metrics=read(here/'geometry.csv')
    assert len(metrics)==390*4
    rows=[]
    for i in range(390):
        assert np.isfinite(z[i]).all()
        t=matrices[i,:,:,:3].astype(float)
        rot=(m.cloth@t.reshape(104,9)).reshape(n,3,3)
        up=rot[:,:,2]
        up=up/np.maximum(1.e-12,np.linalg.norm(up,axis=1,keepdims=True))
        refpt=m.bind@(x[i].astype(float)*1000)+np.einsum('nij,nj->ni',rot,m.offset_mm)
        shown=z[i,:n].astype(float)*1000
        projection=((shown-refpt)*up).sum(1)
        delta=shown-z0[i,:n].astype(float)*1000.
        shift=(y[i,:n].astype(float)-y0[i,:n])*1000.
        diff=(x[i].astype(float)-x0[i])*1000.
        rows.append(dict(case=name,tick=i,skin_mm=peak(diff),guide_mm=peak(shift),
            anchor_mm=peak(shift[m.pin]),solver_mm=peak((solver[i]-refraw[i])*1000.),
            shown_mm=peak(delta),rms_mm=float(np.sqrt((delta**2).sum(1).mean())),
            outer_change_mm=peak((z[i,:n]-solver[i,:n])*1000.),
            **{k:projection[ix].mean() for k,ix in hem.items()}))
    for k in hem:
        stand=rows[35][k]
        for row in rows:
            row[k]-=stand
    save(here/'differences.csv',rows)
    table=[]
    for stage in ('guide','solver','mix','display'):
        trace=[r for r in metrics if r['stage']==stage and int(r['tick'])>=36]
        assert len(trace)==354
        def val(k):
            return values(trace,k)
        body=val('body_outer')+val('body_top')
        fold=val('outer_self')+val('top_self')
        layers=val('outer_top')
        over=val('limit')>1.
        clean=(body+layers+fold==0)&~over
        table.append(dict(case=name,stage=stage,n=len(trace),body=int((body>0).sum()),body_peak=int(body.max()),
             layers=int((layers>0).sum()),layers_peak=int(layers.max()),self=int((fold>0).sum()),
             self_peak=int(fold.max()),flips=int((val('reversed_outer')>0).sum()),
             over=int(over.sum()),ratio=val('limit').max(),over_held=int((val('held')>1).sum()),
             held=val('held').max(),clean=int(clean.sum()),added=int((val('added')>0).sum()),
             already=int((val('free_skin')>0).sum()),skin=int((val('skin')>0).sum()),
             reserve=int((val('reserve')>0).sum()),pin_mm=val('display_pin_mm').max() if stage=='display' else '',
             mix_error=val('mix_error_mm').max() if stage=='mix' else ''))
    motion=rows[36:]
    d=dict(case=name)
    for k in ('skin_mm','guide_mm','anchor_mm','solver_mm','shown_mm','rms_mm','outer_change_mm'):
        d[k]=values(motion,k).max()
    for k in hem:
        for evt,tick in [('lift',89),('bend',143),('down',251),('rise',269),('turn',299)]:
            d[evt+'_'+k]=rows[tick][k]
        d['stop_'+k]=values(rows[-10:],k).mean()
        d['settle_'+k]=np.ptp(values(rows[-10:],k))
    return table,d


def run(cache,root):
    p=Package(cache)
    summary=[]
    motion=[]
    for folder in (root/'reference',root/'compare'):
        for line in (folder/'main/plan.txt').read_text().splitlines():
            name,uid,*_=line.split()
            data,travel=check(p,root,folder,uid,name)
            summary.extend(data)
            motion.append(travel)
            print(name,flush=True)
    save(root/'quality.csv',summary)
    save(root/'hem.csv',motion)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
