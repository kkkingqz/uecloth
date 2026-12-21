"""Isolate W21 display changes on the exact same Chaos trajectory. No dynamics replay."""
import sys
from types import SimpleNamespace
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.spatial import cKDTree
from drive import Equipped
from package_io import Package
from cloth_filter import Surface
from lite import cheap
from DressedMotion.audit import save,peak,contacts,strain

def check(job):
    cache,out,uid,key=job
    case=uid+'_'+key
    p=Package(cache)
    m=Equipped(p,uid,'W21')
    b,layers,_=p.open(uid)
    g=m.g
    f=g['f']
    edges,count=np.unique(np.sort(np.vstack([f[:,[j,j-1]] for j in range(3)]),axis=1),axis=0,return_counts=True)
    border=np.unique(edges[count==1])
    hem=border[g['height_mm'][border]>.7*g['height_mm'].max()]
    s=Surface(SimpleNamespace(code='W21',m=m,g=g,zones=dict(front=hem,back=hem)))
    rate=np.full((len(m.guide),1),.7)
    rate[hem]=.04
    folder=out/case
    x,y,guide=[np.load(folder/(k+'.npy'),mmap_mode='r')[36:] for k in ['skin','mixed','guide']]
    n=len(m.guide)
    ht=cKDTree(guide[0,:n]).query(x[0],distance_upper_bound=.04)[0]<.04
    rotations=np.load(out/(key+'.npy'))[36:,:,:,:3]
    options={'smooth':y.copy(),'local':y.copy()}
    for i in range(len(x)):
        a=guide[i,:n].astype(float)*1000
        q=y[i,:n].astype(float)*1000
        target=a+s.filter(q-a,24,rate)
        skin=np.vstack([x[i,ht],guide[i,n:]]).astype(float)*1000
        lifted=cheap(s,a,q,rotations[i],np.zeros_like(q),skin)
        options['smooth'][i,:n]=target*.001
        options['local'][i,:n]=lifted*.001
    empty=np.empty((0,3),'i')
    top=layers[0][0]['f'] if len(layers)>1 else empty
    hits=contacts(out.parent/'measure.so',b['faces'],f,empty,top,n,0,x,list(options.values()))
    rows=[]
    for j,(stage,v) in enumerate(options.items()):
        ratio=np.array([(strain(g,z[:n].astype(float)*1000)/g['hard_ratio']).max() for z in v])
        h=hits[:,j]
        body=h[:,0]+h[:,2]
        fold=h[:,3]+h[:,8]
        between=h[:,5]
        rows.append(dict(case=case,variant=stage,frames=len(x),body=(body>0).sum(),self=(fold>0).sum(),
                         layers=(between>0).sum(),over=(ratio>1).sum(),peak_ratio=ratio.max(),
                         clean=((ratio<=1)&(body+fold+between==0)).sum(),change_mm=peak((v-y).reshape(-1,3))*1000))
    return rows
if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:])
    jobs=[(cache,out,u,k) for u in ('W21','W09_W21') for k in ('squat','bend')]
    with ProcessPoolExecutor(max_workers=4) as pool:
        save(out/'shirt.csv',[row for rows in pool.map(check,jobs) for row in rows])
