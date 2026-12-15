"""Check for floating cloth where the rigid control was in contact."""
import sys,ctypes as ct,runpy
import numpy as np
from pathlib import Path
root=Path(sys.argv[1])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
fn=ct.CDLL(str(root/'gaps.so')).gaps
fn.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p]
fn.restype=None
rows=[]
def q(x,p):return round(float(np.percentile(x,p)),3)
for fit in ['sport','close','loose']:
    for mode in ['T0','T2','D2','view']:
        folder='display' if mode=='D2' else 'arm'
        path=root/folder/(fit+'-'+mode.replace('D','T')+'.f32') if mode!='view' else root/(fit+'-T2-view.f32')
        x=np.fromfile(path,'<f4').reshape(601,1200,3)
        d=np.empty((601,480),'<f4')
        fn(len(x),x.ctypes.data,d.ctypes.data)
        if mode=='T0':
            control=x
            mask=d<=2.5
            mask[:40]=False
            repeat=0.
            for j in (1,2):
                y=np.fromfile(root/'independent-rigid-repeats'/(fit+f'-T{j}.f32'),'<f4').reshape(x.shape)
                repeat=max(repeat,q(np.linalg.norm(x[:,696:]-y[:,696:],axis=-1)*10,100))
        if mode=='D2':np.testing.assert_array_equal(x[:,696:],control[:,696:])
        rows.append(dict(case=fit+'-'+mode,subset=mask.sum(),gap_median_mm=q(d[mask],50),gap_p95_mm=q(d[mask],95),
                         hem_rest_median_mm=q(d[480:,-24:],50),repeat_max_mm=repeat if mode=='T0' else ''))
table(root/'gap.csv',rows)
