"""Replay the original and relaxed W44 display on exactly the same live Chaos output."""
import os,sys
from pathlib import Path
import numpy as np
from costs import save,read
from live import Character,DisplayFit,Package,wp,peak
from DressedMotion.audit import contacts,strain,KEYS


def compare(root,body):
    assert 'TRP_W44_FRONT' not in os.environ
    wp.set_device('cuda:0')
    p=Package(root/body/'fit/package')
    out=root/body/'live'
    table=[]
    for uid in ('W44','W09_W44'):
        case=uid+'_fast0'
        dst=out/case
        c=Character(p,uid)
        b,layers,_=p.open(uid)
        g,v=layers[-1]
        n=c.n
        x,y,q,z=[np.load(dst/(k+'.npy'),mmap_mode='r') for k in ('skin','guide','mixed','shown')]
        raw=np.memmap(out/'main'/(case+'.solver'),'<f4','r',shape=z.shape)
        def bound(i):
            return np.vstack([x[i],y[i,n:]]).astype(float)*1000.
        dev=DisplayFit(c.models[-1],c.geo,bound(0),y[0,:n].astype(float)*1000)
        base=q.copy()
        for i in range(36,len(x)):
            base[i,:n]=dev.apply(bound(i),y[i,:n].astype(float)*1000,q[i,:n].astype(float)*1000)[0]*.001
        sl=slice(36,None)
        empty=np.empty((0,3),'i')
        inner=layers[0][0]['f'] if len(layers)>1 else empty
        hits=contacts(root/body/'measure.so',b['faces'],g['f'],empty,inner,n,0,x[sl],[base[sl]])
        for label,points in [('original',base),('soft',z)]:
            if label=='original':
                h=hits[:,0]
            else:
                h=np.array([[int(r[k]) for k in KEYS] for r in read(dst/'geometry.csv')
                            if int(r['tick'])>=36 and r['stage']=='display'])
            assert len(h)==354
            a=points[sl,:n]
            ratio=np.array([(strain(g,t.astype(float)*1000)/g['hard_ratio']).max() for t in a])
            table.append(dict(body=body,uid=uid,mode=label,n=len(a),
                **{k:int(np.count_nonzero(h[:,j])) for j,k in enumerate(KEYS)},
                outer_over=int((ratio>1).sum()),ratio=ratio.max(),
                solver_mm=peak((a-raw[sl,:n]).reshape(-1,3))*1000,
                mix_mm=peak((a-q[sl,:n]).reshape(-1,3))*1000,
                soft_mm=peak((a-z[sl,:n]).reshape(-1,3))*1000))
            print(table[-1],flush=True)
    save(root/body/'front.csv',table)


if __name__=='__main__':
    compare(Path(sys.argv[1]),sys.argv[2])
