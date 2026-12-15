"""Probe actual distances on replay, independent of the runtime gap estimate."""
from pathlib import Path
import csv
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

cache,body_dir,run,out=map(Path,sys.argv[sys.argv.index('--')+1:])
size,mode,steps=run.name.split('_')[-3:]
g=np.load(cache/(size+'.npz'))
sk=np.load(cache/'skeleton.npz')
faces=sk['faces'].tolist()
body=np.load(body_dir/'body.npy',mmap_mode='r')
x=np.memmap(run/'trace_1.bin',dtype='f',mode='r').reshape(-1,len(g['x']),3)
mask=[g['sleeve']>.9,g['hem']>.9,(g['x'][:,0]>28)&(g['x'][:,0]<38)]
previous=g['gap']>.72
track='paths' if len(x)==101 else 'common'
angles=np.fromfile(cache/(track+'.bin'),dtype='f',count=721*3,offset=16).reshape(721,3)
path=cache/(size+'.bin')
n,e,nrender,*counts=np.fromfile(path,dtype='i',count=6)
grid=np.fromfile(path,dtype='f',offset=24,count=sum(counts))
keys=np.fromfile(path,dtype='f')[-4*n*sum(counts):].reshape(-1,n,4)[:,:,3]
def estimated(i):
    gap=g['gap'].copy()
    start=0
    for angle,count in zip(angles[i],counts):
        k=start+np.searchsorted(grid[start:start+count],angle)
        t0=grid[k-1] if k>start else 0
        a=keys[k-1] if k>start else g['gap']
        gap+=a+(keys[k]-a)*(angle-t0)/(grid[k]-t0)-g['gap']
        start+=count
    return gap
ids=range(101) if len(x)==101 else [0,300,330,340,350,360,420,435,450,480,540,600,630,720]
with (out/(run.name+'.csv')).open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['size','mode','track','frame','changes','released','gap_min','cuff50','hem50','elbow50','cuff95','hem95','elbow95','estimate_error95','estimate_max'])
    for i in ids:
        bvh=BVHTree.FromPolygons(body[i].tolist(),faces,all_triangles=True)
        gap=[]
        for p in x[i]:
            q,n,_,d=bvh.find_nearest(tuple(p))
            gap.append(d*np.sign((p-np.asarray(q))@np.asarray(n)))
        gap=np.array(gap)
        now=np.where(gap>.82,True,np.where(gap<.57,False,previous))
        w.writerow([size,mode,'paths' if len(x)==101 else 'common',i,
                    np.sum(previous!=now),now.sum(),10*gap.min(),
                    *[np.percentile(10*gap[v],pct) for pct in (50,95) for v in mask],*np.percentile(abs(estimated(i)-gap)*10,[95,100])])
        previous=now
