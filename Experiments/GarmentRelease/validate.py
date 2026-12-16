import csv,sys,hashlib
from pathlib import Path
import numpy as np

def rows(d):return [s.split('|') for s in (d/'cases.txt').read_text().splitlines()]
def trace(d,key,mode,label):
    n,b=np.fromfile(d/(key+'.bin'),'i',4)[:2]
    raw=np.memmap(d/(label+'.bin'),dtype='f',mode='r').reshape(-1,3*n+(b if int(mode) else 0))
    return raw[:,:3*n].reshape(-1,n,3),raw[:,3*n:]

def verify(d):
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    for key,mode,label in rows(d):
        timing=np.genfromtxt(d/(label+'.csv'),delimiter=',',names=True)
        x,z=trace(d,key,mode,label)
        assert len(timing)==len(x)==331 and np.all(timing['frame']==np.arange(331))
        assert (timing['substeps'][1:]==2).all() and timing['hold'][30:].max()==0
        assert timing['max_skin_error_cm'].max()<.0001
        assert np.isfinite(x).all() and np.isfinite(z).all()
        r=sel[key]
        assert np.allclose(x[0],np.load(r['position_file'])['welded_m']*100,rtol=0,atol=.0001)
        neck=np.load(r['fixed_file'])['neck']
        print(label,round(float(z[-1].max(initial=0)*10),3),np.round(x[-1,neck].mean(0),1),
              round(np.max(np.linalg.norm(x[-1]-x[0],axis=1)),2),flush=True)
if __name__=='__main__':verify(Path(sys.argv[1]))
