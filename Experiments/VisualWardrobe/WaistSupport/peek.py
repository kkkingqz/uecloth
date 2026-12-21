"""Read a single Vellum checkpoint while the rest of an experiment runs."""
from pathlib import Path
import sys
import numpy as np
from setup_case import matrix
from measure import norm
def sample(folder):
    t=np.load(folder/'motion/W49/monitor.npz')
    x=t['v']*1000
    k=t['k']
    m=np.load(folder/'meta.npz')
    n=int(m['n'])+m['guides'].size+m['rings'].size
    with np.load(folder/'motion/targets.npz') as poses:
        root=poses['m'][int(k),0]
    cloth=(x[-n:]-root[:,3]*10)@root[:,:3]
    ring=cloth[m['rings'][1]]
    band=cloth[m['band']]
    r=np.load(matrix/'B/rig.npz')
    a=norm(ring-np.roll(ring,-1,0))
    print(folder.name,k,'belt',a.sum(),'peak',np.max(a/m['delta']),'level',np.median(band[:,2])-10*r['waist_z'],'hip',np.median(band[:,2])-10*r['hips_z'])
if __name__=='__main__':
    for path in sys.argv[1:]:
        sample(Path(path))
