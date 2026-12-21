"""Offline controls. Reuse V08.6 constraints on the captured W21 guide and display separately."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import sys
from pathlib import Path
import numpy as np
from StrapTransfer.check import resource,contacts,KEYS,strain,save,peak
from StrapTransfer.guard import Ceiling,wp

def control(cache,out,uid,clip,cycles=1):
    _,b,layers,g,v,m,x0,y0,zones,s,ht=resource(cache,uid)
    case=uid+'_'+clip
    d=out/case
    n=len(g['mass'])
    top=len(layers)>1
    empty=np.empty((0,3),'i')
    inner=layers[0][0]['f'] if top else empty
    faces=np.vstack([b['faces'],inner+len(x0)]).astype('i')
    geo=SimpleNamespace(t=g['f'].astype('i'),f=faces,g=dict(g,work_ratio=g['hard_ratio']))
    skin,guide,shown=[np.load(d/(k+'.npy'),mmap_mode='r') for k in ('skin','guide','shown')]
    ticks=np.arange(36,len(guide)) if clip=='joined' else np.array([65,81,96,111,126,141,156,186])
    def xyz(i):
        return np.vstack([skin[i],guide[i,n:]]).astype(float)*1000
    project=Ceiling(geo,xyz(0),y0[:n])
    views={}
    times={}
    for key,source in [('guide',guide),('display',shown)]:
        cap=source[ticks].copy()
        touch=cap.copy()
        for j,i in enumerate(ticks):
            x=xyz(i)
            z=source[i,:n].astype(float)*1000.
            ms=0.
            for _ in range(cycles):
                z,elapsed=project.apply(x,z)
                ms+=elapsed
            touch[j,:n]=z*.001
            cap[j,:n]=project.pre.numpy()*.001
            times[key,j]=ms
        views[key+'_cap']=cap
        views[key+'_touch']=touch
    def block(start):
        sl=slice(start,start+12)
        return contacts(out.parent/'measure.so',b['faces'],g['f'],empty,inner,n,0,
                        skin[ticks[sl]],[q[sl] for q in views.values()])
    with ThreadPoolExecutor(6) as pool:
        hits=np.concatenate(list(pool.map(block,range(0,len(ticks),12))))
    rows=[]
    fixed=v['pin']
    held=fixed[g['f']].all(1)
    for k,(stage,q) in enumerate(views.items()):
        key=stage.split('_')[0]
        orig=guide if key=='guide' else shown
        for j,i in enumerate(ticks):
            ratios=strain(g,q[j,:n].astype(float)*1000.)/g['hard_ratio']
            delta=(q[j,:n]-orig[i,:n])*1000.
            rows.append(dict(case=case,stage=stage,tick=i,limit=ratios.max(),held=ratios[held].max(),
                change_mm=peak(delta),pinned_mm=peak(delta[fixed]),strap_mm=delta[zones['left'],2].mean(),
                gpu_both_ms=times[key,j],**dict(zip(KEYS,hits[j,k]))))
    save(d/('ceiling.csv' if cycles==1 else 'repeat.csv'),rows)
    print('control',case,len(rows),flush=True)

if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:3])
    wp.set_device('cuda:0')
    for uid in sys.argv[3:] or ['W21','W09_W21']:
        for clip in ['rest','pull','relay','joined']:
            control(cache,out,uid,clip)
    control(cache,out,'W09_W21','joined',3)
