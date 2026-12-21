"""Swap only the post-Chaos operation, keeping the accelerated 'fast' states."""
import os,sys
from pathlib import Path
import numpy as np
from costs import save
from live import Character,Project,DisplayFit,Package,wp,peak
from DressedMotion.audit import contacts,strain
from StrapTransfer.check import resource,cheap


def run(cache,root):
    assert 'TRP_W44_FRONT' not in os.environ
    wp.set_device('cuda:0')
    p=Package(cache)
    table=[]
    for uid in ('W09_W21','W09_W44'):
        case=uid+'_fast0'
        folder=root/'compare'
        dst=folder/case
        c=Character(p,uid)
        m=c.models[-1]
        b,layers,_=p.open(uid)
        g,v=layers[-1]
        n=c.n
        rotations=np.load(folder/'joined.npy')[:,:,:,:3]
        x,y,q,z=[np.load(dst/(k+'.npy'),mmap_mode='r') for k in ('skin','guide','mixed','shown')]
        def bound(i):
            return np.vstack([x[i],y[i,n:]]).astype(float)*1000.
        def guide(i):
            return y[i,:n].astype(float)*1000.
        shirt=uid.endswith('W21')
        if shirt:
            m.refine=Project(c.geo,bound(0),guide(0))
            s,ht=resource(cache,uid)[-2:]
        dev=DisplayFit(m,c.geo,bound(0),guide(0))
        base=q.copy()
        variants={'guard' if shirt else 'soft':z,'original_display':base}
        if shirt:
            local=q.copy()
            variants['local_display']=local
        for i in range(36,len(x)):
            a=guide(i)
            r=q[i,:n].astype(float)*1000
            base[i,:n]=dev.apply(bound(i),a,r)[0]*.001
            if shirt:
                skin=np.vstack([x[i,ht],y[i,n:]]).astype(float)*1000
                local[i,:n]=cheap(s,a,r,rotations[i],np.zeros_like(r),skin)*.001
        sl=slice(36,None)
        hits=contacts(root/'measure.so',b['faces'],g['f'],np.empty((0,3),'i'),layers[0][0]['f'],
                      n,0,x[sl],[t[sl] for t in variants.values()])
        for j,(label,points) in enumerate(variants.items()):
            a=points[sl,:n]
            h=hits[:,j]
            body=h[:,0]+h[:,2]
            fold=h[:,3]+h[:,8]
            layers_hit=h[:,5]
            ratio=np.array([(strain(g,t.astype(float)*1000)/g['hard_ratio']).max() for t in a])
            table.append(dict(case=case,display=label,n=len(a),body=int((body>0).sum()),self=int((fold>0).sum()),
                layers=int((layers_hit>0).sum()),over=int((ratio>1.).sum()),ratio=ratio.max(),
                clean=int(((body+fold+layers_hit==0)&(ratio<=1.)).sum()),
                peak_vs_shown_mm=peak((a-z[sl,:n]).reshape(-1,3))*1000.,
                peak_vs_mix_mm=peak((a-q[sl,:n]).reshape(-1,3))*1000.))
            print(table[-1],flush=True)
    save(root/'paired.csv',table)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
