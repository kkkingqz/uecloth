"""Direct, independent ring and seam measurement over every UE frame."""
import numpy as np
import sys,csv
from pathlib import Path
from pattern import *
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table,sha,buffers,info

def inspect(d,report):
    items=info(d)
    rows=[]
    for r in csv.DictReader((d/'manifest.csv').open()):
        key=r['key']
        meta=items[key]
        raw,x,z,p,q,y=buffers(d,r['label'])
        g=np.load(meta['fixed_file'])
        belt=x[:,:N].astype(float)
        first=x[:,N:2*N].astype(float)
        extent=norm(first-belt)
        perimeter=norm(belt-np.roll(belt,1,axis=1)).sum(1)
        target=g['width'][0]*g['scale'][0]
        cap=g['cap'][(g['edges'][:,0]<N)&(np.diff(g['edges'],axis=1).ravel()==N)]
        assert len(cap)==N
        stretch=(extent>cap).any(1)
        error=''
        if r['action'] in ('spacer','waistpin'):
            s=np.memmap(d/(key+'.spacer'),'f','r',offset=x.shape[1]*4).reshape(x.shape)
            error=abs(belt[30:]-s[30:,:N]).max()*10
            assert error<.001
        rows.append(dict(label=r['label'],key=key,rep=r['rep'],action=r['action'],target_cm=target,
            top_rest_cm=perimeter[300],top_peak_cm=perimeter.max(),top_end_cm=perimeter[-1],
            top_over_frames=(perimeter[300:]>target).sum(),first_over_frames=stretch[300:].sum(),
            max_edge_rest_cm=extent[300].max(),max_edge_cm=extent[300:].max(),max_edge_end_cm=extent[-1].max(),
            rest_length_cm=norm(x[300,-N:].mean(0)-x[300,:N].mean(0)),
            end_length_cm=norm(x[-1,-N:].mean(0)-x[-1,:N].mean(0)),anchor_error_mm=error))
    table(report/'border.csv',rows)
    for k in items:
        group=[r for r in rows if r['key']==k]
        print(k, np.round(np.median([[r[m] for m in ('top_rest_cm','top_end_cm','top_over_frames',
                                                    'max_edge_rest_cm','max_edge_cm')] for r in group],axis=0),2))
if __name__=='__main__':inspect(*map(Path,sys.argv[1:]))
