"""Compare the two first fits and the two new Chaos generations, without mixing solver states."""
from pathlib import Path
import sys
from itertools import combinations
import numpy as np
from audit_session import clip, save
from library import dimensions,SETTLE,item,patterns

def compare(a,b):
    uid='W21_B_top'
    nb=dimensions(uid)[0]
    outer=len(item(patterns,'W21')[0]['mass'])
    versions={}
    for name,root in [('initial',a),('verified',b)]:
        for mode,job in [('save','3'),('reenter','2')]:
            folder,=(root/'runs').glob('*_Wardrobe_'+mode)
            path=folder/'session'/job
            assert (path/'request').read_text().splitlines()[0].split('|')[0]==uid
            versions[name+'_'+mode]=clip(path/'SB/display.bin',uid)[SETTLE:]
    rows=[]
    for i,j in combinations(versions,2):
        x,y=versions[i],versions[j]
        np.testing.assert_array_equal(x[:,:nb],y[:,:nb])
        np.testing.assert_array_equal(x[:,nb+outer:],y[:,nb+outer:])
        dist=np.linalg.norm(1000.*(x[:,nb:nb+outer]-y[:,nb:nb+outer]),axis=2)
        rows.append(dict(a=i,b=j,frames=len(x),outer_vertices=outer,peak_mm=float(dist.max()),
                   rms_mm=float(np.sqrt(np.mean(dist**2))),frame=int(dist.max(axis=1).argmax()),
                   peak58_mm=float(dist[58].max())))
    save(a/'repeat.csv',rows)

if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
