"""01.9. Last iteration on straight supports. Localize the closest pair in XY."""
from pathlib import Path
import sys

import numpy as np

from cuff_cases import fixtures, case, M
from cuff_report import geometry, strain, table


def closest(x,a):
    # A support corner projects to a cloth edge, or a cloth vertex projects
    # to a side of the prism. Both triangles must be inside the height span.
    poly = a['body'][:M,:2]*1000
    def project(points,starts,ends):
        d = ends-starts
        v = points[:,None]-starts[None]
        s = np.clip((d*v).sum(2)/np.maximum(1e-24,(d*d).sum(1)),0,1)
        gap = np.linalg.norm(v-d*s[:,:,None],axis=2)
        i,j = np.unravel_index(gap.argmin(),gap.shape)
        return gap[i,j],s[i,j]
    e = np.concatenate([a['tri'][:,[i,(i+1)%3]] for i in range(3)])
    ends = x[e,:2]
    gap,t = project(poly,ends[:,0],ends[:,1])
    vgap,_ = project(x[:,:2],poly,np.roll(poly,-1,axis=0))
    return min(gap,vgap), vgap, min(t,1-t) if gap<vgap else 0.


def history(out,name,a,rep,x):
    # Check the full time series, not just the last iteration of the run.
    assert x[:,:,:,2].min()>-210 and x[:,:,:,2].max()<90
    gap = geometry(out/'distance.so',x[:,1:].reshape(-1,len(a['start']),3),a)[0].reshape(-1,2)
    change = gap[:,0]-gap[:,1]
    return dict(case=name,rep=rep,steps=len(gap),
                contact_under4=int((gap[:,0]<4).sum()),limit_under4=int((gap[:,1]<4).sum()),
                min_contact_mm=gap[:,0].min(),max_contact_mm=gap[:,0].max(),
                max_loss_limit_mm=max(0,change.max()),max_gain_limit_mm=max(0,-change.min()),
                tail_contact_mm=gap[-30:,0].mean(),tail_limit_mm=gap[-30:,1].mean(),
                tail_max_abs_change_mm=abs(change[-30:]).max())


def report(out):
    records,trace = [],[]
    for name,c,kw in fixtures():
        row,a = case(name,c,**kw)
        if row['slope'] or row['stop_mm'] or row['grip_conflict'] or row['gravity']==1:
            continue
        for mode in ('stock','reverse'):
            for rep in range(3):
                path = out/'chaos'/f'{name}_{mode}.sample.{rep}.stages'
                frames = np.fromfile(path,'<f4').reshape(720,3,-1,3).astype(float)*10
                if mode=='reverse' and name in ('ring_320','ring_327','ring_328','coarse_320'):
                    trace.append(history(out,name,a,rep,frames))
                x = frames[-1]
                assert x[:,:,2].min()>-210 and x[:,:,2].max()<90
                if mode=='stock':
                    np.testing.assert_array_equal(x[0],x[1])
                gaps = geometry(out/'distance.so',x,a)[0]
                for j,step in [(0,'before'),(1 if mode=='reverse' else 2,'contact'),(2,'limit')]:
                    if step=='limit' and mode=='stock':
                        continue
                    gap,vgap,fraction = closest(x[j],a)
                    np.testing.assert_allclose(gap,gaps[j],rtol=0,atol=1e-7)
                    records.append(dict(case=name,solver=mode,rep=rep,stage=step,
                                        gap_mm=gap,vertex_mm=vgap,edge_fraction=fraction,
                                        peak_pct=100*(strain(x[j],a['tri'],a['uv']*1000)[0].max()-1)))
    table(out/'results/cuff-contact.csv',records)
    table(out/'results/cuff-history.csv',trace)


if __name__=='__main__':
    report(Path(sys.argv[1]))
